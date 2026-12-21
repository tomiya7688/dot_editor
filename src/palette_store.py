"""Named color palettes kept in the user's settings folder (never in a work file)."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import time
import uuid

FORMAT = "dot-editor-palettes"
VERSION = 1
FILE_NAME = "palettes.json"
MAX_FILE_BYTES = 1024 * 1024
MAX_PALETTES = 50
MAX_NAME_LENGTH = 40
MAX_COLORS = 64
HEX_COLOR = re.compile(r"#[0-9a-f]{6}")
TOP_KEYS = {"format", "version", "palettes"}
ENTRY_KEYS = {"name", "colors"}
LOCK_SUFFIX = ".lock"
LOCK_TIMEOUT_SECONDS = 5.0
LOCK_POLL_SECONDS = 0.05

try:
    import fcntl
except ImportError:  # Windowsにはfcntlが無い
    fcntl = None
    import msvcrt


# {
#   責務: [PaletteStoreError: パレットの保存・読込・削除の失敗を、利用者に出せる説明と種類で伝える]
#   フィールド: [
#     reason: 失敗の種類（invalid_name・invalid_colors・invalid_file・unsupported_version・name_exists・limit・not_found・lock_timeout・io）,
#     message: 利用者向けの日本語の説明
#   ]
#   副作用: [なし]
#   エラー: [なし（この例外自体が失敗を表す）]
# }
class PaletteStoreError(Exception):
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
#   責務: [SavedPalette: 名前付きの保存済みパレット1件を表す]
#   フィールド: [
#     name: 前後の空白を除いた名前（1〜40文字、同じ名前は1つだけ）,
#     colors: RGBの三つ組の並び（1〜64色、並び順は保存したまま）
#   ]
#   副作用: [なし]
#   エラー: [なし]
# }
@dataclass(frozen=True)
class SavedPalette:
    name: str
    colors: tuple[tuple[int, int, int], ...]


# {
#   責務: [default_palette_path: パレットファイルの既定の場所を決める]
#   処理: [
#     1: Windowsは%APPDATA%（無ければ既定のAppData\Roaming）の下のdot_editorにする
#     2: それ以外は~/.config/dot_editorにする
#   ]
#   引数: []
#   戻り値: [palettes.jsonのパス]
# }
def default_palette_path():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "dot_editor" / FILE_NAME
    return Path.home() / ".config" / "dot_editor" / FILE_NAME


# {
#   責務: [clean_name: 利用者が入れた名前を保存できる形にそろえる]
#   処理: [
#     1: 前後の空白を除く
#     2: 空、または40文字を超えるものはinvalid_nameにする
#   ]
#   引数: [value: 入力された名前]
#   戻り値: [前後の空白を除いた名前]
# }
def clean_name(value):
    if not isinstance(value, str):
        raise PaletteStoreError("invalid_name", "パレットの名前は文字列にしてください")
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise PaletteStoreError(
            "invalid_name", f"パレットの名前は1〜{MAX_NAME_LENGTH}文字にしてください"
        )
    return name


# {
#   責務: [clean_colors: 色の並びを保存できる形（RGBの三つ組、1〜64色）にそろえる]
#   処理: [
#     1: 件数が1〜64色であることを確かめる
#     2: 各色が0〜255の整数の三つ組であることを確かめ、タプルにする
#   ]
#   引数: [values: RGBの三つ組の並び]
#   戻り値: [RGBの三つ組のタプルの並び]
# }
def clean_colors(values):
    colors = []
    for value in values:
        if not isinstance(value, (tuple, list)) or len(value) != 3:
            raise PaletteStoreError("invalid_colors", "色はRGBの三つ組にしてください")
        if not all(type(part) is int and 0 <= part <= 255 for part in value):
            raise PaletteStoreError("invalid_colors", "色の成分は0〜255の整数にしてください")
        colors.append(tuple(value))
    if not 1 <= len(colors) <= MAX_COLORS:
        raise PaletteStoreError("invalid_colors", f"色は1〜{MAX_COLORS}色にしてください")
    return tuple(colors)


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
            raise PaletteStoreError("invalid_file", f"キーが重複しています: {key}")
        result[key] = value
    return result


# {
#   責務: [parse_palettes: パレットファイルの文字列を検証して保存済みパレットの一覧にする]
#   処理: [
#     1: JSONとして読み、形式名・版・キーの過不足を確かめる
#     2: 版が1以外なら未知の版として拒否する
#     3: 各パレットの名前・色を検証し、同名と件数の上限を確かめる
#   ]
#   引数: [text: パレットファイルの内容（UTF-8の文字列）]
#   戻り値: [SavedPaletteの並び（ファイルの順）]
# }
def parse_palettes(text):
    try:
        data = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except (ValueError, RecursionError) as error:
        raise PaletteStoreError("invalid_file", f"JSONとして読めません: {error}") from None
    if not isinstance(data, dict) or set(data) != TOP_KEYS:
        raise PaletteStoreError("invalid_file", "パレットファイルの形式が違います")
    if data["format"] != FORMAT:
        raise PaletteStoreError("invalid_file", "パレットファイルの形式名が違います")
    version = data["version"]
    if type(version) is not int or version != VERSION:
        raise PaletteStoreError("unsupported_version", f"未知の版です: {version!r}")
    entries = data["palettes"]
    if not isinstance(entries, list):
        raise PaletteStoreError("invalid_file", "palettesは配列にしてください")
    if len(entries) > MAX_PALETTES:
        raise PaletteStoreError("limit", f"パレットは{MAX_PALETTES}件までです")
    palettes = []
    names = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
            raise PaletteStoreError("invalid_file", "パレットの項目の形式が違います")
        name = clean_name(entry["name"])
        if name in names:
            raise PaletteStoreError("invalid_file", f"同じ名前が複数あります: {name}")
        names.add(name)
        colors = entry["colors"]
        if not isinstance(colors, list):
            raise PaletteStoreError("invalid_colors", "colorsは配列にしてください")
        palettes.append(SavedPalette(name, clean_colors(_hex_to_rgb_list(colors))))
    return palettes


# {
#   責務: [_hex_to_rgb_list: #rrggbbの文字列の並びをRGBの三つ組の並びへ変換する]
#   処理: [各要素を#rrggbbとして確かめ、成分を整数にする。形式違いはinvalid_colorsにする]
#   引数: [values: 色の文字列の並び]
#   戻り値: [RGBの三つ組の並び]
# }
def _hex_to_rgb_list(values):
    result = []
    for value in values:
        if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
            raise PaletteStoreError("invalid_colors", "色は#rrggbb形式だけ使えます")
        result.append(tuple(int(value[index : index + 2], 16) for index in (1, 3, 5)))
    return result


# {
#   責務: [dump_palettes: 保存済みパレットの一覧をファイルの文字列へ変換する]
#   処理: [形式名と版を付け、色を#rrggbb形式にしてJSONの文字列にする]
#   引数: [palettes: SavedPalette の並び]
#   戻り値: [改行で終わるJSONの文字列]
# }
def dump_palettes(palettes):
    data = {
        "format": FORMAT,
        "version": VERSION,
        "palettes": [
            {
                "name": palette.name,
                "colors": ["#%02x%02x%02x" % color for color in palette.colors],
            }
            for palette in palettes
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# {
#   責務: [load_palettes: 保存済みパレットを読む。ファイルが無い時は空の一覧にする]
#   処理: [
#     1: ファイルが無ければ空の一覧を返す
#     2: 1 MiBを超えるファイルはinvalid_fileにする
#     3: 中身をparse_palettesで検証する（壊れていても書き換えないよう例外のまま返す）
#   ]
#   引数: [path: 読むパレットファイル。Noneなら既定の場所]
#   戻り値: [SavedPaletteの並び。ファイルが無ければ空]
# }
def load_palettes(path=None):
    target = Path(path) if path is not None else default_palette_path()
    try:
        if not target.exists():
            return []
        size = target.stat().st_size
        if size > MAX_FILE_BYTES:
            raise PaletteStoreError("invalid_file", "パレットファイルが1 MiBを超えています")
        text = target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise PaletteStoreError("invalid_file", "パレットファイルがUTF-8ではありません") from None
    except OSError as error:
        raise PaletteStoreError("io", f"パレットファイルを読めません: {error}") from None
    return parse_palettes(text)


# {
#   責務: [save_palette: 名前付きパレットを保存する。同名は置き換えを明示された時だけ置き換える]
#   処理: [
#     1: 名前と色を検証する
#     2: 既存のファイルを読み、壊れていれば何も書かずに失敗する
#     3: 同名があれば、replaceが偽なら失敗し、真なら置き換える。無ければ50件の上限を確かめて追加する
#     4: 原子的に書き込む
#   ]
#   引数: [
#     name: パレットの名前,
#     colors: RGBの三つ組の並び,
#     replace: 同名のパレットを置き換えるなら真,
#     path: 保存先。Noneなら既定の場所
#   ]
#   戻り値: [なし。失敗時は既存のファイルを変えない]
# }
def save_palette(name, colors, *, replace=False, path=None):
    clean = clean_name(name)
    rgb = clean_colors(colors)
    target = Path(path) if path is not None else default_palette_path()
    with locked(target):
        _save_locked(target, clean, rgb, replace)


# {
#   責務: [_save_locked: ロックを持った状態で再読込し、追加または置き換えて書く]
#   処理: [最新のファイルを読み、同名・件数を確かめ、原子的に書く]
#   引数: [target: 保存先, clean: 検証済みの名前, rgb: 検証済みの色, replace: 置き換えを許すか]
#   戻り値: [なし]
# }
def _save_locked(target, clean, rgb, replace):
    palettes = load_palettes(target)
    index = next((i for i, palette in enumerate(palettes) if palette.name == clean), None)
    if index is not None:
        if not replace:
            raise PaletteStoreError("name_exists", f"同じ名前のパレットがあります: {clean}")
        palettes[index] = SavedPalette(clean, rgb)
    else:
        if len(palettes) >= MAX_PALETTES:
            raise PaletteStoreError(
                "limit", f"パレットは{MAX_PALETTES}件までです。不要なものを削除してください"
            )
        palettes.append(SavedPalette(clean, rgb))
    _write_atomic(target, dump_palettes(palettes))


# {
#   責務: [delete_palette: 名前の一致する保存済みパレットを1件消す]
#   処理: [
#     1: 既存のファイルを読み、同名が無ければnot_foundで失敗する
#     2: 同名の1件を除いて原子的に書き込む
#   ]
#   引数: [name: 消すパレットの名前, path: 対象のパレットファイル。Noneなら既定の場所]
#   戻り値: [なし。失敗時は既存のファイルを変えない]
# }
def delete_palette(name, path=None):
    clean = clean_name(name)
    target = Path(path) if path is not None else default_palette_path()
    with locked(target):
        _delete_locked(target, clean)


# {
#   責務: [_delete_locked: ロックを持った状態で再読込し、同名の1件を除いて書く]
#   処理: [最新のファイルを読み、同名が無ければnot_foundにし、除いて原子的に書く]
#   引数: [target: 対象のファイル, clean: 検証済みの名前]
#   戻り値: [なし]
# }
def _delete_locked(target, clean):
    palettes = load_palettes(target)
    remaining = [palette for palette in palettes if palette.name != clean]
    if len(remaining) == len(palettes):
        raise PaletteStoreError("not_found", f"パレットが見つかりません: {clean}")
    _write_atomic(target, dump_palettes(remaining))


# {
#   責務: [lock_path: パレットファイルに対応するロック用ファイルの場所を返す]
#   処理: [ファイル名の後ろに.lockを付けた、同じフォルダのパスにする（例: palettes.json.lock）]
#   引数: [target: パレットファイルのパス]
#   戻り値: [ロック用ファイルのパス]
# }
def lock_path(target):
    target = Path(target)
    return target.with_name(target.name + LOCK_SUFFIX)


# {
#   責務: [locked: パレットファイルの更新区間をプロセス間で排他する]
#   処理: [
#     1: フォルダを作り、ロック用ファイルを開く（消さずに残す）
#     2: OSの助言ロック（fcntl.flock / msvcrt.locking、先頭1バイト）を非待機で試し、取れるまで待つ
#     3: 期限までに取れなければlock_timeoutで失敗する（ファイルは変えない）
#     4: 区間を抜けたらロックを解いて閉じる。プロセスが死ねばOSが解く
#   ]
#   引数: [target: パレットファイルのパス, timeout: 待つ秒数。Noneなら既定]
#   戻り値: [with文で使うコンテキスト]
# }
@contextmanager
def locked(target, timeout=None):
    limit = LOCK_TIMEOUT_SECONDS if timeout is None else timeout
    path = lock_path(target)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "a+b")
    except OSError as error:
        raise PaletteStoreError("io", f"ロック用ファイルを開けません: {error}") from None
    try:
        deadline = time.monotonic() + limit
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise PaletteStoreError(
                    "lock_timeout",
                    "別のdot_editorがパレットを更新中です。少し待ってからやり直してください",
                )
            time.sleep(LOCK_POLL_SECONDS)
        try:
            yield
        finally:
            _unlock(handle)
    finally:
        handle.close()


# {
#   責務: [_try_lock: ロック用ファイルの先頭1バイトの排他ロックを待たずに試す]
#   処理: [取れれば真、他者が持っていれば偽。その他のOSエラーはioにする]
#   引数: [handle: 開いたロック用ファイル]
#   戻り値: [取れたら真]
# }
def _try_lock(handle):
    try:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except BlockingIOError:
        return False
    except OSError as error:
        if fcntl is None and error.errno in (13, 36):  # Windowsの取得失敗（EACCES・EDEADLK）
            return False
        raise PaletteStoreError("io", f"ロックを取れません: {error}") from None


# {
#   責務: [_unlock: _try_lockで取ったロックを解く]
#   処理: [OSごとの方法で解く。失敗しても閉じればOSが解くので無視する]
#   引数: [handle: 開いたロック用ファイル]
#   戻り値: [なし]
# }
def _unlock(handle):
    try:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        else:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


# {
#   責務: [_write_atomic: 一時ファイルへ書いてから置き換え、途中失敗で元のファイルを壊さない]
#   処理: [
#     1: 1 MiB以下であることを確かめる
#     2: 同じフォルダの一時ファイルへ書いて同期する
#     3: 一時ファイルを最終ファイルへ置き換える。失敗時は一時ファイルを消す
#   ]
#   引数: [target: 書き込み先のパス, text: 書く内容（UTF-8の文字列）]
#   戻り値: [なし。書けなければPaletteStoreError（io または limit）]
# }
def _write_atomic(target, text):
    # 孤立サロゲートを含む名前はUTF-8にできないため、ioとして利用者に伝える
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise PaletteStoreError(
            "io", f"パレットファイルを書けません: UTF-8にできない文字があります: {error}"
        ) from None
    if len(data) > MAX_FILE_BYTES:
        raise PaletteStoreError("limit", "パレットファイルが1 MiBを超えるため保存しません")
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        # 固定のPID名にせず、衝突しない乱数名を排他作成する
        temporary = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
        with open(temporary, "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError as error:
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)
        raise PaletteStoreError("io", f"パレットファイルを書けません: {error}") from None
