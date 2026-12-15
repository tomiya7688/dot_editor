"""Checks the color math: RGB and HSV round trips, #RRGGBB and #RGB text, and the default palette values."""

import unittest

from color_model import ColorCodeError, RgbColor, format_hex, hsv_to_rgb, parse_hex, rgb_to_hsv
from default_palette import DEFAULT_PALETTE_COLORS

SAMPLE_COLORS = (
    (0, 0, 0),
    (255, 255, 255),
    (255, 0, 0),
    (0, 255, 0),
    (0, 0, 255),
    (255, 80, 80),
    (12, 200, 99),
    (128, 128, 128),
    (1, 2, 3),
)


# {
#   責務: [ColorModelTests: RGB・HSV・カラーコードの計算を、画面を使わずに検証する]
#   処理: [往復の一致、丸め、表示の形式、解析の成功と失敗、既定パレットとの一致を調べる]
#   フィールド: [なし]
#   副作用: [なし]
#   エラー: [なし]
# }
class ColorModelTests(unittest.TestCase):
    # {
    #   責務: [test_rgb_hsv_round_trip_is_exact: RGBからHSVへ変えて戻すと同じ色になる]
    #   処理: [サンプルの色それぞれを往復させて比べる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_rgb_hsv_round_trip_is_exact(self):
        for rgb in SAMPLE_COLORS:
            color = RgbColor(*rgb)
            h, s, v = rgb_to_hsv(color)
            self.assertEqual(hsv_to_rgb(h, s, v), color, rgb)

    # {
    #   責務: [test_hsv_rgb_round_trip_stays_close: HSVからRGBへ変えて戻しても大きくずれない]
    #   処理: [色相・彩度・明度の組を変えてHSVに戻し、色相は2度、彩度・明度は1以内で比べる（0〜255への丸めで、暗い色ほど彩度の誤差が大きくなるため）]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_hsv_rgb_round_trip_stays_close(self):
        for h in range(0, 360, 17):
            for s in (0, 25.5, 50, 99.5, 100):
                for v in (0, 40.2, 75, 100):
                    back = rgb_to_hsv(hsv_to_rgb(h, s, v))
                    if s == 0 or v == 0:
                        self.assertAlmostEqual(back[2], v, delta=1.0)
                        continue
                    diff_h = min(abs(back[0] - h), 360 - abs(back[0] - h))
                    self.assertLessEqual(diff_h, 2.0, (h, s, v))
                    self.assertAlmostEqual(back[1], s, delta=1.0, msg=(h, s, v))
                    self.assertAlmostEqual(back[2], v, delta=1.0, msg=(h, s, v))

    # {
    #   責務: [test_known_hsv_values: 代表的な色のHSVが既知の値と一致する]
    #   処理: [赤・黄・緑・白・黒の変換結果を調べる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_known_hsv_values(self):
        self.assertEqual(hsv_to_rgb(0, 100, 100), RgbColor(255, 0, 0))
        self.assertEqual(hsv_to_rgb(60, 100, 100), RgbColor(255, 255, 0))
        self.assertEqual(hsv_to_rgb(120, 100, 100), RgbColor(0, 255, 0))
        self.assertEqual(hsv_to_rgb(0, 0, 100), RgbColor(255, 255, 255))
        self.assertEqual(hsv_to_rgb(0, 0, 0), RgbColor(0, 0, 0))
        self.assertEqual(hsv_to_rgb(360, 100, 100), RgbColor(255, 0, 0))
        self.assertEqual(rgb_to_hsv(RgbColor(0, 0, 255)), (240.0, 100.0, 100.0))

    # {
    #   責務: [test_hsv_rounds_half_up: HSVからRGBへの丸めが四捨五入になる]
    #   処理: [明度50%の灰色の値（127.5相当）が128になることを調べる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_hsv_rounds_half_up(self):
        self.assertEqual(hsv_to_rgb(0, 0, 50), RgbColor(128, 128, 128))

    # {
    #   責務: [test_hsv_rejects_out_of_range: HSVの範囲外や数でない値を退ける]
    #   処理: [色相・彩度・明度の境界外、NaN、bool を入れてValueErrorを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_hsv_rejects_out_of_range(self):
        bad = (
            (-1, 0, 0),
            (361, 0, 0),
            (0, 101, 0),
            (0, -0.1, 0),
            (0, 0, 100.5),
            (float("nan"), 0, 0),
            (True, 0, 0),
            ("10", 0, 0),
        )
        for h, s, v in bad:
            with self.assertRaises(ValueError, msg=(h, s, v)):
                hsv_to_rgb(h, s, v)

    # {
    #   責務: [test_rgb_rejects_out_of_range: RgbColorが範囲外の成分を退ける]
    #   処理: [256、-1、小数、bool を入れてValueErrorを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_rgb_rejects_out_of_range(self):
        for rgb in ((256, 0, 0), (0, -1, 0), (0, 0, 1.5), (True, 0, 0)):
            with self.assertRaises(ValueError, msg=rgb):
                RgbColor(*rgb)

    # {
    #   責務: [test_format_hex_is_uppercase_six_digits: 表示は大文字の#RRGGBBになる]
    #   処理: [0・15・255などを含む色を表示し、文字列を比べる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_format_hex_is_uppercase_six_digits(self):
        self.assertEqual(format_hex(RgbColor(0, 0, 0)), "#000000")
        self.assertEqual(format_hex(RgbColor(1, 15, 255)), "#010FFF")
        self.assertEqual(format_hex(RgbColor(255, 128, 0)), "#FF8000")

    # {
    #   責務: [test_parse_accepts_six_and_three_digits: #RRGGBBと#RGBを、#の有無・大小文字・空白を問わず解析する]
    #   処理: [同じ色を複数の書き方で解析し、同じ結果になることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_parse_accepts_six_and_three_digits(self):
        expected = RgbColor(255, 136, 0)
        for text in ("#FF8800", "ff8800", "#ff8800", "  #Ff8800 \t", "\tFF8800\n"):
            self.assertEqual(parse_hex(text), expected, text)
        self.assertEqual(parse_hex("#F80"), expected)
        self.assertEqual(parse_hex("f80"), expected)
        self.assertEqual(parse_hex("  #f80 "), expected)

    # {
    #   責務: [test_parse_rejects_bad_input: 不正なカラーコードを値なしで退け、説明に正しい形式を出す]
    #   処理: [空・桁数違い・16進でない文字・#だけ・全角数字を入れ、ColorCodeErrorと説明の文言を確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_parse_rejects_bad_input(self):
        cases = {
            "": "empty",
            "   ": "empty",
            "#": "empty",
            "#FF": "length",
            "#FFFF": "length",
            "#FFFFFFF": "length",
            "#GG0000": "not_hex",
            "zzz": "not_hex",
            "#12345G": "not_hex",
            "#１２３": "not_hex",
            "##FF0000": "length",
        }
        for text, reason in cases.items():
            with self.assertRaises(ColorCodeError, msg=text) as ctx:
                parse_hex(text)
            self.assertEqual(ctx.exception.reason, reason, text)
            self.assertIn("正しい形式: #RRGGBB", str(ctx.exception))
            self.assertIsInstance(ctx.exception, ValueError)

    # {
    #   責務: [test_format_then_parse_round_trip: 表示した文字列を解析すると元の色に戻る]
    #   処理: [サンプル色を表示して解析し直し、一致を比べる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_format_then_parse_round_trip(self):
        for rgb in SAMPLE_COLORS:
            color = RgbColor(*rgb)
            self.assertEqual(parse_hex(format_hex(color)), color)

    # {
    #   責務: [test_default_palette_colors_parse: 既定パレットの各色が、解析と表示で同じ色に戻る]
    #   処理: [DEFAULT_PALETTE_COLORSの各色を表示して解析し、元の三つ組と一致させる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_default_palette_colors_parse(self):
        for rgb in DEFAULT_PALETTE_COLORS:
            text = format_hex(RgbColor(*rgb))
            self.assertEqual(parse_hex(text).as_tuple(), rgb, text)


if __name__ == "__main__":
    unittest.main()
