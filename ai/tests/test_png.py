"""PNG復号の正常系と拒否（壊れた画像・サイズ超過）を検査する。"""

from __future__ import annotations

import struct
import unittest
import zlib

from ai.dataset.png import MAX_DIMENSION, PngError, PngTooLargeError, decode_png
from ai.tests.support import encode_png, rgba_pattern


# {
#   責務: [PNG復号の検査を行う]
#   フィールド: [なし]
# }
class DecodePngTest(unittest.TestCase):
    """PNG復号の検査。"""

    # {
    #   責務: [5種類のフィルタを含むRGBA画像が正しく復号されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_all_filter_types_round_trip_rgba(self) -> None:
        width, height = 7, 10
        pixels = rgba_pattern(width, height, seed=2)
        stride = width * 4
        rows = [pixels[y * stride : (y + 1) * stride] for y in range(height)]
        image = decode_png(encode_png(width, height, 6, rows))
        self.assertEqual((image.width, image.height), (width, height))
        self.assertEqual(image.pixels, pixels)

    # {
    #   責務: [RGB・グレー・グレー+αがRGBAへ変換されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_rgb_gray_and_gray_alpha_are_converted_to_rgba(self) -> None:
        rgb = encode_png(2, 1, 2, [bytes([10, 20, 30, 40, 50, 60])])
        gray = encode_png(2, 1, 0, [bytes([7, 9])])
        gray_alpha = encode_png(2, 1, 4, [bytes([7, 128, 9, 0])])
        self.assertEqual(decode_png(rgb).pixels, bytes([10, 20, 30, 255, 40, 50, 60, 255]))
        self.assertEqual(decode_png(gray).pixels, bytes([7, 7, 7, 255, 9, 9, 9, 255]))
        self.assertEqual(decode_png(gray_alpha).pixels, bytes([7, 7, 7, 128, 9, 9, 9, 0]))

    # {
    #   責務: [パレット画像が色と透明度付きで展開されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_palette_image_is_expanded_to_rgba(self) -> None:
        palette = bytes([255, 0, 0, 0, 0, 255])
        png = encode_png(3, 1, 3, [bytes([0, 1, 0])], palette=palette, trns=bytes([128]))
        self.assertEqual(
            decode_png(png).pixels,
            bytes([255, 0, 0, 128, 0, 0, 255, 255, 255, 0, 0, 128]),
        )

    # {
    #   責務: [パレット番号が範囲外のPNGが拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_palette_index_out_of_range_is_rejected(self) -> None:
        png = encode_png(1, 1, 3, [bytes([5])], palette=bytes([0, 0, 0]))
        with self.assertRaises(PngError):
            decode_png(png)

    # {
    #   責務: [署名が不正なファイルが拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_bad_signature_is_rejected(self) -> None:
        png = encode_png(1, 1, 6, [bytes([1, 2, 3, 4])])
        with self.assertRaises(PngError):
            decode_png(b"GIF89a" + png[8:])

    # {
    #   責務: [CRCが一致しないチャンクが拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_crc_mismatch_is_rejected(self) -> None:
        png = bytearray(encode_png(1, 1, 6, [bytes([1, 2, 3, 4])]))
        idat = png.index(b"IDAT")
        png[idat + 5] ^= 0xFF  # IDAT本体を1バイト壊し、CRCと一致しない状態にする
        with self.assertRaises(PngError):
            decode_png(bytes(png))

    # {
    #   責務: [壊れたdeflateデータがPngErrorとして拒否されることを検査する]
    #   処理: [
    #     1: IDAT本体を不正なzlibデータに差し替え、CRCを正しく付け直して復号する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_broken_deflate_data_is_rejected(self) -> None:
        png = encode_png(1, 1, 6, [bytes([1, 2, 3, 4])])
        start = png.index(b"IDAT") - 4
        (length,) = struct.unpack(">I", png[start : start + 4])
        body = b"\xff" * 8
        chunk = struct.pack(">I", len(body)) + b"IDAT" + body
        chunk += struct.pack(">I", zlib.crc32(b"IDAT" + body) & 0xFFFFFFFF)
        with self.assertRaises(PngError):
            decode_png(png[:start] + chunk + png[start + 12 + length :])

    # {
    #   責務: [途中で切れたPNGが拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_truncated_file_is_rejected(self) -> None:
        png = encode_png(4, 4, 6, [bytes(16)] * 4)
        with self.assertRaises(PngError):
            decode_png(png[: len(png) // 2])

    # {
    #   責務: [インターレースのPNGが未対応として拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_interlaced_image_is_rejected(self) -> None:
        png = encode_png(1, 1, 6, [bytes([1, 2, 3, 4])], interlace=1)
        with self.assertRaises(PngError):
            decode_png(png)

    # {
    #   責務: [上限超過の幅が展開前に拒否されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_oversized_dimensions_are_rejected_before_inflating(self) -> None:
        png = bytearray(encode_png(1, 1, 6, [bytes([1, 2, 3, 4])]))
        # IHDRの幅を上限超過の値へ書き換え、CRCを正しく付け直す
        ihdr_body = struct.pack(">IIBBBBB", MAX_DIMENSION + 1, 1, 8, 6, 0, 0, 0)
        crc = zlib.crc32(b"IHDR" + ihdr_body) & 0xFFFFFFFF
        png[16:29] = ihdr_body
        png[29:33] = struct.pack(">I", crc)
        with self.assertRaises(PngTooLargeError):
            decode_png(bytes(png))


if __name__ == "__main__":
    unittest.main()
