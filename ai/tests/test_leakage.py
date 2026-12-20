"""train/validation/testの作者・作品・同一画素・近似重複の漏洩検査を行う。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai.dataset.loader import load_dataset
from ai.dataset.quality import average_hash, hamming_distance
from ai.dataset.png import decode_png
from ai.tests.support import make_sample, rgba_pattern, rgba_to_png, write_dataset


# {
#   責務: [RGBA画像を最近傍法で整数倍に拡大する（解像度違いの作成用）]
#   処理: [
#     1: 出力の各画素に対応する元の画素を求める
#     2: RGBAの4バイトをコピーする
#   ]
#   引数: [
#     width: 元画像の幅
#     height: 元画像の高さ
#     pixels: 元画像のRGBA列
#     factor: 拡大倍率
#   ]
#   戻り値: [拡大後のRGBA列]
# }
def _upscale_nearest(width: int, height: int, pixels: bytes, factor: int) -> bytes:
    out = bytearray()
    for y in range(height * factor):
        for x in range(width * factor):
            i = ((y // factor) * width + (x // factor)) * 4
            out += pixels[i : i + 4]
    return bytes(out)


# {
#   責務: [分割の漏洩検査を行う]
#   フィールド: [
#     _tmp: 一時ディレクトリ
#     root: 検査用データセットのルート
#   ]
# }
class LeakageTest(unittest.TestCase):
    """分割の漏洩検査。"""

    # {
    #   責務: [一時ディレクトリを用意する]
    #   処理: [
    #     1: 一時ディレクトリを作り、rootに設定する
    #   ]
    #   引数: []
    #   戻り値: [なし]
    # }
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    # {
    #   責務: [一時ディレクトリを削除する]
    #   処理: [
    #     1: 一時ディレクトリを片付ける
    #   ]
    #   引数: []
    #   戻り値: [なし]
    # }
    def tearDown(self) -> None:
        self._tmp.cleanup()

    # {
    #   責務: [画像と manifest を書き出し、データセットを読み込む]
    #   処理: [
    #     1: write_dataset で一時ディレクトリへ書く
    #     2: load_dataset で読み込んで返す
    #   ]
    #   引数: [
    #     samples: manifestの項目
    #     images: 相対パスからPNGバイト列
    #   ]
    #   戻り値: [読み込んだDataset]
    # }
    def _load(self, samples: list[dict], images: dict[str, bytes]):
        write_dataset(self.root, samples, images)
        return load_dataset(self.root)

    # {
    #   責務: [種に応じたRGBA画像のPNGを作る]
    #   処理: [
    #     1: rgba_patternで32×32の画素を作る
    #     2: PNGへ変換する
    #   ]
    #   引数: [
    #     name: 用途の名前（未使用）
    #     seed: 画像パターンの種
    #   ]
    #   戻り値: [PNGバイト列]
    # }
    def _image(self, name: str, seed: int) -> bytes:
        return rgba_to_png(32, 32, rgba_pattern(32, 32, seed))

    # {
    #   責務: [同じ作品が分割を跨ぐとtrain以外が除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_same_work_across_splits_is_rejected_from_non_train(self) -> None:
        samples = [
            make_sample("train1", split="train", work_id="w-shared"),
            make_sample("test1", split="test", work_id="w-shared"),
        ]
        images = {
            s["reference_image"]: self._image(s["sample_id"], i) for i, s in enumerate(samples)
        }
        dataset = self._load(samples, images)
        self.assertEqual([s.sample_id for s in dataset.samples], ["train1"])
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("test1", "split_leak")]
        )

    # {
    #   責務: [同じ作者が分割を跨ぐと除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_same_author_across_splits_is_rejected(self) -> None:
        samples = [
            make_sample("train1", split="train", author="a-shared"),
            make_sample("val1", split="validation", author="a-shared"),
        ]
        images = {
            s["reference_image"]: self._image(s["sample_id"], i) for i, s in enumerate(samples)
        }
        dataset = self._load(samples, images)
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("val1", "split_leak")]
        )

    # {
    #   責務: [同一画素が分割を跨ぐと除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_identical_pixels_across_splits_are_rejected(self) -> None:
        image = self._image("same", 0)
        samples = [make_sample("train1", split="train"), make_sample("test1", split="test")]
        dataset = self._load(samples, {s["reference_image"]: image for s in samples})
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("test1", "split_leak")]
        )

    # {
    #   責務: [解像度違いの近似重複が分割を跨ぐと除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_resolution_variant_across_splits_is_detected_as_near_duplicate(self) -> None:
        base = rgba_pattern(16, 16, seed=3)
        small = rgba_to_png(16, 16, base)
        large = rgba_to_png(32, 32, _upscale_nearest(16, 16, base, 2))
        samples = [make_sample("train1", split="train"), make_sample("test1", split="test")]
        dataset = self._load(
            samples,
            {"images/train1.png": small, "images/test1.png": large},
        )
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("test1", "split_leak")]
        )

    # {
    #   責務: [同一split内の同一画素が後の項目から除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_exact_duplicates_within_one_split_are_rejected(self) -> None:
        image = self._image("dup", 4)
        samples = [make_sample("a", split="train"), make_sample("b", split="train")]
        dataset = self._load(samples, {s["reference_image"]: image for s in samples})
        self.assertEqual([s.sample_id for s in dataset.samples], ["a"])
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("b", "duplicate_pixels")]
        )

    # {
    #   責務: [重ならない作品が全て採用されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_disjoint_works_are_all_accepted(self) -> None:
        samples = [make_sample("a", split="train"), make_sample("b", split="test")]
        images = {"images/a.png": self._image("a", 5), "images/b.png": self._image("b", 6)}
        dataset = self._load(samples, images)
        self.assertEqual(dataset.rejections, ())
        self.assertEqual(len(dataset.samples), 2)

    # {
    #   責務: [平均ハッシュが解像度に不変で、別画像とは異なることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_average_hash_is_stable_across_resolution_and_differs_for_other_images(self) -> None:
        base = rgba_pattern(16, 16, seed=3)
        same = decode_png(rgba_to_png(32, 32, _upscale_nearest(16, 16, base, 2)))
        other = decode_png(rgba_to_png(16, 16, rgba_pattern(16, 16, seed=9)))
        original = decode_png(rgba_to_png(16, 16, base))
        self.assertEqual(average_hash(original), average_hash(same))
        self.assertGreater(hamming_distance(average_hash(original), average_hash(other)), 5)


if __name__ == "__main__":
    unittest.main()
