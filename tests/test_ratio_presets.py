"""新規作品の比率プリセット（ratio_presets）の表と計算を検証する回帰テスト。"""

from __future__ import annotations

from fractions import Fraction
import unittest

from ratio_presets import RATIO_PRESETS, preset_size
from resolution_field import MAX_DIMENSION, MAX_PIXELS

# docs/design/canvas-size-8k.md の3.8節と指示の表（比率, 幅, 高さ, 画素数）
EXPECTED_ROWS = (
    ("1:1", 5760, 5760, 33_177_600),
    ("16:9", 7680, 4320, 33_177_600),
    ("9:16", 4320, 7680, 33_177_600),
    ("3:2", 7053, 4702, 33_163_206),
    ("2:3", 4702, 7053, 33_163_206),
)


# {
#   責務: [RatioPresetTests: 比率プリセットの表と大きさの計算が仕様どおりかを検証する]
#   フィールド: [なし、各テストが定数と関数を直接確かめる]
# }
class RatioPresetTests(unittest.TestCase):
    # {
    #   責務: [test_table_matches_spec: 比率・幅・高さ・画素数の表が仕様の5行と一致することを検証する]
    #   処理: [RATIO_PRESETSを順に取り出し、期待値の行と比較する]
    #   引数: []
    #   戻り値: [なし。不一致なら失敗する]
    # }
    def test_table_matches_spec(self):
        rows = tuple((p.label, p.width, p.height, p.width * p.height) for p in RATIO_PRESETS)
        self.assertEqual(rows, EXPECTED_ROWS)

    # {
    #   責務: [test_preset_size_returns_table_values: preset_sizeが表と同じ幅と高さを返すことを検証する]
    #   処理: [5つの比率それぞれについて関数の戻り値を期待値と比較する]
    #   引数: []
    #   戻り値: [なし。不一致なら失敗する]
    # }
    def test_preset_size_returns_table_values(self):
        for label, width, height, _pixels in EXPECTED_ROWS:
            with self.subTest(label=label):
                self.assertEqual(preset_size(label), (width, height))

    # {
    #   責務: [test_presets_fit_canvas_limits: すべての大きさが1辺8192・総画素の上限内に収まることを検証する]
    #   処理: [各行の幅・高さと画素数を resolution_field の上限と比較する]
    #   引数: []
    #   戻り値: [なし。上限を超える行があれば失敗する]
    # }
    def test_presets_fit_canvas_limits(self):
        self.assertEqual(MAX_DIMENSION, 8192)
        self.assertEqual(MAX_PIXELS, 33_177_600)
        for p in RATIO_PRESETS:
            with self.subTest(label=p.label):
                self.assertLessEqual(max(p.width, p.height), MAX_DIMENSION)
                self.assertLessEqual(p.width * p.height, MAX_PIXELS)

    # {
    #   責務: [test_presets_keep_exact_ratio: 各大きさが表示の比率と厳密に一致することを検証する]
    #   処理: [幅と高さの比を分数で作り、ラベルの比（左:右）と比べる]
    #   引数: []
    #   戻り値: [なし。比率がずれていれば失敗する]
    # }
    def test_presets_keep_exact_ratio(self):
        for p in RATIO_PRESETS:
            left, right = (int(part) for part in p.label.split(":"))
            with self.subTest(label=p.label):
                self.assertEqual(Fraction(p.width, p.height), Fraction(left, right))

    # {
    #   責務: [test_unknown_label_is_rejected: 表にない比率では大きさを返さないことを検証する]
    #   処理: [存在しないラベルで preset_size を呼び、ValueError になることを確かめる]
    #   引数: []
    #   戻り値: [なし。例外が出なければ失敗する]
    # }
    def test_unknown_label_is_rejected(self):
        with self.assertRaises(ValueError):
            preset_size("4:3")


if __name__ == "__main__":
    unittest.main()
