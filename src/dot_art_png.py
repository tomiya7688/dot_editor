"""完成絵形式: 補助チャンク dtEd にドット絵の情報を持つPNGの書き出しと読込（Rust版 dot_art_png の参照実装）。"""

from __future__ import annotations

import binascii
import io
import json
import struct
import zlib
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DOT_ART_CHUNK = b"dtEd"
DOT_ART_FORMAT_VERSION = 1
MAX_PALETTE_COLORS = 65_536
MAX_SCALE = 1024
MAX_AUTHOR_BYTES = 256
MAX_CHUNK_BYTES = 2 * 1024 * 1024
# {
#   責務: [MAX_DIMENSION: ドット絵PNGの幅と高さの各上限（8192）を固定する]
#   処理: [
#     1: 作品の辺の上限（resolution_field.MAX_DIMENSIONと同じ値）をここでも使う
#   ]
#   引数: []
#   戻り値: [辺の上限（画素）]
#   補足: [総画素数の上限（MAX_PIXELS）と両方で判定する]
# }
MAX_DIMENSION = 8192
# {
#   責務: [MAX_PIXELS: ドット絵PNGの総画素数の上限（33,177,600 = 7680×4320）を固定する]
#   処理: [
#     1: 作品の総画素数の上限（resolution_field.MAX_PIXELSと同じ値）をここでも使う
#   ]
#   引数: []
#   戻り値: [総画素数の上限（画素）]
#   補足: [辺の上限（MAX_DIMENSION）と両方で判定する]
# }
MAX_PIXELS = 33_177_600


# {
#   責務: [DotArtError: 完成絵形式の書き出し・読込の失敗を種別つきで表す]
#   フィールド: [kind: 種別名（NotPng・Corrupt・InvalidHeader・InvalidJson・UnknownVersion・ResolutionMismatch・InvalidField）, detail: キー名や版などの補足]
# }
class DotArtError(Exception):
    # {
    #   責務: [__init__: 種別と補足からエラーを作る]
    #   処理: [1: 種別と補足を保持し、メッセージを組み立てる]
    #   引数: [kind: 種別名, detail: 補足（任意）]
    #   戻り値: [なし]
    # }
    def __init__(self, kind: str, detail: object = None) -> None:
        self.kind = kind
        self.detail = detail
        super().__init__(kind if detail is None else f"{kind}: {detail}")


# {
#   責務: [DotArtInfo: dtEd から読み取ったドット絵の情報]
#   フィールド: [format_version: 形式の版, width: 幅, height: 高さ, scale: 拡大率の目安, palette: 使った色（RGBA）, author: 作者表記]
# }
@dataclass(frozen=True)
class DotArtInfo:
    format_version: int
    width: int
    height: int
    scale: int
    palette: list[tuple[int, int, int, int]]
    author: str | None = None


# {
#   責務: [DotArtPng: 読み込んだPNGの寸法と、ドット絵情報（あれば）]
#   フィールド: [width: IHDRの幅, height: IHDRの高さ, info: dtEdの内容。無ければNone]
# }
@dataclass(frozen=True)
class DotArtPng:
    width: int
    height: int
    info: DotArtInfo | None = field(default=None)


# {
#   責務: [_chunk: PNGのチャンク（長さ・種別・中身・CRC）を組み立てる]
#   処理: [1: 種別と中身のCRC-32を計算して連結する]
#   引数: [kind: 4バイトの種別, data: 中身]
#   戻り値: [チャンクのバイト列]
# }
def _chunk(kind: bytes, data: bytes) -> bytes:
    crc = binascii.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


# {
#   責務: [dot_art_chunk_data: 画像から dtEd の中身（UTF-8のJSON）を作る]
#   処理: [
#     1: 拡大率・作者表記を検証する,
#     2: 使った色を重複なく昇順で集め、上限を超えればInvalidField(palette)にする,
#     3: キー昇順・空白なしのJSONにする（Rust版のserde_jsonと同じ並び）
#   ]
#   引数: [image: RGBA画像, scale: 拡大率（1〜1024）, author: 作者表記（任意）]
#   戻り値: [JSONのバイト列]
# }
def dot_art_chunk_data(image: Image.Image, scale: int = 1, author: str | None = None) -> bytes:
    if not 1 <= scale <= MAX_SCALE:
        raise DotArtError("InvalidField", "scale")
    if author is not None and len(author.encode("utf-8")) > MAX_AUTHOR_BYTES:
        raise DotArtError("InvalidField", "author")
    rgba = image.convert("RGBA")
    colors = rgba.getcolors(MAX_PALETTE_COLORS + 1)
    if colors is None:
        raise DotArtError("InvalidField", "palette")
    palette = sorted(color for _, color in colors)
    meta: dict[str, Any] = {
        "format_version": DOT_ART_FORMAT_VERSION,
        "width": rgba.width,
        "height": rgba.height,
        "scale": scale,
        "palette": [list(color) for color in palette],
    }
    if author is not None:
        meta["author"] = author
    data = json.dumps(meta, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    if len(data) > MAX_CHUNK_BYTES:
        raise DotArtError("InvalidField", "size")
    return data


# {
#   責務: [insert_dot_art_chunk: 符号化済みのPNGへ dtEd をIHDRの直後に挿入する]
#   処理: [1: 署名とIHDRの長さ・種別を確認する, 2: IHDRの直後へチャンクを挟む]
#   引数: [png: PNGのバイト列, data: dtEdの中身]
#   戻り値: [dtEd付きのPNGのバイト列]
# }
def insert_dot_art_chunk(png: bytes, data: bytes) -> bytes:
    end = 8 + 12 + 13
    if png[:8] != PNG_SIGNATURE or png[12:16] != b"IHDR" or len(png) < end:
        raise DotArtError("InvalidHeader")
    return png[:end] + _chunk(DOT_ART_CHUNK, data) + png[end:]


# {
#   責務: [encode_dot_art_png: dtEd付きの完成絵PNGを作る]
#   処理: [1: RGBAのPNGを符号化する, 2: dtEdを作ってIHDRの直後に入れる]
#   引数: [image: 画像, scale: 拡大率, author: 作者表記]
#   戻り値: [PNGのバイト列]
# }
def encode_dot_art_png(image: Image.Image, scale: int = 1, author: str | None = None) -> bytes:
    rgba = image.convert("RGBA")
    data = dot_art_chunk_data(rgba, scale, author)
    buffer = io.BytesIO()
    rgba.save(buffer, "PNG")
    return insert_dot_art_chunk(buffer.getvalue(), data)


# {
#   責務: [read_dot_art_png: PNGのチャンクを検査し、dtEdがあれば取り出して検証する]
#   処理: [
#     1: 署名と全チャンクの長さ・CRCを検査する,
#     2: 先頭IHDR・末尾IEND・IDAT有りを確認する,
#     3: dtEdがあれば8bit RGBAを確認しJSONを検証する,
#     4: 無ければ寸法だけ返す
#   ]
#   引数: [data: PNGファイルの全バイト列]
#   戻り値: [DotArtPng。壊れた入力はDotArtError（kind付き）]
# }
def read_dot_art_png(data: bytes) -> DotArtPng:
    if data[:8] != PNG_SIGNATURE:
        raise DotArtError("NotPng")
    position = 8
    header: bytes | None = None
    dot_art: bytes | None = None
    has_idat = False
    ended = False
    while position < len(data):
        if ended or position + 8 > len(data):
            raise DotArtError("Corrupt")
        (length,) = struct.unpack_from(">I", data, position)
        kind = data[position + 4 : position + 8]
        data_end = position + 8 + length
        if length > 0x7FFFFFFF or data_end + 4 > len(data):
            raise DotArtError("Corrupt")
        body = data[position + 8 : data_end]
        (stored,) = struct.unpack_from(">I", data, data_end)
        if stored != binascii.crc32(kind + body) & 0xFFFFFFFF:
            raise DotArtError("Corrupt")
        if header is None and kind != b"IHDR":
            raise DotArtError("Corrupt")
        if kind == b"IHDR":
            if header is not None:
                raise DotArtError("Corrupt")
            if len(body) != 13:
                raise DotArtError("InvalidHeader")
            header = body
        elif kind == b"IDAT":
            has_idat = True
        elif kind == b"IEND":
            ended = True
        elif kind == DOT_ART_CHUNK:
            if dot_art is not None:
                raise DotArtError("Corrupt")
            dot_art = body
        position = data_end + 4
    if header is None or not ended or not has_idat:
        raise DotArtError("Corrupt")
    width, height = struct.unpack(">II", header[:8])
    info = None
    if dot_art is not None:
        if header[8:] != bytes([8, 6, 0, 0, 0]):
            raise DotArtError("InvalidHeader")
        info = _parse_info(dot_art, width, height)
    return DotArtPng(width, height, info)


# {
#   責務: [_integer: JSONオブジェクトから整数のキーを取り出す]
#   処理: [1: キーが無い・整数でない・負のときInvalidFieldにする]
#   引数: [obj: JSONオブジェクト, name: キー名]
#   戻り値: [整数]
# }
def _integer(obj: dict[str, Any], name: str) -> int:
    value = obj.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DotArtError("InvalidField", name)
    return value


# {
#   責務: [_parse_info: dtEdのJSONを検証してドット絵の情報にする]
#   処理: [1: サイズとJSONオブジェクトを確認する, 2: 版を確認する, 3: 解像度をIHDRと照合し、拡大率・パレット・作者を範囲検査する]
#   引数: [data: dtEdの中身, width: IHDRの幅, height: IHDRの高さ]
#   戻り値: [DotArtInfo。不正ならDotArtError]
# }
def _parse_info(data: bytes, width: int, height: int) -> DotArtInfo:
    if len(data) > MAX_CHUNK_BYTES:
        raise DotArtError("InvalidField", "size")
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise DotArtError("InvalidJson") from None
    if not isinstance(obj, dict):
        raise DotArtError("InvalidJson")
    version = _integer(obj, "format_version")
    if version != DOT_ART_FORMAT_VERSION:
        raise DotArtError("UnknownVersion", version)
    if _integer(obj, "width") != width or _integer(obj, "height") != height:
        raise DotArtError("ResolutionMismatch")
    if not (
        0 < width <= MAX_DIMENSION and 0 < height <= MAX_DIMENSION and width * height <= MAX_PIXELS
    ):
        raise DotArtError("InvalidField", "width")
    scale = _integer(obj, "scale")
    if not 1 <= scale <= MAX_SCALE:
        raise DotArtError("InvalidField", "scale")
    entries = obj.get("palette")
    if not isinstance(entries, list) or len(entries) > min(MAX_PALETTE_COLORS, width * height):
        raise DotArtError("InvalidField", "palette")
    palette: list[tuple[int, int, int, int]] = []
    for entry in entries:
        if (
            not isinstance(entry, list)
            or len(entry) != 4
            or any(
                isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in entry
            )
        ):
            raise DotArtError("InvalidField", "palette")
        palette.append((entry[0], entry[1], entry[2], entry[3]))
    author = obj.get("author")
    if author is not None and (
        not isinstance(author, str) or len(author.encode("utf-8")) > MAX_AUTHOR_BYTES
    ):
        raise DotArtError("InvalidField", "author")
    return DotArtInfo(version, width, height, scale, palette, author)
