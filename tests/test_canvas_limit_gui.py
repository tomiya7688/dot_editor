"""Checks for the canvas-limit settings screen in the Tkinter editor (xvfb-run for headless runs)."""

import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import canvas_limits
import dot_editor
from canvas_limits import PIXELS_PER_MIB, PixelBudgetExceeded
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [CanvasLimitGuiTests: 作品の上限の設定画面が範囲を守り、確定で設定ファイルへ保存することを検証する]
#   フィールド: []
# }
class CanvasLimitGuiTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダの設定ファイルを使い、隠したTkルートを用意する]
    #   処理: [設定の場所を一時フォルダへ差し替え、Tkを開けなければテストを飛ばす]
    #   引数: [self: テストケース]
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "canvas_limits.json"
        patcher = patch.object(canvas_limits, "default_canvas_limits_path", return_value=self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.root.withdraw()

    # {
    #   責務: [tearDown: Tkルートと一時フォルダを片付ける]
    #   処理: [ルートを破棄し、一時フォルダを消す]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.root.destroy()
        self.temp.cleanup()

    # {
    #   責務: [test_default_limit_and_budget_on_start: 設定が無い起動では既定の8192 MiBが作品の上限になることを検証する]
    #   処理: [エディタを作り、上限のMiBと作品の上限の画素数を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_default_limit_and_budget_on_start(self):
        editor = dot_editor.PixelEditor(self.root)
        self.assertEqual(editor.max_memory_mib, 8192)
        self.assertEqual(editor.backend.max_pixels, 8192 * PIXELS_PER_MIB)
        self.assertEqual(editor.canvas_limit_error, "")

    # {
    #   責務: [test_out_of_range_is_refused_with_reason: 範囲外・数字以外は受け付けず、理由を返し、ファイルを作らないことを検証する]
    #   処理: [127・16385・abc・空を入れて、理由の文が返り、設定ファイルが作られないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_out_of_range_is_refused_with_reason(self):
        editor = dot_editor.PixelEditor(self.root)
        for text in ("127", "16385", "abc", ""):
            with self.subTest(text=text):
                reason = editor.apply_canvas_limit_text(text)
                self.assertIn("128", reason)
                self.assertEqual(editor.max_memory_mib, 8192)
        self.assertFalse(self.path.exists())

    # {
    #   責務: [test_confirm_saves_and_applies_to_the_work: 有効な値は設定ファイルへ保存され、開いている作品の上限にも反映されることを検証する]
    #   処理: [256を確定し、ファイルの値・画面の値・作品の上限の画素数が揃うことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_confirm_saves_and_applies_to_the_work(self):
        editor = dot_editor.PixelEditor(self.root)
        self.assertEqual(editor.apply_canvas_limit_text(" 256 "), "")
        self.assertEqual(canvas_limits.read_canvas_limits(self.path), 256)
        self.assertEqual(editor.max_memory_mib, 256)
        self.assertEqual(editor.backend.max_pixels, 256 * PIXELS_PER_MIB)

    # {
    #   責務: [test_broken_file_is_shown_and_not_overwritten: 壊れた設定ファイルは既定値で起動して理由を残し、確定でも上書きしないことを検証する]
    #   処理: [壊れた内容を置いて起動し、理由が残ること、確定が失敗してファイルが変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_broken_file_is_shown_and_not_overwritten(self):
        broken = '{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 64}'
        self.path.write_text(broken, encoding="utf-8")
        editor = dot_editor.PixelEditor(self.root)
        self.assertNotEqual(editor.canvas_limit_error, "")
        self.assertIn("128", editor.canvas_limit_error)
        self.assertNotEqual(editor.apply_canvas_limit_text("256"), "")
        self.assertEqual(self.path.read_text(encoding="utf-8"), broken)

    # {
    #   責務: [test_dialog_opens_and_closes: 設定画面が開けて閉じられることを検証する]
    #   処理: [設定画面を開き、子の窓が増えたことと、閉じたら元に戻ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_dialog_opens_and_closes(self):
        editor = dot_editor.PixelEditor(self.root)
        before = len(self.root.winfo_children())
        editor.open_canvas_limit_dialog()
        self.root.update_idletasks()
        windows = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(len(windows), 1)
        windows[0].destroy()
        self.assertEqual(len(self.root.winfo_children()), before)

    # {
    #   責務: [test_exceeded_budget_is_reported_through_the_error_route: 上限超えが既存のエラー表示へ渡ることを検証する]
    #   処理: [既定上限で作品を作り、作成後に上限を1画素へ下げてから追加を試し、報告の関数に上限超えの文が渡ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗する]
    # }
    def test_exceeded_budget_is_reported_through_the_error_route(self):
        editor = dot_editor.PixelEditor(self.root)
        editor.backend = LayeredPixelCanvas(16)
        editor.backend.max_pixels = 1
        reported = []
        with patch.object(editor, "report_error", side_effect=reported.append):
            changed = editor.perform_edit(editor.commands.add_layer, "上")
        self.assertFalse(changed)
        self.assertEqual(len(reported), 1)
        self.assertIsInstance(reported[0], PixelBudgetExceeded)
        self.assertIn("上限を超える", str(reported[0]))
        self.assertEqual(list(editor.backend.layers), ["背景"])


if __name__ == "__main__":
    unittest.main()
