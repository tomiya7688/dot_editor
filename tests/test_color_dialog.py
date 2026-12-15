"""Checks the any-color dialog: mode switching, shared color sync, color-code validation, and OK/cancel with a real Tk window."""

import tkinter as tk
import unittest

from color_dialog import ColorDialog
from color_model import RgbColor
from default_palette import DEFAULT_PALETTE_COLORS


# {
#   責務: [ColorDialogTests: 色選びの窓の方式切替・同期・カラーコードの検証・OK/キャンセルを確かめる]
#   フィールド: [unittest.TestCaseの検証状態。Tkの窓は各テストで作って閉じる]
#   補足: [窓は表示せず（withdraw）、内部の値と表示の値を直接確かめる]
# }
class ColorDialogTests(unittest.TestCase):
    # {
    #   責務: [setUp: 隠したTkの窓を作り、テスト後に破棄する]
    #   処理: [Tkの窓を開けなければテストを飛ばす。開けたら隠して後始末を登録する]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    # {
    #   責務: [open_dialog: 指定の初期色で色選びの窓を作る]
    #   処理: [ColorDialog を作り、後始末で窓を破棄するよう登録する]
    #   引数: [initial: 初期色のRgbColor]
    #   戻り値: [ColorDialog]
    # }
    def open_dialog(self, initial=RgbColor(255, 0, 0)):
        dialog = ColorDialog(self.root, initial)
        self.addCleanup(lambda: dialog.window.winfo_exists() and dialog.window.destroy())
        return dialog

    # {
    #   責務: [test_initial_color_is_shown_in_every_mode: 初期色が4方式すべてに表示されることを検証する]
    #   処理: [RGB・色相彩度明度・カラーコードの表示を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_initial_color_is_shown_in_every_mode(self):
        dialog = self.open_dialog(RgbColor(255, 0, 0))
        self.assertEqual([var.get() for var in dialog.rgb_vars], [255, 0, 0])
        self.assertEqual([text.get() for text in dialog.rgb_texts], ["255", "0", "0"])
        self.assertEqual([var.get() for var in dialog.hsv_vars], [0, 100, 100])
        self.assertEqual(dialog.code_var.get(), "#FF0000")

    # {
    #   責務: [test_rgb_change_updates_other_modes: RGBの変更が色相・カラーコードへ同時に反映されることを検証する]
    #   処理: [RGBを変えて、HSVとカラーコードの表示を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_rgb_change_updates_other_modes(self):
        dialog = self.open_dialog()
        dialog.set_rgb_channels(0, 128, 255)
        self.assertEqual(dialog.code_var.get(), "#0080FF")
        self.assertEqual([var.get() for var in dialog.hsv_vars], [210, 100, 100])

    # {
    #   責務: [test_hsv_change_updates_other_modes: 色相・彩度・明度の変更がRGBとカラーコードへ反映されることを検証する]
    #   処理: [HSVを変えて、RGBとカラーコードの表示を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_hsv_change_updates_other_modes(self):
        dialog = self.open_dialog()
        dialog.set_hsv_values(120, 100, 100)
        self.assertEqual([var.get() for var in dialog.rgb_vars], [0, 255, 0])
        self.assertEqual(dialog.code_var.get(), "#00FF00")

    # {
    #   責務: [test_gray_keeps_hue_of_hsv_slider: 彩度0の時も色相の値を保持することを検証する]
    #   処理: [彩度を0にして色相スライダーの値が残ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_gray_keeps_hue_of_hsv_slider(self):
        dialog = self.open_dialog()
        dialog.set_hsv_values(200, 0, 50)
        self.assertEqual(dialog.hsv_vars[0].get(), 200)
        self.assertEqual(dialog.code_var.get(), "#808080")

    # {
    #   責務: [test_palette_swatch_sets_gray: 代表的な色の見本を選ぶと、その色が全方式に反映されることを検証する]
    #   処理: [見本の8番目（灰色の先頭）を選び、RGBとカラーコードを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_palette_swatch_sets_gray(self):
        dialog = self.open_dialog()
        dialog.pick_palette(8)
        self.assertEqual(dialog.code_var.get(), "#404040")
        self.assertEqual([var.get() for var in dialog.rgb_vars], [64, 64, 64])
        self.assertEqual(len(DEFAULT_PALETTE_COLORS), 14)

    # {
    #   責務: [test_mode_switch_shows_only_selected_frame: 方式を切り替えると選んだ欄だけが表示されることを検証する]
    #   処理: [方式を順に選び、表示中の欄（grid登録あり）が1つだけであることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_mode_switch_shows_only_selected_frame(self):
        dialog = self.open_dialog()
        for name in ("hsv", "rgb", "code", "palette"):
            dialog.select_mode(name)
            self.assertEqual(dialog.mode.get(), name)
            shown = [key for key, frame in dialog.frames.items() if frame.grid_info()]
            self.assertEqual(shown, [name])

    # {
    #   責務: [test_unknown_mode_is_rejected: 未知の方式名を受け付けないことを検証する]
    #   処理: [存在しない方式名で select_mode を呼び、ValueErrorになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_unknown_mode_is_rejected(self):
        dialog = self.open_dialog()
        with self.assertRaises(ValueError):
            dialog.select_mode("nope")

    # {
    #   責務: [test_valid_code_is_applied_only_on_commit: 正しいカラーコードは入力中ではなく確定の時に色へ反映されることを検証する]
    #   処理: [入力欄に書いた時点では色が変わらず、commit_code_text の後に全方式が変わることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_valid_code_is_applied_only_on_commit(self):
        dialog = self.open_dialog()
        dialog.select_mode("code")
        dialog.code_var.set("00ff00")
        self.assertEqual(dialog._rgb, RgbColor(255, 0, 0))
        self.assertTrue(dialog.commit_code_text())
        self.assertEqual([var.get() for var in dialog.rgb_vars], [0, 255, 0])
        self.assertEqual([var.get() for var in dialog.hsv_vars], [120, 100, 100])

    # {
    #   責務: [test_short_code_and_empty_code: 3桁の略記は受け付け、空欄は元の色のまま扱うことを検証する]
    #   処理: [abc を確定して #AABBCC になること、空欄の確定で色が変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_short_code_and_empty_code(self):
        dialog = self.open_dialog()
        dialog.select_mode("code")
        dialog.code_var.set("abc")
        self.assertTrue(dialog.commit_code_text())
        self.assertEqual(dialog._rgb, RgbColor(0xAA, 0xBB, 0xCC))
        dialog.code_var.set("   ")
        self.assertTrue(dialog.commit_code_text())
        self.assertEqual(dialog._rgb, RgbColor(0xAA, 0xBB, 0xCC))

    # {
    #   責務: [test_invalid_code_shows_error_and_blocks_ok: 不正なカラーコードは枠を赤くし、OKを通さないことを検証する]
    #   処理: [透明度つき8桁を入れて、枠の色・説明・OKの拒否を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_invalid_code_shows_error_and_blocks_ok(self):
        dialog = self.open_dialog()
        dialog.select_mode("code")
        dialog.code_var.set("#FF000080")
        self.assertEqual(str(dialog.code_entry.cget("highlightbackground")), "red")
        self.assertIn("正しい形式: #RRGGBB", dialog.code_message.cget("text"))
        dialog.ok()
        self.assertIsNone(dialog.result)
        self.assertTrue(dialog.window.winfo_exists())
        dialog.cancel()

    # {
    #   責務: [test_invalid_code_cannot_leave_code_mode: 不正な入力のままでは方式を離れられないことを検証する]
    #   処理: [不正な入力のまま RGB を選び、方式がカラーコードのまま残ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_invalid_code_cannot_leave_code_mode(self):
        dialog = self.open_dialog()
        dialog.select_mode("code")
        dialog.code_var.set("#12")
        dialog.select_mode("rgb")
        self.assertEqual(dialog.mode.get(), "code")
        dialog.code_var.set("#123456")
        dialog.select_mode("rgb")
        self.assertEqual(dialog.mode.get(), "rgb")

    # {
    #   責務: [test_rgb_entry_out_of_range_reverts: RGBの数値入力が範囲外なら元の値へ戻すことを検証する]
    #   処理: [赤に300を入れて確定し、色と入力欄が元に戻ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_rgb_entry_out_of_range_reverts(self):
        dialog = self.open_dialog()
        dialog.rgb_texts[0].set("300")
        dialog.on_rgb_entry(0)
        self.assertEqual(dialog._rgb, RgbColor(255, 0, 0))
        self.assertEqual(dialog.rgb_texts[0].get(), "255")

    # {
    #   責務: [test_ok_returns_color: OKで選んだ色を結果にして窓を閉じることを検証する]
    #   処理: [色を変えてOKを押し、結果と窓の状態を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_ok_returns_color(self):
        dialog = self.open_dialog()
        dialog.set_rgb_channels(1, 2, 3)
        dialog.ok()
        self.assertEqual(dialog.result, RgbColor(1, 2, 3))
        self.assertFalse(dialog.window.winfo_exists())

    # {
    #   責務: [test_cancel_returns_none: キャンセルで結果を残さず窓を閉じることを検証する]
    #   処理: [色を変えてキャンセルし、結果がNoneで窓が閉じたことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def test_cancel_returns_none(self):
        dialog = self.open_dialog()
        dialog.set_rgb_channels(1, 2, 3)
        dialog.cancel()
        self.assertIsNone(dialog.result)
        self.assertFalse(dialog.window.winfo_exists())


if __name__ == "__main__":
    unittest.main()
