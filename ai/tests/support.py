"""テスト用のPNG生成と、データセット用フィクスチャの生成を担当する。"""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


# {
#   責務: [_paeth: テスト用のPaethフィルタ予測子を計算する]
#   処理: [
#     1: 左・上・左上の近似値から最も近い予測値を選ぶ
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
#   責務: [_filter_row: 1行をPNGのフィルタ種別で前処理する]
#   処理: [
#     1: 各バイトから予測値を引いて0から255へ折り返す
#   ]
#   引数: [
#     filter_type: PNGのフィルタ種別（0から4）
#     row: 元の行のバイト列
#     prev: 直前の行のバイト列
#     bpp: 1画素のバイト数
#   ]
#   戻り値: [フィルタ後の行のバイト列]
# }
def _filter_row(filter_type: int, row: bytes, prev: bytes, bpp: int) -> bytes:
    out = bytearray(len(row))
    for i, value in enumerate(row):
        a = row[i - bpp] if i >= bpp else 0
        b = prev[i]
        c = prev[i - bpp] if i >= bpp else 0
        if filter_type == 0:
            pred = 0
        elif filter_type == 1:
            pred = a
        elif filter_type == 2:
            pred = b
        elif filter_type == 3:
            pred = (a + b) // 2
        else:
            pred = _paeth(a, b, c)
        out[i] = (value - pred) & 255
    return bytes(out)


# {
#   責務: [_chunk: PNGチャンクを長さ・種別・CRC付きで組み立てる]
#   処理: [
#     1: 種別と本体からCRC-32を計算して付与する
#   ]
#   引数: [
#     ctype: 4バイトのチャンク種別
#     body: チャンク本体
#   ]
#   戻り値: [チャンク全体のバイト列]
# }
def _chunk(ctype: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(ctype + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", crc)


# {
#   責務: [encode_png: テスト用のPNGバイト列を標準ライブラリだけで作る]
#   処理: [
#     1: IHDRを作り、必要ならPLTE・tRNSを付ける
#     2: 行ごとにフィルタ種別を巡回させて前処理する
#     3: 圧縮してIDATと終端チャンクを付ける
#   ]
#   引数: [
#     width: 画像の幅
#     height: 画像の高さ
#     color_type: PNGの色種別
#     rows: 行ごとの生のチャンネルバイト列
#     palette: 色種別3で使うPLTE本体（省略可）
#     trns: tRNS本体（省略可）
#     interlace: インターレース指定（省略時は0）
#   ]
#   戻り値: [PNGファイルのバイト列]
# }
def encode_png(
    width: int,
    height: int,
    color_type: int,
    rows: list[bytes],
    palette: bytes | None = None,
    trns: bytes | None = None,
    interlace: int = 0,
) -> bytes:
    bpp = CHANNELS[color_type]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, interlace)
    parts = [PNG_SIGNATURE, _chunk(b"IHDR", ihdr)]
    if palette is not None:
        parts.append(_chunk(b"PLTE", palette))
    if trns is not None:
        parts.append(_chunk(b"tRNS", trns))
    raw = bytearray()
    prev = bytes(width * bpp)
    for y, row in enumerate(rows):
        filter_type = y % 5
        raw.append(filter_type)
        raw += _filter_row(filter_type, row, prev, bpp)
        prev = row
    parts.append(_chunk(b"IDAT", zlib.compress(bytes(raw))))
    parts.append(_chunk(b"IEND", b""))
    return b"".join(parts)


# {
#   責務: [rgba_pattern: 種（seed）ごとに異なる決定的なRGBA画素列を作る]
#   処理: [
#     1: 座標と種から3チャンネルの値を計算する
#     2: 不透明のRGBA画素として連結する
#   ]
#   引数: [
#     width: 画像の幅
#     height: 画像の高さ
#     seed: 画像パターンの種
#   ]
#   戻り値: [行優先のRGBAバイト列]
# }
def rgba_pattern(width: int, height: int, seed: int) -> bytes:
    out = bytearray()
    for y in range(height):
        for x in range(width):
            v = ((x * (seed + 1)) + (y * (seed + 3))) % 9
            out += bytes(
                ((v * 28) & 255, (x * 4 + seed * 40) & 255, (y * 4 + seed * 70) & 255, 255)
            )
    return bytes(out)


# {
#   責務: [rgba_to_png: RGBA画素列をタイプ6のPNGへ変換する]
#   処理: [
#     1: 1行ずつ切り出して encode_png へ渡す
#   ]
#   引数: [
#     width: 画像の幅
#     height: 画像の高さ
#     pixels: 行優先のRGBAバイト列
#   ]
#   戻り値: [PNGファイルのバイト列]
# }
def rgba_to_png(width: int, height: int, pixels: bytes) -> bytes:
    stride = width * 4
    rows = [pixels[y * stride : (y + 1) * stride] for y in range(height)]
    return encode_png(width, height, 6, rows)


# {
#   責務: [write_dataset: 画像と manifest.json を一時ディレクトリへ書き出す]
#   処理: [
#     1: 画像のバイト列をファイルへ書く
#     2: samples を manifest.json として書く
#   ]
#   引数: [
#     root: 書き出し先のディレクトリ
#     samples: manifest.json の samples に入れる辞書の列
#     images: 相対パスからPNGバイト列への辞書
#   ]
#   戻り値: [manifest.json のパス]
# }
def write_dataset(root: Path, samples: list[dict], images: dict[str, bytes]) -> Path:
    for name, data in images.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps({"version": 1, "samples": samples}, ensure_ascii=False),
        encoding="utf-8",
    )
    return manifest


# {
#   責務: [make_sample: 権利が揃った有効なmanifest項目を作る]
#   処理: [
#     1: 必須項目を既定値で埋める
#     2: 指定された上書き項目で既定値を置き換える
#   ]
#   引数: [
#     sample_id: 項目の識別子
#     split: 分割名
#     overrides: 既定値を置き換える項目の辞書
#   ]
#   戻り値: [manifest.json の1項目の辞書]
# }
def make_sample(sample_id: str, split: str = "train", **overrides: object) -> dict:
    sample = {
        "sample_id": sample_id,
        "caption": f"{sample_id} の説明文",
        "reference_image": f"images/{sample_id}.png",
        "group": "pixel64",
        "source": "licensed-dataset",
        "license": "CC0-1.0",
        "usage_permitted": True,
        "privacy_reviewed": True,
        "author": f"author-{sample_id}",
        "work_id": f"work-{sample_id}",
        "split": split,
    }
    sample.update(overrides)
    return sample
