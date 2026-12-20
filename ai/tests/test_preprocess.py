"""前処理仕様・チェックサム・Actor向けの見せ方を検査する。"""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ai.dataset.loader import load_dataset
from ai.dataset.png import decode_png
from ai.dataset.preprocess import HIGHRES, PIXEL64, PreprocessError, apply_preprocess
from ai.tests.support import make_sample, rgba_pattern, rgba_to_png, write_dataset


# {
#   責務: [block×blockごとに黒と白を交互に置いたRGBA画像を作る]
#   処理: [
#     1: 座標ごとに黒か白を決める
#     2: RGBAの画素として連結する
#   ]
#   引数: [
#     width: 幅
#     height: 高さ
#     block: 1マスの大きさ
#   ]
#   戻り値: [PNGバイト列の元になるRGBA列]
# }
def _block_image(width: int, height: int, block: int) -> bytes:
    """block×block ごとに黒と白を交互に置いたRGBA画像を作る。"""
    out = bytearray()
    for y in range(height):
        for x in range(width):
            v = 255 if ((x // block) + (y // block)) % 2 == 0 else 0
            out += bytes((v, v, v, 255))
    return bytes(out)


# {
#   責務: [前処理と仕様の検査を行う]
#   フィールド: [なし]
# }
class PreprocessTest(unittest.TestCase):
    """前処理と仕様の検査。"""

    # {
    #   責務: [128×128を64×64へ領域平均で縮小できることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_pixel64_box_average_halves_a_128_image(self) -> None:
        image = decode_png(rgba_to_png(128, 128, _block_image(128, 128, block=2)))
        out = apply_preprocess(image, PIXEL64)
        self.assertEqual((out.width, out.height), (64, 64))
        # 2×2の箇所は全て同じ値になるため、縮小後も黒白の市松になる
        self.assertEqual(out.pixels[0:4], bytes((255, 255, 255, 255)))
        self.assertEqual(out.pixels[4:8], bytes((0, 0, 0, 255)))

    # {
    #   責務: [混在する2×2領域の平均が四捨五入で求まることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_pixel64_averages_mixed_blocks(self) -> None:
        # 128×128の左端2列を黒、残りを白にすると、先頭の2×2領域の平均は約128になる
        pixels = bytearray(b"\xff" * (128 * 128 * 4))
        for y in range(128):
            for x in range(2):
                if x == 0:
                    i = (y * 128 + x) * 4
                    pixels[i : i + 4] = bytes((0, 0, 0, 255))
        image = decode_png(rgba_to_png(128, 128, bytes(pixels)))
        out = apply_preprocess(image, PIXEL64)
        self.assertEqual(out.pixels[0:4], bytes((128, 128, 128, 255)))

    # {
    #   責務: [小さい画像が最近傍法で64×64へ拡大されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_pixel64_upscales_small_images_with_nearest(self) -> None:
        image = decode_png(rgba_to_png(1, 1, bytes((10, 20, 30, 40))))
        out = apply_preprocess(image, PIXEL64)
        self.assertEqual(out.pixels, bytes((10, 20, 30, 40)) * (64 * 64))

    # {
    #   責務: [高画質の長辺の下限・上限が検査されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_highres_checks_long_side_bounds(self) -> None:
        spec = replace(HIGHRES, min_long_side=4, max_long_side=8)
        small = decode_png(rgba_to_png(2, 2, bytes(16)))
        fine = decode_png(rgba_to_png(8, 4, bytes(8 * 4 * 4)))
        with self.assertRaises(PreprocessError):
            apply_preprocess(small, spec)
        self.assertIs(apply_preprocess(fine, spec), fine)

    # {
    #   責務: [仕様のチェックサムが安定し、パラメータ変更で変わることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_spec_checksum_is_stable_and_changes_with_parameters(self) -> None:
        self.assertEqual(PIXEL64.checksum(), replace(PIXEL64).checksum())
        self.assertNotEqual(PIXEL64.checksum(), replace(PIXEL64, width=32, height=32).checksum())
        self.assertNotEqual(PIXEL64.checksum(), HIGHRES.checksum())

    # {
    #   責務: [前処理後のチェックサムが再現することを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_dataset_preprocessed_checksum_is_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            samples = [make_sample("a"), make_sample("b", group="highres", split="test")]
            images = {
                "images/a.png": rgba_to_png(64, 64, rgba_pattern(64, 64, 1)),
                "images/b.png": rgba_to_png(300, 300, rgba_pattern(300, 300, 2)),
            }
            write_dataset(root, samples, images)
            first = load_dataset(root)
            second = load_dataset(root)
        self.assertEqual(first.checksum, second.checksum)
        self.assertEqual(
            [s.preprocessed_sha256 for s in first.samples],
            [s.preprocessed_sha256 for s in second.samples],
        )
        self.assertEqual(len(first.samples), 2)


# {
#   責務: [Actorへ渡す内容の検査を行う]
#   フィールド: [なし]
# }
class ActorViewTest(unittest.TestCase):
    """Actorへ渡す内容の検査。"""

    # {
    #   責務: [Actor向けの内容がcaptionと制約だけであることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_actor_view_contains_only_caption_and_constraints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_dataset(
                root,
                [make_sample("a")],
                {"images/a.png": rgba_to_png(64, 64, rgba_pattern(64, 64, 1))},
            )
            sample = load_dataset(root).samples[0]
        view = sample.actor_view()
        self.assertEqual(set(view), {"caption", "constraints"})
        self.assertEqual(view["caption"], "a の説明文")
        text = json.dumps(view, ensure_ascii=False)
        for forbidden in (
            "images/",
            ".png",
            "reference",
            sample.pixel_sha256,
            sample.author,
            f'"{sample.split}"',
        ):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
