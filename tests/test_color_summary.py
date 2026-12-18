"""Checks that the color group summary shows the current color as #rrggbb with a real Tk window."""

import tkinter as tk
import unittest
from unittest.mock import patch

from color_model import RgbColor
from dot_editor import PixelEditor


# {
#   責務: [ColorSummaryTests: 色を変えたあとに色グループの要約が「現在: #rrggbb」になることを検証する]
#   フィールド: [unittest.TestCaseの検証状態。Tkの窓は各テストで作って閉じる]
# }
class ColorSummaryTests(unittest.TestCase):
    # {
    #   責務: [setUp: Tkの窓を開き、編集部を作る]
    #   処理: [
    #     1: Tkの窓を開けなければテストを飛ばす
    #     2: 開けたら編集部を作り、窓を閉じる登録をする
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.addCleanup(self.root.destroy)
        self.editor = PixelEditor(self.root)
        self.root.update_idletasks()

    # {
    #   責務: [color_summary_text: 色グループの見出しの要約の文字を読む]
    #   処理: [グループ登録から色グループの要約欄を取り、その文字を返す]
    #   引数: [self: テストケース]
    #   戻り値: [要約欄の文字列]
    # }
    def color_summary_text(self):
        group = self.editor.sidebar_group_registry()["color"]
        return str(group["summary"].cget("text"))

    # {
    #   責務: [test_palette_color_updates_summary: パレット色を選ぶと要約が現在の色の16進表記になることを検証する]
    #   処理: [
    #     1: パレット色の(255, 0, 0)を選ぶ
    #     2: 要約が「現在: #ff0000」になることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_palette_color_updates_summary(self):
        self.editor.set_palette_color((255, 0, 0))
        self.root.update_idletasks()
        self.assertEqual(self.color_summary_text(), "現在: #ff0000")

    # {
    #   責務: [test_choose_color_updates_summary: 任意の色のダイアログで選んだ色が要約に出ることを検証する]
    #   処理: [
    #     1: ダイアログの戻り値を(1, 2, 3)にして色を選ぶ
    #     2: 要約が「現在: #010203」になることを確かめる
    #     3: キャンセル時（None）は要約が変わらないことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_choose_color_updates_summary(self):
        with patch.object(self.editor, "run_dialog", return_value=RgbColor(1, 2, 3)):
            self.editor.choose_color()
        self.root.update_idletasks()
        self.assertEqual(self.color_summary_text(), "現在: #010203")
        with patch.object(self.editor, "run_dialog", return_value=None):
            self.editor.choose_color()
        self.root.update_idletasks()
        self.assertEqual(self.color_summary_text(), "現在: #010203")


if __name__ == "__main__":
    unittest.main()
