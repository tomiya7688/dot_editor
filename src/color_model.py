"""Color math for the any-color dialog: RGB and HSV conversion, and #RRGGBB / #RGB text (no screen code)."""

from __future__ import annotations

from dataclasses import dataclass
import colorsys
import math
import re

HEX_DIGITS = re.compile(r"[0-9a-fA-F]+")
CODE_FORMAT_HINT = "正しい形式: #RRGGBB"
HUE_MAX = 360.0
PERCENT_MAX = 100.0
CHANNEL_MAX = 255


# {
#   責務: [ColorCodeError: カラーコードを解析できなかった理由を、種類と説明つきで伝える]
#   フィールド: [
#     reason: 失敗の種類（empty・length・not_hex）,
#     message: 利用者向けの日本語の説明（「正しい形式: #RRGGBB」を含む）
#   ]
#   副作用: [なし]
#   エラー: [なし（この例外自体が失敗を表す）]
#   補足: [ValueErrorの子なので、ValueErrorを受ける既存の処理でも捕まえられる]
# }
class ColorCodeError(ValueError):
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
#   責務: [RgbColor: 不透明な色1つをRGBの0〜255の整数3つで表す]
#   フィールド: [
#     r: 赤（0〜255の整数）,
#     g: 緑（0〜255の整数）,
#     b: 青（0〜255の整数）
#   ]
#   副作用: [なし]
#   エラー: [範囲外・整数でない値は生成時にValueErrorを出す]
#   補足: [不変のため、作った後に値を変えられない。bool は整数として扱わない]
# }
@dataclass(frozen=True)
class RgbColor:
    r: int
    g: int
    b: int

    # {
    #   責務: [__post_init__: 三つの成分が0〜255の整数であることを確かめる]
    #   処理: [各成分の型と範囲を調べ、外れていればValueErrorを出す]
    #   引数: []
    #   戻り値: [なし]
    #   エラー: [整数でない・範囲外の成分があればValueError]
    # }
    def __post_init__(self):
        for name, value in (("r", self.r), ("g", self.g), ("b", self.b)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} は整数で指定してください")
            if not 0 <= value <= CHANNEL_MAX:
                raise ValueError(f"{name} は0〜255で指定してください")

    # {
    #   責務: [as_tuple: 三つの成分を(r, g, b)の組で返す]
    #   処理: [成分を順にタプルへ入れる]
    #   引数: []
    #   戻り値: [(r, g, b) の整数の組]
    # }
    def as_tuple(self):
        return (self.r, self.g, self.b)


# {
#   責務: [_to_channel: 0〜1の小数を0〜255の整数へ丸める]
#   処理: [255倍し、0.5を足して切り捨てる（四捨五入）。範囲外は0か255に収める]
#   引数: [value: 0〜1の小数]
#   戻り値: [0〜255の整数]
# }
def _to_channel(value):
    scaled = math.floor(value * CHANNEL_MAX + 0.5)
    return min(CHANNEL_MAX, max(0, int(scaled)))


# {
#   責務: [_check_number: HSVの成分が有限の数で範囲内かを確かめる]
#   処理: [bool・非数・無限大・NaNを退け、範囲外も退ける]
#   引数: [name: 成分名, value: 値, upper: 上限（下限は0）]
#   戻り値: [なし]
#   エラー: [不正な値はValueError]
# }
def _check_number(name, value, upper):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数で指定してください")
    if not math.isfinite(value) or not 0 <= value <= upper:
        raise ValueError(f"{name} は0〜{upper:g}で指定してください")


# {
#   責務: [rgb_to_hsv: RGBの色を色相・彩度・明度へ変える]
#   処理: [colorsys で0〜1の値に変え、色相を0〜360、彩度と明度を0〜100へ広げる]
#   引数: [color: RgbColor]
#   戻り値: [(色相 0〜360, 彩度 0〜100, 明度 0〜100) の小数の組]
#   補足: [無彩色の色相は0とする。丸めはしない（表示や保存の時に丸める）]
# }
def rgb_to_hsv(color):
    h, s, v = colorsys.rgb_to_hsv(
        color.r / CHANNEL_MAX, color.g / CHANNEL_MAX, color.b / CHANNEL_MAX
    )
    return (h * HUE_MAX, s * PERCENT_MAX, v * PERCENT_MAX)


# {
#   責務: [hsv_to_rgb: 色相・彩度・明度の色をRGBへ変える]
#   処理: [範囲を確かめ、0〜1の値にしてcolorsysで変換し、各成分を四捨五入で0〜255へ丸める]
#   引数: [h: 色相 0〜360, s: 彩度 0〜100, v: 明度 0〜100]
#   戻り値: [RgbColor]
#   エラー: [範囲外・数でない値はValueError]
#   補足: [色相360は0と同じ色として扱う。丸めは各成分を四捨五入（0.5は切り上げ）]
# }
def hsv_to_rgb(h, s, v):
    _check_number("色相", h, HUE_MAX)
    _check_number("彩度", s, PERCENT_MAX)
    _check_number("明度", v, PERCENT_MAX)
    r, g, b = colorsys.hsv_to_rgb((h % HUE_MAX) / HUE_MAX, s / PERCENT_MAX, v / PERCENT_MAX)
    return RgbColor(_to_channel(r), _to_channel(g), _to_channel(b))


# {
#   責務: [format_hex: 色を #RRGGBB の表示文字列にする]
#   処理: [各成分を2桁の大文字の16進数にして#を付ける]
#   引数: [color: RgbColor]
#   戻り値: [例 #FF8000 の6桁の文字列]
# }
def format_hex(color):
    return f"#{color.r:02X}{color.g:02X}{color.b:02X}"


# {
#   責務: [parse_hex: カラーコード（#RRGGBB・#RGB・#は省略可）をRGBの色にする]
#   処理: [
#     1: 前後の空白を除く
#     2: 先頭の#が1つあれば外す
#     3: 空なら empty、長さが3桁でも6桁でもなければ length
#     4: 16進の文字以外があれば not_hex
#     5: 3桁は各桁を2回並べて6桁にし、大文字・小文字は区別しない
#   ]
#   引数: [text: 入力された文字列]
#   戻り値: [RgbColor]
#   エラー: [ColorCodeError。reason は empty・length・not_hex。説明に「正しい形式: #RRGGBB」を含む]
# }
def parse_hex(text):
    body = text.strip()
    if body.startswith("#"):
        body = body[1:]
    if not body:
        raise ColorCodeError("empty", f"カラーコードが空です。{CODE_FORMAT_HINT}")
    if len(body) not in (3, 6):
        raise ColorCodeError(
            "length", f"カラーコードの桁数が違います（{len(body)}桁）。{CODE_FORMAT_HINT}"
        )
    if not HEX_DIGITS.fullmatch(body):
        raise ColorCodeError(
            "not_hex", f"カラーコードに16進数でない文字があります。{CODE_FORMAT_HINT}"
        )
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    return RgbColor(int(body[0:2], 16), int(body[2:4], 16), int(body[4:6], 16))
