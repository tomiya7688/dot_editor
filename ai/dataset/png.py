"""PNGを標準ライブラリだけで検査し、RGBA8の画素列へ復号する。"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_DIMENSION = 4096
MAX_PIXELS = 4096 * 4096
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


# {
#   責務: [PNGとして不正・未対応であることを表す例外]
#   フィールド: [なし]
# }
class PngError(ValueError):
    """PNGとして不正・未対応であることを表す例外。"""


# {
#   責務: [画像の幅・高さ・画素数が上限を超えることを表す例外]
#   フィールド: [なし]
# }
class PngTooLargeError(PngError):
    """画像の幅・高さ・画素数が上限を超えることを表す例外。"""


# {
#   責務: [RgbaImage: 復号済みのRGBA8画像を保持する]
#   フィールド: [
#     width: 幅（画素）
#     height: 高さ（画素）
#     pixels: 行優先のRGBA8バイト列（長さは width×height×4）
#   ]
# }
@dataclass(frozen=True)
class RgbaImage:
    width: int
    height: int
    pixels: bytes


# {
#   責務: [_paeth: PNGのPaeth予測子で近い値を選ぶ]
#   処理: [
#     1: 左・上・左上から初期予測値を計算する
#     2: 三つの差が最小のものを選ぶ
#   ]
#   引数: [
#     a: 左の画素値
#     b: 上の画素値
#     c: 左上の画素値
#   ]
#   戻り値: [予測値（0から255）]
# }
def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


# {
#   責務: [_unfilter: フィルタ済みの走査線を元の画素値へ戻す]
#   処理: [
#     1: 各行の先頭のフィルタ種別を読む
#     2: 種別ごとの予測子で各バイトを復元する
#   ]
#   引数: [
#     raw: フィルタ種別バイトを含む展開済みデータ
#     width: 画素の幅
#     height: 画素の高さ
#     bpp: 1画素のバイト数
#   ]
#   戻り値: [復元した画素データ（フィルタ種別を除く）]
# }
def _unfilter(raw: bytes, width: int, height: int, bpp: int) -> bytes:
    stride = width * bpp
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        filter_type = raw[pos]
        line = bytearray(raw[pos + 1 : pos + 1 + stride])
        pos += 1 + stride
        if filter_type == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif filter_type == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif filter_type == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif filter_type == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                c = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(a, prev[i], c)) & 255
        elif filter_type != 0:
            raise PngError("未知のフィルタ種別です")
        out[y * stride : (y + 1) * stride] = line
        prev = line
    return bytes(out)


# {
#   責務: [_expand_to_rgba: 色種別ごとの画素列をRGBA8へ変換する]
#   処理: [
#     1: 色種別に応じてチャンネルを並べ替える
#     2: パレットとtRNSがある場合は色と透明度を引く
#   ]
#   引数: [
#     color_type: PNGの色種別
#     data: 復元済みの画素データ
#     width: 画素の幅
#     height: 画素の高さ
#     palette: PLTEの本体（色種別3のみ）
#     trns: tRNSの本体（色種別3のみ）
#   ]
#   戻り値: [RGBA8の行優先バイト列]
# }
def _expand_to_rgba(
    color_type: int,
    data: bytes,
    width: int,
    height: int,
    palette: bytes | None,
    trns: bytes | None,
) -> bytes:
    count = width * height
    rgba = bytearray(count * 4)
    if color_type == 6:
        return data
    if color_type == 2:
        rgba[0::4] = data[0::3]
        rgba[1::4] = data[1::3]
        rgba[2::4] = data[2::3]
        rgba[3::4] = b"\xff" * count
    elif color_type == 0:
        if trns is not None:
            raise PngError("グレースケールの透明色指定は未対応です")
        rgba[0::4] = data
        rgba[1::4] = data
        rgba[2::4] = data
        rgba[3::4] = b"\xff" * count
    elif color_type == 4:
        rgba[0::4] = data[0::2]
        rgba[1::4] = data[0::2]
        rgba[2::4] = data[0::2]
        rgba[3::4] = data[1::2]
    elif color_type == 3:
        if palette is None or len(palette) % 3 != 0 or not 0 < len(palette) // 3 <= 256:
            raise PngError("パレット画像のPLTEが不正です")
        entries = len(palette) // 3
        alphas = bytearray(b"\xff" * entries)
        if trns is not None:
            alphas[: min(len(trns), entries)] = trns[:entries]
        table = [
            bytes((palette[i * 3], palette[i * 3 + 1], palette[i * 3 + 2], alphas[i]))
            for i in range(entries)
        ]
        for i, index in enumerate(data):
            if index >= entries:
                raise PngError("パレット番号が範囲外です")
            rgba[i * 4 : i * 4 + 4] = table[index]
    else:
        raise PngError("未対応の色種別です")
    return bytes(rgba)


# {
#   責務: [decode_png: PNGのバイト列を検査してRGBA8画像へ復号する]
#   処理: [
#     1: 署名と各チャンクのCRCを検査し、IHDR・PLTE・tRNS・IDATを集める
#     2: 幅・高さ・画素数を上限と照合し、展開前に拒否する
#     3: IDATを上限付きで展開し（展開の失敗はPngErrorに包む）、長さが一致するか確かめる
#     4: フィルタを戻し、RGBA8へ変換する
#   ]
#   引数: [
#     data: PNGファイルのバイト列
#   ]
#   戻り値: [復号したRgbaImage]
#   エラー: [不正・未対応はPngError、上限超過はPngTooLargeError]
# }
def decode_png(data: bytes) -> RgbaImage:
    if not data.startswith(PNG_SIGNATURE):
        raise PngError("PNGの署名がありません")
    pos = len(PNG_SIGNATURE)
    ihdr: bytes | None = None
    palette: bytes | None = None
    trns: bytes | None = None
    idat: list[bytes] = []
    while True:
        if pos + 8 > len(data):
            raise PngError("チャンクが途中で終わっています")
        length, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        body_end = pos + 8 + length
        if body_end + 4 > len(data):
            raise PngError("チャンクが途中で終わっています")
        body = data[pos + 8 : body_end]
        (crc,) = struct.unpack(">I", data[body_end : body_end + 4])
        if zlib.crc32(ctype + body) & 0xFFFFFFFF != crc:
            raise PngError("チャンクのCRCが一致しません")
        pos = body_end + 4
        if ctype == b"IHDR":
            ihdr = body
        elif ctype == b"PLTE":
            palette = body
        elif ctype == b"tRNS":
            trns = body
        elif ctype == b"IDAT":
            idat.append(body)
        elif ctype == b"IEND":
            break
    if ihdr is None or len(ihdr) != 13 or not idat:
        raise PngError("IHDRまたはIDATがありません")
    width, height, bit_depth, color_type, compression, method, interlace = struct.unpack(
        ">IIBBBBB", ihdr
    )
    if width < 1 or height < 1:
        raise PngError("画像の大きさが不正です")
    if width > MAX_DIMENSION or height > MAX_DIMENSION or width * height > MAX_PIXELS:
        raise PngTooLargeError("画像の大きさが上限を超えています")
    if color_type not in CHANNELS or bit_depth != 8 or compression != 0 or method != 0:
        raise PngError("未対応のPNG形式です（8ビットの非圧縮標準形式のみ対応）")
    if interlace != 0:
        raise PngError("インターレースのPNGは未対応です")
    if color_type in (0, 2) and trns is not None:
        raise PngError("グレースケール・RGBの透明色指定は未対応です")

    bpp = CHANNELS[color_type]
    expected = height * (1 + width * bpp)
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(b"".join(idat), expected + 1)
    except zlib.error as exc:
        raise PngError("画素データを展開できません") from exc
    if len(raw) != expected or not inflater.eof:
        raise PngError("画素データの長さが不正です")
    unfiltered = _unfilter(raw, width, height, bpp)
    pixels = _expand_to_rgba(color_type, unfiltered, width, height, palette, trns)
    return RgbaImage(width=width, height=height, pixels=pixels)
