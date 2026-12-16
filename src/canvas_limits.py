"""作品の合計画素数の上限（保持しているレイヤーの画素数の合計）と、利用者の設定ファイル canvas_limits.json を扱う。

Rust版 canvas_limits.rs と同じ数字・形式・失敗の扱いにする。規則は docs/design/canvas-size-8k.md の3.3〜3.5と3.7に従う。
ui_prefs.py と同じ作りで、壊れた設定は既定に戻さず失敗させ、壊れたファイルは上書きしない。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile

import palette_store

FORMAT = "dot-editor-limits"
VERSION = 1
FILE_NAME = "canvas_limits.json"
# 設定ファイルの上限（バイト）。ui_prefs.py と同じ64 KiB。
MAX_FILE_BYTES = 64 * 1024
# 1 MiBに入る画素数（RGBAの4バイト/画素で換算する。1,048,576 ÷ 4）。
PIXELS_PER_MIB = 262_144
# 既定の合計上限（MiB）。RGBAで4 GiB＋64 MiB（保持細部の上限を含む）。
DEFAULT_MAX_MEMORY_MIB = 4160
# 設定できる下限（MiB）。8K 1レイヤー（約126.6 MiB）が1枚入る最小の値。
MIN_MAX_MEMORY_MIB = 128
# 設定できる上限（MiB）。
MAX_MAX_MEMORY_MIB = 16_384
# 既定の合計画素数の上限（画素数）。4160 × 262,144 = 1,090,519,040。
DEFAULT_MAX_PIXELS = DEFAULT_MAX_MEMORY_MIB * PIXELS_PER_MIB
# 設定ファイルの最上位キー。過不足があれば壊れたファイルとする。
TOP_KEYS = {"format", "version", "max_memory_mib"}
# 整数として受け付ける入力（先頭の符号や小数点は拒否する）。
_DIGITS = re.compile(r"[0-9]+")


# {
#   責務: [CanvasLimitsError: 上限の設定の読込・保存・検証の失敗を、利用者に出せる説明と種類で伝える]
#   フィールド: [
#     reason: 失敗の種類（invalid_file・unsupported_version・invalid_value・out_of_range・io）,
#     message: 利用者向けの日本語の説明
#   ]
#   副作用: [なし]
#   エラー: [なし（この例外自体が失敗を表す）]
#   補足: [既定値へ戻すことはしない。失敗はそのまま呼び出し元へ返す]
# }
class CanvasLimitsError(Exception):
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
#   責務: [PixelBudgetExceeded: 合計画素数の上限を超える操作を、実行前に拒否したことを表す]
#   フィールド: [
#     needed_pixels: 操作後の合計画素数,
#     max_pixels: 現在の上限の画素数
#   ]
#   副作用: [なし]
#   エラー: [なし（この例外自体が拒否を表す）]
#   補足: [ValueErrorの子クラスにして、既存の値エラーの経路（GUIの報告・CLIの処理）に乗せる。CLIでは終了値1（resource_limit）にする]
# }
class PixelBudgetExceeded(ValueError):
    # {
    #   責務: [__init__: 必要な画素数と上限を保持し、利用者向けの文を作る]
    #   処理: [budget_exceeded_message で文を作り、ValueErrorの説明にする]
    #   引数: [needed_pixels: 操作後の合計画素数, max_pixels: 現在の上限の画素数]
    #   戻り値: [なし]
    # }
    def __init__(self, needed_pixels, max_pixels):
        super().__init__(budget_exceeded_message(needed_pixels, max_pixels))
        self.needed_pixels = needed_pixels
        self.max_pixels = max_pixels


# {
#   責務: [validate_max_memory_mib: MiB値が整数で設定範囲（128〜16384）の中かを確かめる]
#   処理: [
#     1: 整数（真偽値を除く）でなければinvalid_valueにする
#     2: 範囲外はout_of_rangeにする。既定値へ戻さない
#   ]
#   引数: [value: 確かめるMiB値]
#   戻り値: [範囲内の整数のMiB値]
#   エラー: [CanvasLimitsError（invalid_value・out_of_range）]
# }
def validate_max_memory_mib(value):
    if type(value) is not int:
        raise CanvasLimitsError("invalid_value", "上限（MiB）は整数にしてください")
    if not (MIN_MAX_MEMORY_MIB <= value <= MAX_MAX_MEMORY_MIB):
        raise CanvasLimitsError(
            "out_of_range",
            f"作品の合計画素数の上限（MiB）は{MIN_MAX_MEMORY_MIB}から{MAX_MAX_MEMORY_MIB}の整数にしてください: {value}",
        )
    return value


# {
#   責務: [parse_mib_text: 利用者が入力した文字の列を、MiB値（整数）にして検証する]
#   処理: [
#     1: 前後の空白を除き、数字だけの列であることを確かめる（符号・小数点は拒否する）
#     2: 整数にしてvalidate_max_memory_mibで範囲を確かめる
#   ]
#   引数: [text: 入力された文字の列]
#   戻り値: [範囲内のMiB値]
#   エラー: [CanvasLimitsError（数字でない場合はinvalid_value、範囲外はout_of_range）]
# }
def parse_mib_text(text):
    clean = str(text).strip()
    if not _DIGITS.fullmatch(clean):
        raise CanvasLimitsError(
            "invalid_value",
            f"作品の合計画素数の上限（MiB）は{MIN_MAX_MEMORY_MIB}から{MAX_MAX_MEMORY_MIB}の整数で入力してください: {clean}",
        )
    return validate_max_memory_mib(int(clean))


# {
#   責務: [max_pixels_for_mib: MiB値を合計画素数の上限（画素数）に換算する]
#   処理: [MiB値に1 MiBあたりの画素数を掛ける（整数で正確に換算できる）]
#   引数: [max_memory_mib: 範囲内のMiB値]
#   戻り値: [合計画素数の上限（画素数）]
# }
def max_pixels_for_mib(max_memory_mib):
    return validate_max_memory_mib(max_memory_mib) * PIXELS_PER_MIB


# {
#   責務: [budget_exceeded_message: 合計画素数の超過を、必要なMiBを示す利用者向けの文にする]
#   処理: [
#     1: 必要な画素数を1 MiB単位に切り上げる
#     2: 現在の上限をMiBで示し、文にまとめる
#   ]
#   引数: [
#     needed_pixels: 操作後の合計画素数,
#     max_pixels: 現在の上限の画素数
#   ]
#   戻り値: [説明の文]
# }
def budget_exceeded_message(needed_pixels, max_pixels):
    needed_mib = -(-needed_pixels // PIXELS_PER_MIB)
    max_mib = max_pixels // PIXELS_PER_MIB
    return (
        "作品の合計画素数が上限を超えるため拒否しました"
        f"（必要: {needed_mib} MiB、現在の上限: {max_mib} MiB）。上限は設定で変えられます"
    )


# {
#   責務: [check_pixel_budget: 操作後の合計画素数が上限を超えないかを確かめる]
#   処理: [操作後の合計が上限より大きければPixelBudgetExceededを送出する（何も変えない）]
#   引数: [
#     needed_pixels: 操作後の合計画素数,
#     max_pixels: 現在の上限の画素数
#   ]
#   戻り値: [なし。上限以内なら何もしない]
#   エラー: [PixelBudgetExceeded（上限を超える）]
# }
def check_pixel_budget(needed_pixels, max_pixels):
    if needed_pixels > max_pixels:
        raise PixelBudgetExceeded(needed_pixels, max_pixels)


# {
#   責務: [default_canvas_limits_path: 上限の設定ファイルの既定の場所を決める]
#   処理: [パレットと同じ利用者単位の設定フォルダの直下にcanvas_limits.jsonを置く]
#   引数: []
#   戻り値: [canvas_limits.jsonのパス]
# }
def default_canvas_limits_path():
    return palette_store.default_palette_path().with_name(FILE_NAME)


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
            raise CanvasLimitsError("invalid_file", f"キーが重複しています: {key}")
        result[key] = value
    return result


# {
#   責務: [reject_json_constant: JSON標準外の数値定数（NaNなど）を拒否する]
#   処理: [呼ばれたら常にinvalid_fileを送出する]
#   引数: [value: 標準外の定数の文字列]
#   戻り値: [なし（必ず例外になる）]
# }
def reject_json_constant(value):
    raise CanvasLimitsError("invalid_file", f"JSONとして読めない値です: {value}")


# {
#   責務: [parse_canvas_limits: 設定ファイルの文字列を検証し、MiB値にする]
#   処理: [
#     1: JSONとして読み、キーの過不足と形式名を確かめる
#     2: 版が1でなければ未知の版として拒否する
#     3: max_memory_mibを整数として読み、範囲を検証する（壊れた値を既定に戻さない）
#   ]
#   引数: [text: 設定ファイルの内容（UTF-8の文字列）]
#   戻り値: [検証できたMiB値]
#   エラー: [CanvasLimitsError（壊れている・未知の版・範囲外）]
# }
def parse_canvas_limits(text):
    try:
        data = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_json_constant,
        )
    except (ValueError, RecursionError) as error:
        raise CanvasLimitsError("invalid_file", f"JSONとして読めません: {error}") from None
    if not isinstance(data, dict) or set(data) != TOP_KEYS:
        raise CanvasLimitsError(
            "invalid_file", "上限の設定ファイルの形式が違います（キーは3つだけにしてください）"
        )
    if data["format"] != FORMAT:
        raise CanvasLimitsError("invalid_file", "上限の設定ファイルの形式名が違います")
    version = data["version"]
    if type(version) is not int or version != VERSION:
        raise CanvasLimitsError("unsupported_version", f"未知の版です: {version!r}")
    return validate_max_memory_mib(data["max_memory_mib"])


# {
#   責務: [dump_canvas_limits: MiB値を設定ファイルの文字列へ変換する]
#   処理: [形式名・版・max_memory_mibを字下げのJSONにし、末尾に改行を付ける]
#   引数: [max_memory_mib: 保存するMiB値（範囲内）]
#   戻り値: [改行で終わるJSONの文字列]
# }
def dump_canvas_limits(max_memory_mib):
    data = {
        "format": FORMAT,
        "version": VERSION,
        "max_memory_mib": validate_max_memory_mib(max_memory_mib),
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


# {
#   責務: [read_canvas_limits: 保存済みの上限を厳格に読む。ファイルが無い時は既定の上限にする]
#   処理: [
#     1: ファイルが無ければ既定値を返す（ファイルは作らない）
#     2: 64 KiBを超えるファイル、UTF-8でないファイルは拒否する
#     3: parse_canvas_limitsで検証する。壊れていても既定に戻さず、エラーを返す
#   ]
#   引数: [path: 読む設定ファイル。Noneなら既定の場所]
#   戻り値: [検証できたMiB値。ファイルが無ければ既定値]
#   エラー: [CanvasLimitsError（読めない・壊れている・未知の版・範囲外）]
# }
def read_canvas_limits(path=None):
    target = Path(path) if path is not None else default_canvas_limits_path()
    try:
        if not target.exists():
            return DEFAULT_MAX_MEMORY_MIB
        if target.stat().st_size > MAX_FILE_BYTES:
            raise CanvasLimitsError("invalid_file", "上限の設定ファイルが64 KiBを超えています")
        text = target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise CanvasLimitsError("invalid_file", "上限の設定ファイルがUTF-8ではありません") from None
    except OSError as error:
        raise CanvasLimitsError("io", f"上限の設定ファイルを読めません: {error}") from None
    return parse_canvas_limits(text)


# {
#   責務: [save_canvas_limits: 上限を設定ファイルへ保存する。壊れたファイルは上書きしない]
#   処理: [
#     1: 渡された値を範囲で検証する
#     2: 既存のファイルを読み、壊れていれば何も書かずに失敗する
#     3: 原子的に書き込む
#   ]
#   引数: [
#     max_memory_mib: 保存するMiB値（範囲内）,
#     path: 保存先。Noneなら既定の場所
#   ]
#   戻り値: [なし。失敗時は既存のファイルを変えない]
#   エラー: [CanvasLimitsError（範囲外・既存ファイルが壊れている・書けない）]
# }
def save_canvas_limits(max_memory_mib, path=None):
    clean = validate_max_memory_mib(max_memory_mib)
    target = Path(path) if path is not None else default_canvas_limits_path()
    read_canvas_limits(target)
    _write_atomic(target, dump_canvas_limits(clean))


# {
#   責務: [resolve_max_pixels: CLI引数・設定ファイル・既定値の順で、この実行の合計画素数の上限を決める]
#   処理: [
#     1: CLI引数（--max-memory-mib）があれば、その値を使う（この1回だけ）
#     2: なければ設定ファイルを読む（無ければ既定値）
#     3: MiB値を画素数に換算する
#   ]
#   引数: [cli_mib: --max-memory-mibの値（指定がなければNone）]
#   戻り値: [合計画素数の上限（画素数）]
#   エラー: [CanvasLimitsError（設定ファイルが壊れている）]
#   補足: [優先順位は CLI引数 > 設定ファイル > 既定値。作品ファイルには上限を持たせない]
# }
def resolve_max_pixels(cli_mib=None):
    if cli_mib is not None:
        return max_pixels_for_mib(cli_mib)
    return max_pixels_for_mib(read_canvas_limits())


# {
#   責務: [_write_atomic: 一時ファイルへ書いてから置き換え、途中失敗で元のファイルを壊さない]
#   処理: [
#     1: 同じフォルダの一時ファイルへ書いて同期する
#     2: 一時ファイルを最終ファイルへ置き換える。失敗時は一時ファイルを消す
#   ]
#   引数: [target: 書き込み先のパス, text: 書く内容（UTF-8の文字列）]
#   戻り値: [なし。書けなければCanvasLimitsError（io）]
#   エラー: [CanvasLimitsError（io）]
# }
def _write_atomic(target, text):
    data = text.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise CanvasLimitsError("invalid_file", "上限の設定ファイルが64 KiBを超えています")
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
        raise CanvasLimitsError("io", f"上限の設定ファイルを書けません: {error}") from None
