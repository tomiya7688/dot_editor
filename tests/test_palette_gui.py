"""Checks the palette save, load and delete actions of the Python editor with a real Tk window and a temp folder."""

import tempfile
import tkinter as tk
from pathlib import Path
import unittest
from unittest.mock import patch

import palette_store
from default_palette import DEFAULT_PALETTE_COLORS
from dot_editor import PixelEditor
from palette_store import PaletteStoreError


# {
#   責務: [PaletteGuiTests: 色欄の保存・読込・削除の配線を、一時フォルダのパレットファイルで検証する]
#   フィールド: [unittest.TestCaseの検証状態。Tkの窓は各テストで作って閉じる]
# }
class PaletteGuiTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダのパレットファイルを既定の場所として差し替え、Tkの窓を開く]
    #   処理: [
    #     1: 一時フォルダを作り、既定の保存先をその中のpalettes.jsonへ差し替える
    #     2: Tkの窓を開けなければテストを飛ばす。開けたら編集部を作る
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.path = Path(self._temporary.name) / "palettes.json"
        patcher = patch.object(palette_store, "default_palette_path", lambda: self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.addCleanup(self.root.destroy)
        self.editor = PixelEditor(self.root)
        self.root.update_idletasks()

    # {
    #   責務: [test_save_adds_current_color_and_switches: 保存で現在の色を足し、そのパレットへ切り替わることを検証する]
    #   処理: [
    #     1: 名前の入力を「赤」にして保存する
    #     2: 現在のパレットに描画色が入り、名前と見本ボタンの数が一致することを確かめる
    #     3: ファイルに同じ名前で保存されていることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_save_adds_current_color_and_switches(self):
        self.editor.current_color = (1, 2, 3)
        with patch("tkinter.simpledialog.askstring", return_value="  赤  "):
            self.editor.save_palette_action()
        self.assertEqual(self.editor.palette_name, "赤")
        self.assertEqual(self.editor.palette_colors[-1], (1, 2, 3))
        self.assertEqual(len(self.editor.palette_buttons), len(self.editor.palette_colors))
        saved = palette_store.load_palettes(self.path)
        self.assertEqual(saved[0].name, "赤")
        self.assertEqual(saved[0].colors[-1], (1, 2, 3))

    # {
    #   責務: [test_same_name_asks_before_overwrite: 同名の保存は確認で「いいえ」なら何も変えないことを検証する]
    #   処理: [同名で保存し、上書きを拒否したときファイルと現在のパレットが変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_same_name_asks_before_overwrite(self):
        palette_store.save_palette("a", [(9, 9, 9)], path=self.path)
        before = self.path.read_text(encoding="utf-8")
        with (
            patch("tkinter.simpledialog.askstring", return_value="a"),
            patch("tkinter.messagebox.askyesno", return_value=False) as ask,
        ):
            self.editor.save_palette_action()
        ask.assert_called_once()
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        self.assertIsNone(self.editor.palette_name)

    # {
    #   責務: [test_broken_file_is_not_overwritten: 壊れた保存済みファイルでは保存も削除も失敗し、ファイルを変えないことを検証する]
    #   処理: [
    #     1: 壊れたJSONを置き、保存を試みて失敗を表示させる
    #     2: 同じ状態で削除を試みても失敗し、ファイルが元のまま残ることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_broken_file_is_not_overwritten(self):
        self.path.write_text("{broken", encoding="utf-8")
        with (
            patch("tkinter.simpledialog.askstring", return_value="new"),
            patch("tkinter.messagebox.showerror") as shown,
        ):
            self.editor.save_palette_action()
        shown.assert_called_once()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{broken")
        with (
            patch("tkinter.messagebox.askyesno", return_value=True),
            patch("tkinter.messagebox.showerror") as shown,
        ):
            self.editor.delete_palette_action("new")
        shown.assert_called_once()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{broken")

    # {
    #   責務: [test_delete_current_returns_to_default: 使っているパレットを削除すると標準へ戻ることを検証する]
    #   処理: [保存して使い、確認で削除し、標準の色とファイルの空の一覧を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_delete_current_returns_to_default(self):
        palette_store.save_palette("a", [(9, 9, 9)], path=self.path)
        self.editor.apply_palette("a", [(9, 9, 9)])
        with patch("tkinter.messagebox.askyesno", return_value=True):
            self.editor.delete_palette_action("a")
        self.assertIsNone(self.editor.palette_name)
        self.assertEqual(tuple(self.editor.palette_colors), tuple(DEFAULT_PALETTE_COLORS))
        self.assertEqual(palette_store.load_palettes(self.path), [])

    # {
    #   責務: [test_load_menu_lists_saved_palettes: 読込のメニューに保存済みの名前が並ぶことを検証する]
    #   処理: [
    #     1: 保存済みを1件作り、読込メニューを作らせて、表示の代わりに受け取る
    #     2: メニューの項目名が「標準へ戻す」と保存済みの名前になっていることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_load_menu_lists_saved_palettes(self):
        palette_store.save_palette("a", [(9, 9, 9)], path=self.path)
        with patch.object(self.editor, "popup_under") as popup:
            self.editor.load_palette_menu()
        menu = popup.call_args.args[0]
        labels = [menu.entrycget(index, "label") for index in range(menu.index("end") + 1)]
        self.assertEqual(labels, ["標準パレットへ戻す", "a"])


if __name__ == "__main__":
    unittest.main()
