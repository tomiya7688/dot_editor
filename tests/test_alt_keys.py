"""Altキーのアクセスキー規則（表の検査・予約・印の表示と解放・Alt＋文字）を確かめる。"""

import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from alt_keys import (
    ALT_KEY_TABLE,
    alt_key_for,
    find_duplicate_keys,
    normalize_access_key,
    validate_alt_key_table,
)
from dot_editor import PixelEditor, menu_spec


# {
#   責務: [MenuKeysTest: 表の検査とアクセスキーの正規化を単体で確かめる]
#   処理: [重複・予約・メニュー衝突・不正な文字の拒否を、Tkを使わずに確かめる]
#   フィールド: [なし。各テストは表と編集画面の状態を直接確かめる]
#   補足: [検査の入力は実際のメニュー定義を使い、表と画面の定義がずれたら失敗する]
# }
class AltKeyTableTest(unittest.TestCase):
    # {
    #   責務: [menu_keys: 実際のメニューバーのアクセスキーを返す]
    #   処理: [menu_specの各メニューの表示キーを並べる]
    #   引数: []
    #   戻り値: [メニューバーのアクセスキーのリスト]
    # }
    @staticmethod
    def menu_keys():
        return [access for _label, access, _entries in menu_spec()]

    # {
    #   責務: [test_real_table_is_valid: 実際の表がすべての規則を満たすことを確かめる]
    #   処理: [ALT_KEY_TABLEをメニューのキーと合わせて検査し、例外が出ないことを確かめる]
    #   引数: []
    #   戻り値: [なし。失敗時はテストが失敗する]
    # }
    def test_real_table_is_valid(self):
        validate_alt_key_table(ALT_KEY_TABLE, self.menu_keys())
        self.assertEqual(find_duplicate_keys(ALT_KEY_TABLE), [])

    # {
    #   責務: [test_duplicate_key_is_rejected: 同じキーの重複が拒否されることを確かめる]
    #   処理: [大文字小文字だけが違うキーを含む表を検査し、ValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_duplicate_key_is_rejected(self):
        entries = (("a_button", "B"), ("b_button", "b"))
        self.assertEqual(find_duplicate_keys(entries), ["b"])
        with self.assertRaises(ValueError):
            validate_alt_key_table(entries, [])

    # {
    #   責務: [test_reserved_keys_are_rejected: 予約キーへの割当が拒否されることを確かめる]
    #   処理: [F10・F4・Tab・Spaceを割り当てた表をそれぞれ検査し、ValueErrorを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_reserved_keys_are_rejected(self):
        for key in ("F10", "F4", "Tab", "Space"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    validate_alt_key_table((("a_button", key),), [])

    # {
    #   責務: [test_menu_bar_keys_are_rejected: メニューバーのキーとの衝突が拒否されることを確かめる]
    #   処理: [メニューのキーと同じ文字を部品に割り当てた表を検査し、ValueErrorを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_menu_bar_keys_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_alt_key_table((("a_button", "f"),), ["F", "E"])

    # {
    #   責務: [test_invalid_key_is_rejected: 英数字1文字以外のキーが拒否されることを確かめる]
    #   処理: [空・2文字・記号・非ASCII文字を正規化して、ValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_invalid_key_is_rejected(self):
        for key in ("", "ab", "!", "あ"):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    normalize_access_key(key)

    # {
    #   責務: [test_alt_key_for_returns_normalized_key: 属性名からキーを引けることを確かめる]
    #   処理: [表の既知の属性名は小文字のキーを返し、未知の属性名はNoneを返すことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_alt_key_for_returns_normalized_key(self):
        self.assertEqual(alt_key_for("brush_button", ALT_KEY_TABLE), "b")
        self.assertIsNone(alt_key_for("no_such_button", ALT_KEY_TABLE))


# {
#   責務: [AltHintTest: 印の表示・解放・Alt＋文字の実行をTkの窓で確かめる]
#   処理: [窓を表示して部品を配置し、Altの押下と解放の処理を直接呼んで結果を見る]
#   フィールド: [root: テスト用の窓, editor: 編集画面]
#   補足: [Tkが開けない環境では該当テストを飛ばす]
# }
class AltHintTest(unittest.TestCase):
    # {
    #   責務: [setUp: テスト用の窓と編集画面を用意する]
    #   処理: [窓を表示し、印の配置を反映させてから編集画面を作る]
    #   引数: []
    #   戻り値: [なし。self.root と self.editor を設定する]
    # }
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.root.deiconify()
        self.editor = PixelEditor(self.root)
        self.root.update()

    # {
    #   責務: [tearDown: テスト用の窓を破棄する]
    #   処理: [窓を破棄し、次のテストへ状態を残さない]
    #   引数: []
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.root.destroy()

    # {
    #   責務: [test_hint_labels_match_table: 印が表の全部品に1つずつ作られることを確かめる]
    #   処理: [登録された印の数と表の数を比べ、各印の文字が表のキーと一致するか確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_hint_labels_match_table(self):
        self.assertEqual(len(self.editor.alt_hint_targets), len(ALT_KEY_TABLE))
        for (name, key), (target_name, target_key, _widget, label) in zip(
            ALT_KEY_TABLE, self.editor.alt_hint_targets
        ):
            self.assertEqual(name, target_name)
            self.assertEqual(target_key, key.casefold())
            self.assertEqual(label.cget("text"), key.upper())

    # {
    #   責務: [test_hints_show_and_hide_with_alt: Altの押下で印を出し、解放で消すことを確かめる]
    #   処理: [押下で操作できる部品に印が配置され、解放後は配置が外れることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_hints_show_and_hide_with_alt(self):
        self.assertFalse(self.editor.alt_held)
        self.editor.on_alt_press()
        self.assertTrue(self.editor.alt_held)
        self.root.update()
        _name, _key, widget, label = self.editor.alt_hint_targets[0]
        self.assertEqual(label.winfo_manager(), "place")
        self.editor.on_alt_release()
        self.assertFalse(self.editor.alt_held)
        self.assertEqual(label.winfo_manager(), "")

    # {
    #   責務: [test_key_repeat_is_ignored: 押したままの繰り返しを無視することを確かめる]
    #   処理: [押下を2回続けて呼び、2回目は何もしないことを、印を出す処理の回数で確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_key_repeat_is_ignored(self):
        self.editor.on_alt_press()
        with patch.object(self.editor, "show_alt_hints") as show:
            self.editor.on_alt_press()
            show.assert_not_called()
        self.editor.on_alt_release()

    # {
    #   責務: [test_focus_loss_cancels_hints: フォーカス喪失で押下状態と印が取り消されることを確かめる]
    #   処理: [押下中にcancel_alt_hintsを呼び、押下状態が解除され印が消えることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_focus_loss_cancels_hints(self):
        self.editor.on_alt_press()
        self.root.update()
        self.editor.cancel_alt_hints()
        self.assertFalse(self.editor.alt_held)
        _name, _key, _widget, label = self.editor.alt_hint_targets[0]
        self.assertEqual(label.winfo_manager(), "")

    # {
    #   責務: [test_alt_letter_invokes_target: Alt＋文字で対応する部品が実行されることを確かめる]
    #   処理: [描画ツールを既定以外にしてからAlt＋Bを送り、ブラシに戻り処理済みを返すことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_alt_letter_invokes_target(self):
        self.editor.set_tool("fill")
        self.editor.on_alt_press()
        event = Mock(keysym="b")
        self.assertEqual(self.editor.on_alt_letter(event), "break")
        self.assertEqual(self.editor.tool, "brush")
        self.editor.on_alt_release()

    # {
    #   責務: [test_alt_letter_needs_alt_held: Altを押していない時は文字を処理しないことを確かめる]
    #   処理: [Altを押さずにAlt＋Bの処理を呼び、Noneが返り、ツールが変わらないことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_alt_letter_needs_alt_held(self):
        self.editor.set_tool("fill")
        self.assertIsNone(self.editor.on_alt_letter(Mock(keysym="b")))
        self.assertEqual(self.editor.tool, "fill")

    # {
    #   責務: [test_disabled_target_gets_no_hint: 使用不可の部品に印とキー操作を出さないことを確かめる]
    #   処理: [ブラシ部品を無効にし、Alt押下で印が出ず、Alt＋文字でも実行されないことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_disabled_target_gets_no_hint(self):
        self.editor.brush_button.configure(state="disabled")
        self.editor.on_alt_press()
        self.root.update()
        label = next(
            label
            for name, _key, _widget, label in self.editor.alt_hint_targets
            if name == "brush_button"
        )
        self.assertEqual(label.winfo_manager(), "")
        self.assertIsNone(self.editor.on_alt_letter(Mock(keysym="b")))
        self.editor.on_alt_release()

    # {
    #   責務: [test_alt_keys_are_bound_on_root: Altの押下と解放がルートに登録されていることを確かめる]
    #   処理: [左右のAltの押下と解放の登録内容が空でないことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_alt_keys_are_bound_on_root(self):
        for sequence in (
            "<KeyPress-Alt_L>",
            "<KeyPress-Alt_R>",
            "<KeyRelease-Alt_L>",
            "<KeyRelease-Alt_R>",
        ):
            with self.subTest(sequence=sequence):
                self.assertTrue(self.root.bind_all(sequence))


if __name__ == "__main__":
    unittest.main()
