"""論理解像度の半分（切り捨て・最小1・上限は既存の規則）と画素数欄の配置を検証する。"""

import tkinter as tk
import unittest
from unittest.mock import Mock

from resolution_field import MAX_DIMENSION, MAX_PIXELS, halved_resolution, resolution
from dot_editor import PixelEditor


# {
#   責務: [HalvedResolutionTests: 半分の寸法の規則（切り捨て・最小1・上限・upscaleとの対応）を検証する]
#   フィールド: []
# }
class HalvedResolutionTests(unittest.TestCase):
    # {
    #   責務: [test_even_sides_are_halved: 偶数の辺は正確に半分になることを確認する]
    #   処理: [16×8と4×2を半分にし、期待値と比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_even_sides_are_halved(self):
        self.assertEqual(halved_resolution(16, 8), (8, 4))
        self.assertEqual(halved_resolution(4, 2), (2, 1))

    # {
    #   責務: [test_odd_sides_round_down: 奇数の辺が切り捨てられることを確認する]
    #   処理: [5×7を(2, 3)にし、片方だけ奇数の場合も切り捨てることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_odd_sides_round_down(self):
        self.assertEqual(halved_resolution(5, 7), (2, 3))
        self.assertEqual(halved_resolution(9, 4), (4, 2))
        self.assertEqual(halved_resolution(3, 10), (1, 5))

    # {
    #   責務: [test_minimum_is_one: 半分にしても辺が0にならないことを確認する]
    #   処理: [1×1、1×8、8×1を半分にして、0になる辺が1に保たれることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_minimum_is_one(self):
        self.assertEqual(halved_resolution(1, 1), (1, 1))
        self.assertEqual(halved_resolution(1, 8), (1, 4))
        self.assertEqual(halved_resolution(8, 1), (4, 1))

    # {
    #   責務: [test_square_form_uses_same_size_for_both_sides: 高さを省いた正方形指定が横幅と同じ扱いになることを確認する]
    #   処理: [高さなしで8を渡し、(4, 4)になることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_square_form_uses_same_size_for_both_sides(self):
        self.assertEqual(halved_resolution(8), (4, 4))

    # {
    #   責務: [test_upper_limits_follow_resolution_rule: 上限の判定が既存の寸法規則と同じであることを確認する]
    #   処理: [上限ちょうどの入力は半分にでき、上限を超える入力は既存の規則どおり拒否することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_upper_limits_follow_resolution_rule(self):
        self.assertEqual(halved_resolution(MAX_DIMENSION, 4000), (4096, 2000))
        self.assertEqual(halved_resolution(7680, 4320), (3840, 2160))
        with self.assertRaises(ValueError):
            halved_resolution(MAX_DIMENSION + 1, 1)
        with self.assertRaises(ValueError):
            halved_resolution(MAX_DIMENSION, MAX_DIMENSION)
        self.assertEqual(MAX_PIXELS, 7680 * 4320)

    # {
    #   責務: [test_invalid_input_is_rejected: 0・負数・整数以外を既存の規則どおり拒否することを確認する]
    #   処理: [不正な入力を渡してValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、拒否されなければテストを失敗させる]
    # }
    def test_invalid_input_is_rejected(self):
        for width, height in ((0, 4), (4, 0), (-2, 4), (4.0, 4), (4, "4")):
            with self.subTest(width=width, height=height):
                with self.assertRaises(ValueError):
                    halved_resolution(width, height)

    # {
    #   責務: [test_halving_inverts_upscale_on_even_sizes: 偶数の寸法で半分が縦横2倍の逆になることを確認する]
    #   処理: [いくつかの寸法について2倍してから半分にし、元の寸法へ戻ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_halving_inverts_upscale_on_even_sizes(self):
        for width, height in ((1, 1), (3, 5), (16, 8), (100, 37)):
            with self.subTest(width=width, height=height):
                doubled = resolution(width * 2, height * 2)
                self.assertEqual(halved_resolution(*doubled), (width, height))


# {
#   責務: [HalveButtonTests: 半分の操作が既存の解像度変更処理を使い、画素数の欄が細部欄の外にあることを検証する]
#   フィールド: []
# }
class HalveButtonTests(unittest.TestCase):
    # {
    #   責務: [make_editor: Tkなしで半分の操作に必要な部品だけを持つエディタを作る]
    #   処理: [__new__で生成し、解像度・方針・解像度変更の偽物を設定する]
    #   引数: [width: 現在の横幅, height: 現在の縦幅, policy: 細部方針]
    #   戻り値: [準備済みのPixelEditor]
    # }
    def make_editor(self, width, height, policy="preserve"):
        editor = PixelEditor.__new__(PixelEditor)
        editor.backend = Mock(width=width, height=height)
        editor.current_detail_policy = Mock(return_value=policy)
        editor.resize_logical_canvas = Mock(return_value=True)
        editor.report_error = Mock()
        return editor

    # {
    #   責務: [test_halve_calls_resize_with_halved_size: 半分の操作が既存の解像度変更へ半分の寸法と方針を渡すことを確認する]
    #   処理: [奇数の寸法と破棄方針で操作し、解像度変更の引数を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_halve_calls_resize_with_halved_size(self):
        editor = self.make_editor(5, 7, "discard")
        editor.halve_resolution()
        editor.resize_logical_canvas.assert_called_once_with(2, 3, "discard")
        editor.report_error.assert_not_called()

    # {
    #   責務: [test_halve_reports_value_error_without_resizing: 寸法が不正なときは通知だけで作品を変えないことを確認する]
    #   処理: [0の寸法で操作し、解像度変更が呼ばれず通知されることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_halve_reports_value_error_without_resizing(self):
        editor = self.make_editor(0, 4)
        editor.halve_resolution()
        editor.resize_logical_canvas.assert_not_called()
        editor.report_error.assert_called_once()

    # {
    #   責務: [test_panel_buttons_are_outside_folded_detail_panel: 画素数の操作が細部欄の外の常時表示欄にあることを実画面で確認する]
    #   処理: [
    #     1: 表示できる環境でだけ非表示のTkルートにエディタを作る
    #     2: 論理解像度・解像度アップ・半分の操作が細部欄の部品に含まれないことを確認する
    #     3: 細部欄を閉じた既定状態でも半分の操作が配置されていることを確認して後始末する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致ならテストを失敗させる。表示できない環境ではスキップする]
    # }
    def test_panel_buttons_are_outside_folded_detail_panel(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        try:
            editor = PixelEditor(root)
            for button in (editor.size_button, editor.upscale_button, editor.halve_button):
                self.assertNotIn(button, editor.detail_panel_widgets)
            self.assertIn(editor.canvas_size_button, editor.detail_panel_widgets)
            self.assertFalse(editor.detail_panel_open)
            self.assertEqual(editor.halve_button.winfo_manager(), "pack")
            self.assertEqual(editor.halve_note_label.winfo_manager(), "pack")
            self.assertIn("1画素ずれ", editor.halve_note_label.cget("text"))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
