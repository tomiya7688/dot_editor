"""新規作品の大きさ検査（純粋関数）と比率プリセットの整合を確認する。"""

import unittest

from new_project_size import parse_new_size
from ratio_presets import RATIO_PRESETS


# {
#   責務: [ParseNewSizeTests: 新規作品の大きさ検査の回帰テストを保持する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class ParseNewSizeTests(unittest.TestCase):
    # {
    #   責務: [test_valid_and_limits: 正常値と境界値が通ることを検証する]
    #   処理: [1: 通常値と最小・最大の境界値を検査に通す]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_valid_and_limits(self):
        self.assertEqual(parse_new_size(" 16 ", "9"), (16, 9, ""))
        self.assertEqual(parse_new_size("1", "1"), (1, 1, ""))
        self.assertEqual(parse_new_size("8192", "4050")[2], "")
        self.assertEqual(parse_new_size("7680", "4320"), (7680, 4320, ""))

    # {
    #   責務: [test_invalid_rejected: 範囲外・上限超過・不正な文字が理由付きで拒否されることを検証する]
    #   処理: [1: 不正な組を順に検査し、結果が空で理由があることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_invalid_rejected(self):
        for width, height in [
            ("0", "5"),
            ("5", "8193"),
            ("8192", "8192"),
            ("", "5"),
            ("1.5", "5"),
            ("a", "b"),
            ("-3", "4"),
        ]:
            result = parse_new_size(width, height)
            self.assertEqual(result[:2], (None, None), (width, height))
            self.assertTrue(result[2], (width, height))

    # {
    #   責務: [test_non_ascii_digit_forms_rejected: 区切り記号・記号付き・全角数字の入力が不正入力として拒否されることを検証する]
    #   処理: [1: int()は受け入れるが半角数字ではない入力を順に検査し、理由付きで拒否されることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_non_ascii_digit_forms_rejected(self):
        for width, height in [
            ("1_6", "9"),
            ("16", "+9"),
            ("１６", "9"),
            ("16", "９"),
            ("1 6", "9"),
        ]:
            result = parse_new_size(width, height)
            self.assertEqual(result[:2], (None, None), (width, height))
            self.assertTrue(result[2], (width, height))

    # {
    #   責務: [test_all_presets_valid: 全ての比率プリセットが検査を通ることを検証する]
    #   処理: [1: 表の各行を検査に通し、同じ値が返ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_all_presets_valid(self):
        for preset in RATIO_PRESETS:
            self.assertEqual(
                parse_new_size(str(preset.width), str(preset.height)),
                (preset.width, preset.height, ""),
            )
