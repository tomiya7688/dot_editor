"""完成絵形式（PNGの補助チャンク dtEd）の書き出しと読込の回帰テスト。"""

from __future__ import annotations

import binascii
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from dot_art_png import DotArtError, encode_dot_art_png, read_dot_art_png
from pixel_backend import write_image_file

RED = (255, 0, 0, 255)
BLUE = (0, 0, 255, 128)


# {
#   責務: [sample_image: 2色の小さなRGBA画像を作る]
#   処理: [1: 3x2の画像に赤と半透明の青を置く]
#   引数: []
#   戻り値: [RGBA画像]
# }
def sample_image() -> Image.Image:
    image = Image.new("RGBA", (3, 2), RED)
    image.putpixel((1, 0), BLUE)
    return image


# {
#   責務: [chunks_of: PNGのチャンクの（種別, 中身）を順に取り出す]
#   処理: [1: 署名の後を長さ・種別・中身・CRCで分解する]
#   引数: [png: PNGのバイト列]
#   戻り値: [（種別, 中身）の一覧]
# }
def chunks_of(png: bytes) -> list[tuple[bytes, bytes]]:
    result = []
    position = 8
    while position < len(png):
        (length,) = struct.unpack_from(">I", png, position)
        result.append((png[position + 4 : position + 8], png[position + 8 : position + 8 + length]))
        position += 12 + length
    return result


# {
#   責務: [with_chunk: 既存PNGのIHDRの直後へ任意の中身のdtEdを入れる]
#   処理: [1: CRCを正しく計算したdtEdを挿入する]
#   引数: [png: PNGのバイト列, data: dtEdの中身]
#   戻り値: [PNGのバイト列]
# }
def with_chunk(png: bytes, data: bytes) -> bytes:
    crc = binascii.crc32(b"dtEd" + data) & 0xFFFFFFFF
    chunk = struct.pack(">I", len(data)) + b"dtEd" + data + struct.pack(">I", crc)
    return png[:33] + chunk + png[33:]


# {
#   責務: [DotArtPngTest: dtEd付きPNGの読み書きを検証するテスト群]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class DotArtPngTest(unittest.TestCase):
    # {
    #   責務: [test_chunk_follows_ihdr_with_expected_json: dtEdがIHDRの直後にあり中身が期待のJSONであることを確かめる]
    #   処理: [1: 書き出して分解しJSONと読み戻した情報を比べる]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_chunk_follows_ihdr_with_expected_json(self) -> None:
        png = encode_dot_art_png(sample_image(), scale=4, author="作者")
        chunks = chunks_of(png)
        self.assertEqual(chunks[0][0], b"IHDR")
        self.assertEqual(chunks[1][0], b"dtEd")
        meta = json.loads(chunks[1][1])
        self.assertEqual(meta["width"], 3)
        self.assertEqual(meta["height"], 2)
        self.assertEqual(meta["scale"], 4)
        self.assertEqual(meta["author"], "作者")
        self.assertEqual(meta["format_version"], 1)
        self.assertEqual(meta["palette"], [[0, 0, 255, 128], [255, 0, 0, 255]])
        info = read_dot_art_png(png).info
        self.assertEqual(info.scale, 4)
        self.assertEqual(info.author, "作者")

    # {
    #   責務: [test_pixels_survive_in_pillow: Pillowで開いても画素が変わらないことを確かめる]
    #   処理: [1: 書き出したPNGをPillowで読み画素列を比べる]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_pixels_survive_in_pillow(self) -> None:
        image = sample_image()
        with Image.open(io.BytesIO(encode_dot_art_png(image))) as opened:
            opened.load()
            self.assertEqual(list(opened.convert("RGBA").getdata()), list(image.getdata()))

    # {
    #   責務: [test_write_image_file_defaults_to_dot_art_for_png_only: PNGだけが既定でdtEd付きになることを確かめる]
    #   処理: [1: 各拡張子で保存しdtEdの有無を調べる]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_write_image_file_defaults_to_dot_art_for_png_only(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            png = Path(folder) / "a.png"
            write_image_file(sample_image(), png)
            self.assertEqual(read_dot_art_png(png.read_bytes()).info.scale, 1)
            for name in ("a.bmp", "a.gif", "a.jpg", "a.webp"):
                path = Path(folder) / name
                write_image_file(Image.new("RGBA", (3, 2), RED), path)
                self.assertNotIn(b"dtEd", path.read_bytes())

    # {
    #   責務: [test_png_without_dt_ed_is_readable: dtEdの無い普通のPNGも読めることを確かめる]
    #   処理: [1: Pillowで保存したPNGを読み情報が無いことを調べる]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_png_without_dt_ed_is_readable(self) -> None:
        buffer = io.BytesIO()
        sample_image().save(buffer, "PNG")
        result = read_dot_art_png(buffer.getvalue())
        self.assertEqual((result.width, result.height, result.info), (3, 2, None))

    # {
    #   責務: [test_broken_inputs_report_kinds: 壊れた入力が種別付きのエラーになることを確かめる]
    #   処理: [1: 壊したデータを読み込みエラーの種別を比べる]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_broken_inputs_report_kinds(self) -> None:
        png = encode_dot_art_png(sample_image())
        buffer = io.BytesIO()
        sample_image().save(buffer, "PNG")
        plain = buffer.getvalue()
        good = json.loads(chunks_of(png)[1][1])

        # {
        #   責務: [kind: 読み込みで起きるエラーの種別を返す]
        #   処理: [1: 読み込みを実行しDotArtErrorの種別を取り出す]
        #   引数: [data: PNGのバイト列]
        #   戻り値: [エラーの種別文字列]
        # }
        def kind(data: bytes) -> str:
            with self.assertRaises(DotArtError) as caught:
                read_dot_art_png(data)
            return caught.exception.kind

        # {
        #   責務: [dumped: 値を差し替えたdtEd付きPNGを作る]
        #   処理: [1: 正しいJSONへ変更を重ねてチャンクに入れる]
        #   引数: [changes: 差し替えるフィールド]
        #   戻り値: [PNGのバイト列]
        # }
        def dumped(**changes: object) -> bytes:
            return with_chunk(plain, json.dumps({**good, **changes}).encode())

        self.assertEqual(kind(b"nope"), "NotPng")
        self.assertEqual(kind(png[:-5]), "Corrupt")
        flipped = bytearray(png)
        flipped[40] ^= 0xFF
        self.assertEqual(kind(bytes(flipped)), "Corrupt")
        self.assertEqual(kind(with_chunk(plain, b"{broken")), "InvalidJson")
        self.assertEqual(kind(dumped(format_version=2)), "UnknownVersion")
        self.assertEqual(kind(dumped(width=9)), "ResolutionMismatch")
        self.assertEqual(kind(dumped(scale=0)), "InvalidField")
        self.assertEqual(kind(dumped(palette=[[1, 2, 3]])), "InvalidField")
        self.assertEqual(kind(dumped(author="x" * 257)), "InvalidField")

    # {
    #   責務: [test_write_limits: 書き出しの上限を超えるとエラーになることを確かめる]
    #   処理: [1: 大きすぎる倍率と作者名で書き出す]
    #   引数: [self: テスト本体]
    #   戻り値: [なし]
    # }
    def test_write_limits(self) -> None:
        with self.assertRaises(DotArtError):
            encode_dot_art_png(sample_image(), scale=1025)
        with self.assertRaises(DotArtError):
            encode_dot_art_png(sample_image(), author="x" * 257)


if __name__ == "__main__":
    unittest.main()
