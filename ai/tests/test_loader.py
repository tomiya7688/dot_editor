"""画像と文章のloaderについて、権利・画像検査・禁止項目・再現性を検査する。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ai.dataset.loader import load_dataset
from ai.tests.support import make_sample, rgba_pattern, rgba_to_png, write_dataset


# {
#   責務: [検査を通る64×64のPNGを作る]
#   処理: [
#     1: rgba_patternで64×64の画素を作る
#     2: PNGへ変換する
#   ]
#   引数: []
#   戻り値: [PNGバイト列]
# }
def _good_image() -> bytes:
    return rgba_to_png(64, 64, rgba_pattern(64, 64, seed=1))


# {
#   責務: [loaderの検査を行う]
#   フィールド: [
#     _tmp: 一時ディレクトリ
#     root: 検査用データセットのルート
#   ]
# }
class LoaderTest(unittest.TestCase):
    """loaderの検査。"""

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
    #     1: 画像が省略されたら検査用の既定画像を用意する
    #     2: write_dataset で書き、load_dataset で読む
    #   ]
    #   引数: [
    #     samples: manifestの項目
    #     images: 相対パスからPNGバイト列（Noneなら既定）
    #     kwargs: load_datasetへ渡す上限値
    #   ]
    #   戻り値: [読み込んだDataset]
    # }
    def _load(self, samples: list[dict], images: dict[str, bytes] | None = None, **kwargs):
        if images is None:
            images = {
                s["reference_image"]: _good_image() for s in samples if "reference_image" in s
            }
        write_dataset(self.root, samples, images)
        return load_dataset(self.root, **kwargs)

    # {
    #   責務: [画像と説明文の対が読み込まれることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_image_and_caption_pair_is_loaded(self) -> None:
        dataset = self._load([make_sample("s1")])
        self.assertEqual(dataset.rejections, ())
        self.assertEqual(len(dataset.samples), 1)
        sample = dataset.samples[0]
        self.assertEqual(sample.caption, "s1 の説明文")
        self.assertEqual((sample.image_width, sample.image_height), (64, 64))
        self.assertEqual(len(sample.pixel_sha256), 64)

    # {
    #   責務: [権利情報が不足・拒否の項目が理由付きで除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_entries_without_rights_are_rejected_with_reason(self) -> None:
        samples = [
            make_sample("no_license", license=""),
            make_sample("no_source", source=None),
            make_sample("unknown_license", license="unknown"),
            make_sample("denied", usage_permitted=False),
            make_sample("no_privacy", privacy_reviewed=False),
            make_sample("ok"),
        ]
        dataset = self._load(samples)
        reasons = {r.sample_id: r.reason for r in dataset.rejections}
        self.assertEqual(reasons["no_license"], "rights_missing")
        self.assertEqual(reasons["no_source"], "rights_missing")
        self.assertEqual(reasons["unknown_license"], "rights_missing")
        self.assertEqual(reasons["denied"], "rights_denied")
        self.assertEqual(reasons["no_privacy"], "privacy_not_cleared")
        self.assertEqual([s.sample_id for s in dataset.samples], ["ok"])

    # {
    #   責務: [壊れた画像が除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_broken_image_is_rejected(self) -> None:
        dataset = self._load([make_sample("broken")], {"images/broken.png": b"not a png"})
        self.assertEqual(
            [(r.sample_id, r.reason) for r in dataset.rejections], [("broken", "image_invalid")]
        )

    # {
    #   責務: [上限を超えるファイルが除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_oversized_file_is_rejected(self) -> None:
        dataset = self._load([make_sample("big")], max_file_bytes=10)
        self.assertEqual([r.reason for r in dataset.rejections], ["image_too_large"])

    # {
    #   責務: [上限を超える大きさの画像が除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_oversized_dimensions_are_rejected(self) -> None:
        image = rgba_to_png(64, 64, rgba_pattern(64, 64, seed=1))
        dataset = self._load([make_sample("wide")], {"images/wide.png": image}, max_dimension=32)
        self.assertEqual([r.reason for r in dataset.rejections], ["image_too_large"])

    # {
    #   責務: [教師コマンド系の項目が禁止されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_teacher_command_fields_are_forbidden(self) -> None:
        for key in ("commands", "trajectory", "color_labels"):
            with self.subTest(key=key):
                dataset = self._load([make_sample("teacher", **{key: [1, 2]})])
                self.assertEqual([r.reason for r in dataset.rejections], ["forbidden_field"])

    # {
    #   責務: [欠落画像とパスの脱出が除外されることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_missing_image_and_path_escape_are_rejected(self) -> None:
        samples = [
            make_sample("absent", reference_image="images/absent.png"),
            make_sample("escape", reference_image="../outside.png"),
            make_sample("absolute", reference_image="/etc/passwd"),
        ]
        dataset = self._load(samples, images={})
        reasons = {r.sample_id: r.reason for r in dataset.rejections}
        self.assertEqual(reasons["absent"], "missing_image")
        self.assertEqual(reasons["escape"], "invalid_path")
        self.assertEqual(reasons["absolute"], "invalid_path")

    # {
    #   責務: [同じ入力で同じチェックサムになり、内容変更で変わることを検査する]
    #   処理: [
    #     1: テスト用の入力を作り、実行して期待する結果と照合する
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_checksum_is_reproducible_and_reflects_content(self) -> None:
        samples = [make_sample("a"), make_sample("b", split="test")]
        first = self._load(samples).checksum
        second = self._load(samples).checksum
        self.assertEqual(first, second)
        changed = [make_sample("a", caption="別の説明"), make_sample("b", split="test")]
        self.assertNotEqual(first, self._load(changed).checksum)

    # {
    #   責務: [同じ sample_id の項目は全件除外され、別の項目を巻き込まないことを検査する]
    #   処理: [
    #     1: 同じ識別子の2項目と、分割を跨いで作品を共有する別の項目を用意する
    #     2: 読み込み、重複の項目が全件 duplicate_sample_id で除外されることを確かめる
    #     3: 別の項目が除外されず採用されることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_duplicate_sample_id_rejects_all_duplicates_without_touching_others(self) -> None:
        samples = [
            make_sample(
                "dup",
                split="test",
                work_id="work-shared",
                author="author-1",
                reference_image="images/dup-1.png",
            ),
            make_sample(
                "dup",
                split="train",
                work_id="work-other",
                author="author-2",
                reference_image="images/dup-2.png",
            ),
            make_sample(
                "other",
                split="train",
                work_id="work-shared",
                author="author-3",
                reference_image="images/other.png",
            ),
        ]
        images = {
            "images/dup-1.png": rgba_to_png(64, 64, rgba_pattern(64, 64, seed=1)),
            "images/dup-2.png": rgba_to_png(64, 64, rgba_pattern(64, 64, seed=2)),
            "images/other.png": rgba_to_png(64, 64, rgba_pattern(64, 64, seed=3)),
        }
        dataset = self._load(samples, images=images)
        self.assertEqual([s.sample_id for s in dataset.samples], ["other"])
        duplicate_reasons = [r.reason for r in dataset.rejections if r.sample_id == "dup"]
        self.assertEqual(duplicate_reasons, ["duplicate_sample_id", "duplicate_sample_id"])
        self.assertEqual(
            [r for r in dataset.rejections if r.sample_id == "other"],
            [],
        )


if __name__ == "__main__":
    unittest.main()
