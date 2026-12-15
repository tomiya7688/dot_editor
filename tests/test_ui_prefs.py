"""Checks for the sidebar group open/closed state and its user settings file (#162 G-7)."""

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import dot_editor
import ui_prefs
from ui_prefs import UiPrefsError


# {
#   責務: [UiPrefsFileTests: 画面設定ファイルの既定値・読込・保存・壊れた時の扱いを検証する]
#   フィールド: []
# }
class UiPrefsFileTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダに設定ファイルの場所を用意する]
    #   処理: [一時フォルダを作り、その中のui_prefs.jsonを対象にする]
    #   引数: []
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "ui_prefs.json"

    # {
    #   責務: [tearDown: 一時フォルダを消す]
    #   処理: [一時フォルダを片付ける]
    #   引数: []
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.temp.cleanup()

    # {
    #   責務: [test_defaults_open_the_agreed_groups: 既定の開閉が設計どおりであることを確認する]
    #   処理: [描画ツール・色・レイヤーが開き、細部・解像度と表示が閉じることを確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_defaults_open_the_agreed_groups(self):
        defaults = ui_prefs.DEFAULT_GROUPS_OPEN
        self.assertTrue(defaults["tools"])
        self.assertTrue(defaults["color"])
        self.assertTrue(defaults["layer"])
        self.assertFalse(defaults["detail"])
        self.assertFalse(defaults["view"])
        self.assertEqual(ui_prefs.load_ui_prefs(self.path), defaults)

    # {
    #   責務: [test_save_then_load_round_trips: 保存した開閉を読み直すと同じになる]
    #   処理: [一部を反転して保存し、読込の結果と保存されたJSONの形式を確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_save_then_load_round_trips(self):
        states = dict(ui_prefs.DEFAULT_GROUPS_OPEN, color=False, detail=True)
        ui_prefs.save_ui_prefs(states, path=self.path)
        self.assertEqual(ui_prefs.load_ui_prefs(self.path), states)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], "dot-editor-ui")
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["groups_open"]["color"], False)

    # {
    #   責務: [test_broken_file_is_not_overwritten: 壊れたファイルは既定に戻して読み、保存では上書きしない]
    #   処理: [
    #     1: 壊れたJSONを置いて読込が失敗することを確かめる
    #     2: 保存を試み、失敗して元の内容が残ることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_broken_file_is_not_overwritten(self):
        self.path.write_text("{壊れた", encoding="utf-8")
        with self.assertRaises(UiPrefsError) as caught:
            ui_prefs.load_ui_prefs(self.path)
        self.assertEqual(caught.exception.reason, "invalid_file")
        with self.assertRaises(UiPrefsError):
            ui_prefs.save_ui_prefs(ui_prefs.DEFAULT_GROUPS_OPEN, path=self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{壊れた")

    # {
    #   責務: [test_unknown_version_and_keys_are_rejected: 未知の版・未知のIDや値の型違いを拒否する]
    #   処理: [形式の違う3つの内容がそれぞれ失敗することを確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_unknown_version_and_keys_are_rejected(self):
        cases = {
            "unsupported_version": {"format": "dot-editor-ui", "version": 2, "groups_open": {}},
            "invalid_file": {
                "format": "dot-editor-ui",
                "version": 1,
                "groups_open": {"未知": True},
            },
            "invalid_value": {
                "format": "dot-editor-ui",
                "version": 1,
                "groups_open": {"color": "yes"},
            },
        }
        for reason, data in cases.items():
            self.path.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(reason=reason), self.assertRaises(UiPrefsError) as caught:
                ui_prefs.load_ui_prefs(self.path)
            self.assertEqual(caught.exception.reason, reason)

    # {
    #   責務: [test_missing_file_gives_defaults: 設定ファイルが無ければ既定の開閉を返す]
    #   処理: [存在しない場所を読み、既定と同じ内容になることを確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_missing_file_gives_defaults(self):
        self.assertFalse(self.path.exists())
        self.assertEqual(ui_prefs.load_ui_prefs(self.path), ui_prefs.DEFAULT_GROUPS_OPEN)


# {
#   責務: [SidebarGroupTests: 実画面で既定の開閉・切替・要約・設定の保存と読込を確認する]
#   フィールド: []
# }
class SidebarGroupTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダを設定ファイルの場所にし、表示できる環境ならTkルートを作る]
    #   処理: [一時フォルダを作り、Tkを開く。開けなければテストをスキップする]
    #   引数: []
    #   戻り値: [なし、後始末はtearDownで行う]
    # }
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "ui_prefs.json"
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.root.withdraw()

    # {
    #   責務: [tearDown: Tkルートと一時フォルダを片付ける]
    #   処理: [ルートを破棄し、一時フォルダを消す]
    #   引数: []
    #   戻り値: [なし]
    # }
    def tearDown(self):
        self.root.destroy()
        self.temp.cleanup()

    # {
    #   責務: [make_editor: 一時の設定ファイルを使うエディタを作る]
    #   処理: [既定の設定の場所を一時フォルダへ差し替えて、エディタを構築する]
    #   引数: []
    #   戻り値: [構築したPixelEditor]
    # }
    def make_editor(self):
        with patch.object(ui_prefs, "default_ui_prefs_path", return_value=self.path):
            return dot_editor.PixelEditor(self.root)

    # {
    #   責務: [test_default_open_state_matches_the_table: 起動直後の見た目の開閉が既定どおりか確認する]
    #   処理: [各グループの開閉と、中身の配置（pack/非表示）を確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_default_open_state_matches_the_table(self):
        editor = self.make_editor()
        groups = editor.sidebar_groups
        for group_id, opened in ui_prefs.DEFAULT_GROUPS_OPEN.items():
            with self.subTest(group=group_id):
                self.assertEqual(groups[group_id]["open"], opened)
                expected = "pack" if opened else ""
                self.assertEqual(groups[group_id]["body"].winfo_manager(), expected)
        self.assertTrue(groups["detail"]["header"].cget("text").startswith("▶"))
        self.assertTrue(groups["tools"]["header"].cget("text").startswith("▼"))

    # {
    #   責務: [test_toggle_switches_body_and_saves: 見出しの切替で中身が入れ替わり、設定ファイルへ保存される]
    #   処理: [表示を閉じて記号と保存内容を確かめ、再度開いて戻ることを確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_toggle_switches_body_and_saves(self):
        editor = self.make_editor()
        with patch.object(ui_prefs, "default_ui_prefs_path", return_value=self.path):
            editor.toggle_group("color")
            self.assertEqual(editor.sidebar_groups["color"]["body"].winfo_manager(), "")
            self.assertTrue(editor.sidebar_groups["color"]["header"].cget("text").startswith("▶"))
            self.assertFalse(ui_prefs.load_ui_prefs(self.path)["color"])
            editor.toggle_group("color")
            self.assertEqual(editor.sidebar_groups["color"]["body"].winfo_manager(), "pack")
            self.assertTrue(ui_prefs.load_ui_prefs(self.path)["color"])

    # {
    #   責務: [test_saved_state_is_used_on_next_start: 保存した開閉が次の起動で使われる]
    #   処理: [閉じた状態を保存してから作り直し、同じ開閉で構築されることを確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_saved_state_is_used_on_next_start(self):
        editor = self.make_editor()
        with patch.object(ui_prefs, "default_ui_prefs_path", return_value=self.path):
            editor.toggle_group("detail")
        restarted = self.make_editor()
        self.assertTrue(restarted.sidebar_groups["detail"]["open"])
        self.assertEqual(restarted.sidebar_groups["detail"]["body"].winfo_manager(), "pack")

    # {
    #   責務: [test_closed_group_keeps_summary_line: 閉じていても要約が見出しの下に出る]
    #   処理: [描画ツールを閉じて、要約欄の文言が既存の表示（現在のツール名）と同じか確かめる]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_closed_group_keeps_summary_line(self):
        editor = self.make_editor()
        with patch.object(ui_prefs, "default_ui_prefs_path", return_value=self.path):
            editor.toggle_group("tools")
        self.assertEqual(editor.sidebar_groups["tools"]["body"].winfo_manager(), "")
        self.assertEqual(
            editor.sidebar_groups["tools"]["summary"].cget("text"),
            editor.tool_status_label.cget("text"),
        )
        self.assertIn("ブラシ", editor.sidebar_groups["tools"]["summary"].cget("text"))

    # {
    #   責務: [test_broken_file_starts_with_defaults_and_is_kept: 壊れた設定で既定に戻り、切替の保存は失敗して元を残す]
    #   処理: [
    #     1: 壊れたファイルで起動し、既定の開閉になることを確かめる
    #     2: 切替で保存を試み、失敗の説明を出して元の内容が変わらないことを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_broken_file_starts_with_defaults_and_is_kept(self):
        self.path.write_text("壊れた", encoding="utf-8")
        editor = self.make_editor()
        self.assertTrue(editor.ui_prefs_error)
        self.assertEqual(editor.group_open_states, ui_prefs.DEFAULT_GROUPS_OPEN)
        with (
            patch.object(ui_prefs, "default_ui_prefs_path", return_value=self.path),
            patch.object(dot_editor.messagebox, "showerror") as showerror,
        ):
            editor.toggle_group("view")
        showerror.assert_called_once()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "壊れた")


if __name__ == "__main__":
    unittest.main()
