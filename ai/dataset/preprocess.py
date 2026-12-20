"""64×64と高画質の前処理仕様を固定し、画像へ適用する。"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Optional

from ai.dataset.png import RgbaImage


# {
#   責務: [前処理の条件（長辺の下限・上限など）を満たさないことを表す例外]
#   フィールド: [なし]
# }
class PreprocessError(ValueError):
    """前処理の条件（長辺の下限・上限など）を満たさないことを表す例外。"""


# {
#   責務: [PreprocessSpec: 前処理の固定パラメータを1種類分保持する]
#   フィールド: [
#     name: 仕様名（pixel64・highres）
#     width: 出力の幅（None は元の大きさを保つ）
#     height: 出力の高さ（None は元の大きさを保つ）
#     min_long_side: 長辺の下限（画素）
#     max_long_side: 長辺の上限（画素、None は上限なし）
#     resample: 縮小方法の名前
#     alpha: 透明度の扱いの名前
#     color_space: 色空間の名前
#   ]
# }
@dataclass(frozen=True)
class PreprocessSpec:
    name: str
    width: Optional[int]
    height: Optional[int]
    min_long_side: int
    max_long_side: Optional[int]
    resample: str
    alpha: str
    color_space: str

    # {
    #   責務: [checksum: 仕様の全パラメータからSHA-256を作る]
    #   処理: [
    #     1: 全フィールドを名前付きで並べ替えたJSONにする
    #     2: JSONのUTF-8バイト列をハッシュする
    #   ]
    #   引数: []
    #   戻り値: [16進数のSHA-256文字列]
    # }
    def checksum(self) -> str:
        text = json.dumps(asdict(self), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


# 64×64ドット絵用。透明度を区別し、RGBAを直接平均する（ガンマ変換はせず sRGB 8ビットのまま扱う）
PIXEL64 = PreprocessSpec(
    name="pixel64",
    width=64,
    height=64,
    min_long_side=1,
    max_long_side=None,
    resample="box-average-rgba",
    alpha="straight-rgba",
    color_space="srgb-8bit",
)

# 高画質用。元の大きさを保ち、長辺の範囲だけを検査する
HIGHRES = PreprocessSpec(
    name="highres",
    width=None,
    height=None,
    min_long_side=256,
    max_long_side=2048,
    resample="none",
    alpha="straight-rgba",
    color_space="srgb-8bit",
)

PREPROCESS_SPECS = {spec.name: spec for spec in (PIXEL64, HIGHRES)}


# {
#   責務: [_resize_box: 領域平均でRGBA画像を指定の大きさへ縮小・拡大する]
#   処理: [
#     1: 出力画素ごとに対応する元の領域を整数で求める
#     2: 領域内の各チャンネルを平均し、四捨五入する
#     3: 領域が空になる拡大時は最近傍の1画素を使う
#   ]
#   引数: [
#     image: 入力のRGBA画像
#     width: 出力の幅
#     height: 出力の高さ
#   ]
#   戻り値: [縮小・拡大後のRGBA画像]
# }
def _resize_box(image: RgbaImage, width: int, height: int) -> RgbaImage:
    sw, sh, src = image.width, image.height, image.pixels
    out = bytearray(width * height * 4)
    for y in range(height):
        y0 = (y * sh) // height
        y1 = max(y0 + 1, ((y + 1) * sh) // height)
        for x in range(width):
            x0 = (x * sw) // width
            x1 = max(x0 + 1, ((x + 1) * sw) // width)
            sums = [0, 0, 0, 0]
            count = 0
            for sy in range(y0, y1):
                for sx in range(x0, x1):
                    i = (sy * sw + sx) * 4
                    sums[0] += src[i]
                    sums[1] += src[i + 1]
                    sums[2] += src[i + 2]
                    sums[3] += src[i + 3]
                    count += 1
            o = (y * width + x) * 4
            out[o : o + 4] = bytes(((s + count // 2) // count) for s in sums)
    return RgbaImage(width=width, height=height, pixels=bytes(out))


# {
#   責務: [apply_preprocess: 仕様に従って画像の長辺を検査し、必要なら変換する]
#   処理: [
#     1: 長辺が仕様の下限・上限の範囲内か検査する
#     2: 出力の大きさが固定の仕様なら縮小・拡大する
#     3: 大きさを固定しない仕様なら元の画像を返す
#   ]
#   引数: [
#     image: 復号済みのRGBA画像
#     spec: 適用する前処理仕様
#   ]
#   戻り値: [前処理後のRGBA画像]
#   エラー: [長辺が範囲外なら PreprocessError]
# }
def apply_preprocess(image: RgbaImage, spec: PreprocessSpec) -> RgbaImage:
    long_side = max(image.width, image.height)
    if long_side < spec.min_long_side:
        raise PreprocessError("長辺が下限より小さい画像です")
    if spec.max_long_side is not None and long_side > spec.max_long_side:
        raise PreprocessError("長辺が上限を超える画像です")
    if spec.width is None or spec.height is None:
        return image
    return _resize_box(image, spec.width, spec.height)
