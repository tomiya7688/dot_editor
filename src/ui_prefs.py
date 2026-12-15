"""Per-user UI preferences (sidebar group open/closed state), kept beside palettes.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

import palette_store

FORMAT = "dot-editor-ui"
VERSION = 1
FILE_NAME = "ui_prefs.json"
MAX_FILE_BYTES = 64 * 1024
TOP_KEYS = {"format", "version", "groups_open"}
# 既定の開閉。キーは表示名に変えても影響しない固定の英語ID。
DEFAULT_GROUPS_OPEN = {
    "tools": True,
    "color": True,
    "layer": True,
    "file": True,
    "view": False,
    "detail": False,
}


# {
#   責務: [UiPrefsError: 画面設定の読込・保存の失敗を、利用者に出せる説明と種類で伝える]
#   フィールド: [
#     reason: 失敗の種類（invalid_file・unsupported_version・io・invalid_value）,
#     message: 利用者向けの日本語の説明
#   ]
#   副作用: [なし]
#   エラー: [なし（この例外自体が失敗を表す）]
# }
class UiPrefsError(Exception):
    # {
    #   責務: [__init__: 失敗の種類と説明を保持する]
    #   処理: [種類と説明を属性に入れ、例外の文字列を説明にする]
    #   引数: [reason: 失敗の種類, message: 利用者向けの説明]
    #   戻り値: [なし]
    # }
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason
        self.message = message


# {
#   責務: [default_ui_prefs_path: 画面設定ファイルの既定の場所を決める]
#   処理: [パレットと同じ利用者単位の設定フォルダの直下にui_prefs.jsonを置く]
#   引数: []
#   戻り値: [ui_prefs.jsonのパス]
# }
def default_ui_prefs_path():
    return palette_store.default_palette_path().with_name(FILE_NAME)


# {
#   責務: [clean_groups_open: グループの開閉の辞書を既知のIDと真偽値だけに検証してそろえる]
#   処理: [
#     1: 辞書であることを確かめる
#     2: 既知のID以外の鍵、真偽値以外の値を拒否する
#     3: 既定の並びに、保存されていたIDの値を重ねる（無いIDは既定のまま）
#   ]
#   引数: [value: 開閉の辞書（ID→開いているならTrue）]
#   戻り値: [既知の全IDを持つ新しい辞書]
# }
def clean_groups_open(value):
    if not isinstance(value, dict):
        raise UiPrefsError("invalid_value", "グループの開閉は辞書にしてください")
    result = dict(DEFAULT_GROUPS_OPEN)
    for key, opened in value.items():
        if key not in DEFAULT_GROUPS_OPEN:
            raise UiPrefsError("invalid_file", f"未知のグループIDです: {key}")
        if type(opened) is not bool:
            raise UiPrefsError("invalid_value", f"開閉は真偽値にしてください: {key}")
        result[key] = opened
    return result


# {
#   責務: [reject_duplicate_keys: JSONの同じキーが重なる入力を形式違いとして拒否する]
#   処理: [キーの重複を調べ、重複があればinvalid_fileを送出する。無ければ辞書を返す]
#   引数: [pairs: JSONオブジェクトの（キー, 値）の並び]
#   戻り値: [キーから値への辞書]
# }
def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise UiPrefsError("invalid_file", f"キーが重複しています: {key}")
        result[key] = value
    return result


# {
#   責務: [parse_ui_prefs: 画面設定ファイルの文字列を検証して開閉の辞書にする]
#   処理: [
#     1: JSONとして読み、形式名・キーの過不足を確かめる
#     2: 版が1以外なら未知の版として拒否する
#     3: groups_openを既知のIDと真偽値として検証し、既定に重ねる
#   ]
#   引数: [text: 設定ファイルの内容（UTF-8の文字列）]
#   戻り値: [既知の全IDを持つ開閉の辞書]
# }
def parse_ui_prefs(text):
    try:
        data = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except (ValueError, RecursionError) as error:
        raise UiPrefsError("invalid_file", f"JSONとして読めません: {error}") from None
    if not isinstance(data, dict) or set(data) != TOP_KEYS:
        raise UiPrefsError("invalid_file", "画面設定ファイルの形式が違います")
    if data["format"] != FORMAT:
        raise UiPrefsError("invalid_file", "画面設定ファイルの形式名が違います")
    version = data["version"]
    if type(version) is not int or version != VERSION:
        raise UiPrefsError("unsupported_version", f"未知の版です: {version!r}")
    return clean_groups_open(data["groups_open"])


# {
#   責務: [dump_ui_prefs: 開閉の辞書を画面設定ファイルの文字列へ変換する]
#   処理: [形式名と版を付け、既知の全IDの開閉をJSONにする]
#   引数: [groups_open: 開閉の辞書（ID→開いているならTrue）]
#   戻り値: [改行で終わるJSONの文字列]
# }
def dump_ui_prefs(groups_open):
    data = {
        "format": FORMAT,
        "version": VERSION,
        "groups_open": clean_groups_open(groups_open),
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# {
#   責務: [load_ui_prefs: 保存済みの開閉を読む。ファイルが無い時は既定の開閉にする]
#   処理: [
#     1: ファイルが無ければ既定の開閉を返す
#     2: 64 KiBを超えるファイル、UTF-8でないファイルはinvalid_fileにする
#     3: 中身をparse_ui_prefsで検証する（壊れていても書き換えないよう例外のまま返す）
#   ]
#   引数: [path: 読む設定ファイル。Noneなら既定の場所]
#   戻り値: [既知の全IDを持つ開閉の辞書]
#   エラー: [UiPrefsError（読めない・壊れている・未知の版）]
# }
def load_ui_prefs(path=None):
    target = Path(path) if path is not None else default_ui_prefs_path()
    try:
        if not target.exists():
            return dict(DEFAULT_GROUPS_OPEN)
        if target.stat().st_size > MAX_FILE_BYTES:
            raise UiPrefsError("invalid_file", "画面設定ファイルが大きすぎます")
        text = target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise UiPrefsError("invalid_file", "画面設定ファイルがUTF-8ではありません") from None
    except OSError as error:
        raise UiPrefsError("io", f"画面設定ファイルを読めません: {error}") from None
    return parse_ui_prefs(text)


# {
#   責務: [save_ui_prefs: 開閉の状態を保存する。壊れたファイルは上書きしない]
#   処理: [
#     1: 渡された開閉を検証する
#     2: 既存のファイルを読み、壊れていれば何も書かずに失敗する
#     3: 原子的に書き込む
#   ]
#   引数: [groups_open: 開閉の辞書（ID→開いているならTrue）, path: 保存先。Noneなら既定の場所]
#   戻り値: [なし。失敗時は既存のファイルを変えない]
#   エラー: [UiPrefsError（既存ファイルが壊れている・書けない）]
# }
def save_ui_prefs(groups_open, *, path=None):
    clean = clean_groups_open(groups_open)
    target = Path(path) if path is not None else default_ui_prefs_path()
    load_ui_prefs(target)
    _write_atomic(target, dump_ui_prefs(clean))


# {
#   責務: [_write_atomic: 一時ファイルへ書いてから置き換え、途中失敗で元のファイルを壊さない]
#   処理: [
#     1: 64 KiB以下であることを確かめる
#     2: 同じフォルダの一時ファイルへ書いて同期する
#     3: 一時ファイルを最終ファイルへ置き換える。失敗時は一時ファイルを消す
#   ]
#   引数: [target: 書き込み先のパス, text: 書く内容（UTF-8の文字列）]
#   戻り値: [なし。書けなければUiPrefsError（io）]
# }
def _write_atomic(target, text):
    data = text.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise UiPrefsError("invalid_file", "画面設定ファイルが大きすぎます")
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "wb", dir=target.parent, delete=False, suffix=".tmp"
        ) as handle:
            temporary = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError as error:
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)
        raise UiPrefsError("io", f"画面設定ファイルを書けません: {error}") from None
