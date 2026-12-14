"""Checks that the Python default palette matches the shared table and keeps the old eight colors."""

import json
from pathlib import Path
import unittest

from default_palette import DEFAULT_PALETTE_COLORS

ROOT = Path(__file__).resolve().parents[1]
SHARED_PALETTE = ROOT / "shared" / "default_palette.json"
# 既存の8色（並びと値を変えないことの基準）
LEGACY_COLORS = (
    (255, 255, 255),
    (0, 0, 0),
    (255, 80, 80),
    (255, 190, 70),
    (255, 240, 100),
    (90, 210, 130),
    (80, 180, 255),
    (170, 110, 255),
)


# {
#   責務: [DefaultPaletteTests: 既定パレットが共通の表と既存の8色に一致することを検証する]
#   フィールド: [なし、各テスト内で値を読み込む]
# }
class DefaultPaletteTests(unittest.TestCase):
    # {
    #   責務: [shared_colors: 共通の表のJSONを色のタプル列へ変換する]
    #   処理: [
    #     1: shared/default_palette.json を読み込む
    #     2: 各16進色を (R, G, B) の整数の三つ組へ変換する
    #   ]
    #   引数: [self: テスト対象のDefaultPaletteTestsケース]
    #   戻り値: [共通の表の色を並び順のまま並べたタプル]
    # }
    def shared_colors(self):
        values = json.loads(SHARED_PALETTE.read_text(encoding="utf-8"))
        return tuple(
            (int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)) for value in values
        )

    # {
    #   責務: [test_default_palette_matches_shared_table: Python版の既定パレットが共通の表と同じ値・並びであることを検証する]
    #   処理: [
    #     1: 共通の表のJSONを読み込む
    #     2: Python版の既定パレットと要素数・順序・値を照合する
    #   ]
    #   引数: [self: テスト対象のDefaultPaletteTestsケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_default_palette_matches_shared_table(self):
        self.assertEqual(DEFAULT_PALETTE_COLORS, self.shared_colors())

    # {
    #   責務: [test_default_palette_keeps_legacy_colors_first: 既存の8色が同じ並びで先頭に残ることを検証する]
    #   処理: [
    #     1: 既定パレットの先頭8色を取り出す
    #     2: 既存の8色と値・並びが同じであることを照合する
    #   ]
    #   引数: [self: テスト対象のDefaultPaletteTestsケース]
    #   戻り値: [なし、既存色の変更があればassertionで失敗する]
    # }
    def test_default_palette_keeps_legacy_colors_first(self):
        self.assertEqual(DEFAULT_PALETTE_COLORS[:8], LEGACY_COLORS)

    # {
    #   責務: [test_default_palette_has_fourteen_colors: 既定パレットが既存の8色と灰色の6段の計14色であることを検証する]
    #   処理: [
    #     1: 既定パレットの要素数を数える
    #     2: 後ろ6色がRGBの三つ組の灰色（R=G=B）であることを照合する
    #   ]
    #   引数: [self: テスト対象のDefaultPaletteTestsケース]
    #   戻り値: [なし、数や灰色の段が期待と異なればassertionで失敗する]
    # }
    def test_default_palette_has_fourteen_colors(self):
        self.assertEqual(len(DEFAULT_PALETTE_COLORS), 14)
        for red, green, blue in DEFAULT_PALETTE_COLORS[8:]:
            self.assertEqual(red, green)
            self.assertEqual(green, blue)


if __name__ == "__main__":
    unittest.main()
