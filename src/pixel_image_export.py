"""画像ファイルの書き出しを担当する。拡張子ごとの符号化と、書き出しオプションの検査を含む（PixelCanvasから分割）。"""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image

from atomic_file import write_atomic_bytes
from dot_art_png import DotArtError, encode_dot_art_png

DEFAULT_JPEG_QUALITY = 90
DEFAULT_WEBP_QUALITY = 80
GIF_MAX_COLORS = 256


# {
#   責務: [UnsupportedImageError: 出力形式で表せない画像を示す（Rustのunsupported_imageに相当）]
#   フィールド: []
#   補足: [ValueErrorの派生。CLIは使い方の誤り（終了値2）ではなく実行失敗（終了値1）として扱う]
# }
class UnsupportedImageError(ValueError):
    """Raised when the image cannot be represented in the chosen file format."""


# {
#   責務: [validate_export_options: --lossy・--qualityと出力先拡張子の組み合わせを検査する]
#   処理: [
#     1: qualityがlossyなしなら使い方の誤りにする,
#     2: lossyが.webp以外の出力先なら使い方の誤りにする,
#     3: qualityが1から100の外なら使い方の誤りにする
#   ]
#   引数: [path: 出力先, lossy: 非可逆WebPの指定, quality: 任意の品質]
#   戻り値: [なし。誤りはValueError（CLIでは使い方の誤り）]
# }
def validate_export_options(
    path: str | Path, lossy: bool = False, quality: int | None = None
) -> None:
    if quality is not None and not lossy:
        raise ValueError("--quality can be used only with --lossy")
    if lossy and Path(path).suffix.lower() != ".webp":
        raise ValueError("--lossy and --quality apply only to a .webp output")
    if quality is not None and not 1 <= quality <= 100:
        raise ValueError("--quality must be 1 to 100")


# {
#   責務: [_rgba_tuples: RGBA画像の画素を(R, G, B, A)の組として順に返す]
#   処理: [RGBAのバイト列を4バイトずつ区切る（非推奨のgetdataを使わない）]
#   引数: [image: RGBA画像]
#   戻り値: [画素の組のリスト]
# }
def _rgba_tuples(image: Image.Image) -> list[tuple[int, int, int, int]]:
    raw = image.tobytes()
    return [(raw[i], raw[i + 1], raw[i + 2], raw[i + 3]) for i in range(0, len(raw), 4)]


# {
#   責務: [_composite_on_white: 半透明の画素を白へ合成したRGB画像を作る]
#   処理: [各成分をvalue=c*a+255*(255-a)として255で四捨五入して割る（Rustのcomposite_on_whiteと同じ）]
#   引数: [image: RGBA画像]
#   戻り値: [RGB画像]
# }
def _composite_on_white(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    data = bytearray()
    for red, green, blue, alpha in _rgba_tuples(rgba):
        for channel in (red, green, blue):
            data.append((channel * alpha + 255 * (255 - alpha) + 127) // 255)
    return Image.frombytes("RGB", rgba.size, bytes(data))


# {
#   責務: [_encode_bmp: RGBA画像を透明度を保つ32bit BMP（V4ヘッダー）へ符号化する]
#   処理: [
#     1: BGRA順・下から上の行順に画素を並べる,
#     2: ビットマスク付きのBITMAPV4HEADERを書き、アルファのマスクを明示する
#   ]
#   引数: [image: RGBA画像]
#   戻り値: [BMPのバイト列。PillowやRust版が透明度付きで読める]
# }
def _encode_bmp(image: Image.Image) -> bytes:
    rgba = image.convert("RGBA")
    width, height = rgba.size
    raw = rgba.tobytes("raw", "BGRA")
    stride = width * 4
    rows = [raw[y * stride : (y + 1) * stride] for y in range(height)]
    pixels = b"".join(reversed(rows))
    header_size = 108
    offset = 14 + header_size
    file_header = b"BM" + struct.pack("<IHHI", offset + len(pixels), 0, 0, offset)
    info = struct.pack(
        "<IiiHHIIiiII4I",
        header_size,
        width,
        height,
        1,
        32,
        3,
        len(pixels),
        2835,
        2835,
        0,
        0,
        0x00FF0000,
        0x0000FF00,
        0x000000FF,
        0xFF000000,
    )
    # 色空間の種別（LCS_sRGB）に続く、未使用の色空間情報（端点・ガンマ）を0で埋める。
    colorspace = b"BGRs" + bytes(48)
    return file_header + info + colorspace + pixels


# {
#   責務: [_encode_gif: RGBA画像を256色以下・半透明なしの1フレームGIFへ符号化する]
#   処理: [
#     1: 完全透明以外のalphaが255でなければ失敗にする,
#     2: 不透明色を出現順に番号付けし、透明用の番号を含めて256を超えれば失敗にする,
#     3: パレット画像として透明番号付きで書き出す
#   ]
#   引数: [image: RGBA画像]
#   戻り値: [GIFのバイト列。表せなければUnsupportedImageError]
# }
def _encode_gif(image: Image.Image) -> bytes:
    rgba = image.convert("RGBA")
    colors: dict[tuple[int, int, int], int] = {}
    has_transparent = False
    for red, green, blue, alpha in _rgba_tuples(rgba):
        if alpha == 0:
            has_transparent = True
        elif alpha == 255:
            colors.setdefault((red, green, blue), len(colors))
        else:
            raise UnsupportedImageError("GIF cannot hold partially transparent pixels")
    if len(colors) + int(has_transparent) > GIF_MAX_COLORS:
        raise UnsupportedImageError("GIF cannot hold more than 256 colors")
    slot = len(colors)
    indices = bytes(
        slot if alpha == 0 else colors[(red, green, blue)]
        for red, green, blue, alpha in _rgba_tuples(rgba)
    )
    palette = [0] * (3 * GIF_MAX_COLORS)
    for (red, green, blue), index in colors.items():
        palette[index * 3 : index * 3 + 3] = [red, green, blue]
    indexed = Image.frombytes("P", rgba.size, indices)
    indexed.putpalette(palette)
    buffer = io.BytesIO()
    if has_transparent:
        indexed.save(buffer, "GIF", transparency=slot, optimize=False)
    else:
        indexed.save(buffer, "GIF", optimize=False)
    return buffer.getvalue()


# {
#   責務: [write_image_file: 拡張子で形式を選んで画像を書き出す]
#   処理: [
#     1: オプションと拡張子の組み合わせを検査する,
#     2: .bmp・.jpg/.jpeg・.gif・.webpは符号化結果をメモリで作り、成功してからファイルへ書く,
#     3: それ以外（.png・拡張子なし等）はdtEd付きのPNGにする（色数が上限超なら従来のPNG）
#   ]
#   引数: [image: RGBA画像, path: 出力先, lossy: 非可逆WebP, quality: 非可逆WebPの品質（既定80）]
#   戻り値: [なし。GIFで表せなければUnsupportedImageError（出力先は作らない）]
#   補足: [ファイルへの書込みは atomic_file.write_atomic_bytes で一時ファイルを経由して置換する。途中で失敗しても既存の出力先は壊れない]
# }
def write_image_file(
    image: Image.Image,
    path: str | Path,
    *,
    lossy: bool = False,
    quality: int | None = None,
) -> None:
    validate_export_options(path, lossy, quality)
    suffix = Path(path).suffix.lower()
    buffer = io.BytesIO()
    if suffix == ".bmp":
        buffer.write(_encode_bmp(image))
    elif suffix in (".jpg", ".jpeg"):
        _composite_on_white(image).save(buffer, "JPEG", quality=DEFAULT_JPEG_QUALITY)
    elif suffix == ".gif":
        buffer.write(_encode_gif(image))
    elif suffix == ".webp":
        if lossy:
            level = DEFAULT_WEBP_QUALITY if quality is None else quality
            image.convert("RGBA").save(buffer, "WEBP", lossless=False, quality=level)
        else:
            image.convert("RGBA").save(buffer, "WEBP", lossless=True, exact=True)
    else:
        # PNGは既定で完成絵形式（dtEd付き）にする。色数が上限を超えるときだけ従来のPNGにする。
        try:
            buffer.write(encode_dot_art_png(image))
        except DotArtError as error:
            if error.detail != "palette":
                raise
            image.save(buffer, "PNG")
    write_atomic_bytes(Path(path), buffer.getvalue())
