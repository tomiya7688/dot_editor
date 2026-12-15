"""Headless checks for the collapsible detail/resolution panel (GUI-B, #116)."""

import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from dot_editor import PixelEditor


# {
#   責務: [FakeVar: 細部方針のtk変数の代わりに現在値だけを返す]
#   フィールド: [value: 現在の方針文字列]
# }
class FakeVar:
    # {
    #   責務: [__init__: 方針の初期値を保持する]
    #   処理: [受け取った値を保存する]
    #   引数: [value: preserveまたはdiscard]
    #   戻り値: [なし、値をインスタンスに設定する]
    # }
    def __init__(self, value):
        self.value = value

    # {
    #   責務: [get: 現在の方針を返す]
    #   処理: [保存済みの値を返す]
    #   引数: []
    #   戻り値: [現在の方針文字列]
    # }
    def get(self):
        return self.value


# {
#   責務: [FakeWidget: フォーカス対象の代わりに存在・状態・フォーカス記録だけを持つ]
#   フィールド: [focused: focus_setが呼ばれたか]
# }
class FakeWidget:
    # {
    #   責務: [__init__: フォーカス未設定で初期化する]
    #   処理: [focusedをFalseにする]
    #   引数: []
    #   戻り値: [なし、状態をインスタンスに設定する]
    # }
    def __init__(self):
        self.focused = False

    # {
    #   責務: [winfo_exists: 部品が存在することを返す]
    #   処理: [常にTrueを返す]
    #   引数: []
    #   戻り値: [True]
    # }
    def winfo_exists(self):
        return True

    # {
    #   責務: [cget: 無効でない状態を返す]
    #   処理: [optionに関係なく通常状態を返す]
    #   引数: [option: 取得する設定名]
    #   戻り値: [normal]
    # }
    def cget(self, option):
        return "normal"

    # {
    #   責務: [focus_set: フォーカスされたことを記録する]
    #   処理: [focusedをTrueにする]
    #   引数: []
    #   戻り値: [なし、記録だけ行う]
    # }
    def focus_set(self):
        self.focused = True


# {
#   責務: [DetailPanelTests: 細部・解像度欄の開閉・要約・キーボード移動を検証する]
#   フィールド: []
# }
class DetailPanelTests(unittest.TestCase):
    # {
    #   責務: [make_editor: Tkなしで細部欄に必要な部品だけを持つエディタを作る]
    #   処理: [__new__で生成し、偽の部品と方針・解像度を設定する]
    #   引数: [policy: 細部方針の初期値]
    #   戻り値: [準備済みのPixelEditor]
    # }
    def make_editor(self, policy="preserve"):
        editor = PixelEditor.__new__(PixelEditor)
        editor.detail_body = Mock()
        editor.detail_toggle_button = Mock()
        editor.detail_summary_label = Mock()
        # 共通のグループ登録簿も既存の部品と同じMockを指す（開閉の経路を通すため）。
        editor.sidebar_groups = {
            "detail": {
                "title": "細部・解像度",
                "header": editor.detail_toggle_button,
                "summary": editor.detail_summary_label,
                "body": editor.detail_body,
                "open": False,
            }
        }
        editor.detail_policy = FakeVar(policy)
        editor.num_pixels_x = 16
        editor.num_pixels_y = 8
        editor.detail_panel_open = False
        return editor

    # {
    #   責務: [test_toggle_opens_and_closes_without_touching_work: 開閉で表示だけが変わる]
    #   処理: [開閉して本体欄の配置・ボタン文言・状態を確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_toggle_opens_and_closes_without_touching_work(self):
        editor = self.make_editor()
        editor.history = ["履歴"]
        editor.toggle_detail_panel()
        editor.detail_body.pack.assert_called_once_with(fill="x", padx=4, pady=(0, 2))
        editor.detail_toggle_button.configure.assert_called_with(text="▼ 細部・解像度")
        self.assertTrue(editor.detail_panel_open)
        editor.toggle_detail_panel()
        editor.detail_body.pack_forget.assert_called_once()
        editor.detail_toggle_button.configure.assert_called_with(text="▶ 細部・解像度")
        self.assertFalse(editor.detail_panel_open)
        self.assertEqual(editor.history, ["履歴"])

    # {
    #   責務: [test_summary_shows_policy_when_closed: 閉じていても方針と解像度が分かる]
    #   処理: [保持と破棄の要約文と、破棄時の警告色を確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_summary_shows_policy_when_closed(self):
        editor = self.make_editor("preserve")
        editor.refresh_detail_summary()
        editor.detail_summary_label.configure.assert_called_with(
            text="細部を保持 / 16×8", fg="#a9c7df"
        )
        editor.detail_policy.value = "discard"
        editor.refresh_detail_summary()
        editor.detail_summary_label.configure.assert_called_with(
            text="細部を破棄（注意） / 16×8", fg="#ffb86b"
        )

    # {
    #   責務: [test_closed_panel_widgets_are_skipped_by_keyboard: 閉じた欄の部品へフォーカスしない]
    #   処理: [閉じた間は外の部品へ、開いた後は先頭の欄内部品へ移ることを確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_closed_panel_widgets_are_skipped_by_keyboard(self):
        editor = self.make_editor()
        hidden, visible = FakeWidget(), FakeWidget()
        editor.sidebar_focus_targets = [hidden, visible]
        editor.detail_panel_widgets = [hidden]
        self.assertTrue(editor.focus_sidebar())
        self.assertFalse(hidden.focused)
        self.assertTrue(visible.focused)
        editor.detail_panel_open = True
        visible.focused = False
        self.assertTrue(editor.focus_sidebar())
        self.assertTrue(hidden.focused)

    # {
    #   責務: [test_missing_summary_label_is_ignored: 部品未構築でも要約更新が落ちない]
    #   処理: [要約ラベルのないエディタで更新を呼ぶ]
    #   引数: []
    #   戻り値: [なし、例外が出なければ成功]
    # }
    def test_missing_summary_label_is_ignored(self):
        editor = PixelEditor.__new__(PixelEditor)
        editor.refresh_detail_summary()


# {
#   責務: [RealTkSmokeTests: 実Tkで編集画面を組み立て、メニューと細部欄が起動時に失敗しないことを検証する]
#   フィールド: []
# }
class RealTkSmokeTests(unittest.TestCase):
    # {
    #   責務: [test_editor_builds_and_detail_panel_toggles: 実画面の部品で開閉と移動先除外を確認する]
    #   処理: [
    #     1: 表示できる環境でだけ非表示のTkルートにエディタを作る
    #     2: 既定の閉じた状態、開いた状態、破棄方針の要約を確認する
    #     3: 閉じた欄の部品へキーボード移動しないことを確認して後始末する
    #   ]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる。表示できない環境ではスキップする]
    # }
    def test_editor_builds_and_detail_panel_toggles(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        try:
            editor = PixelEditor(root)
            self.assertFalse(editor.detail_panel_open)
            self.assertEqual(editor.detail_body.winfo_manager(), "")
            self.assertIn("細部を保持", editor.detail_summary_label.cget("text"))
            editor.toggle_detail_panel()
            self.assertEqual(editor.detail_body.winfo_manager(), "pack")
            editor.detail_policy.set("discard")
            self.assertIn("破棄", editor.detail_summary_label.cget("text"))
            editor.toggle_detail_panel()
            self.assertEqual(editor.detail_body.winfo_manager(), "")
            self.assertTrue(editor.focus_sidebar())
            self.assertNotIn(root.focus_get(), editor.detail_panel_widgets)
        finally:
            root.destroy()

    # {
    #   責務: [test_each_submenu_postcommand_targets_its_own_menu: サブメニューごとの更新が自分自身を対象にする]
    #   処理: [
    #     1: レイヤー・パレット・最近のメニュー更新を記録用に差し替えてエディタを作る
    #     2: 各メニューのpostcommandを実行し、呼ばれた対象が自分のメニューか確認する
    #   ]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる。表示できない環境ではスキップする]
    # }
    def test_each_submenu_postcommand_targets_its_own_menu(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        layer_calls, palette_calls = [], []
        try:
            with (
                patch.object(
                    PixelEditor,
                    "populate_layer_menu",
                    lambda _self, target: layer_calls.append(target),
                ),
                patch.object(
                    PixelEditor,
                    "populate_palette_menu",
                    lambda _self, target: palette_calls.append(target),
                ),
            ):
                editor = PixelEditor(root)
                root.tk.call(editor.layer_select_menu.cget("postcommand"))
                root.tk.call(editor.palette_menu.cget("postcommand"))
            self.assertEqual(layer_calls, [editor.layer_select_menu])
            self.assertEqual(palette_calls, [editor.palette_menu])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
