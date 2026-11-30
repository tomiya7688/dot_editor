"""Checks for the searchable command help (GUI-C, #117): pure search logic and a real Tk window."""

import tkinter as tk
import unittest

import command_catalog
import help_content
from dot_editor import PixelEditor


# {
#   責務: [HelpSearchLogicTests: カテゴリ・検索・詳細文がカタログどおりに働くことを検証する]
#   フィールド: [catalog: 検査に使うカタログ]
# }
class HelpSearchLogicTests(unittest.TestCase):
    # {
    #   責務: [setUp: 実際のカタログを読み込む]
    #   処理: [この版のPython CLIカタログを作って保持する]
    #   引数: []
    #   戻り値: [なし、catalogを設定する]
    # }
    def setUp(self):
        self.catalog = command_catalog.build_catalog()

    # {
    #   責務: [ids: コマンドのリストをid一覧にする]
    #   処理: [各コマンドのidを順に集める]
    #   引数: [commands: コマンドのリスト]
    #   戻り値: [idのリスト]
    # }
    def ids(self, commands):
        return [command["id"] for command in commands]

    # {
    #   責務: [test_categories_start_with_all_and_match_commands: カテゴリが実在するコマンドだけを含む]
    #   処理: [先頭が「すべて」で、各コマンドのカテゴリが一覧に含まれることを確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_categories_start_with_all_and_match_commands(self):
        categories = help_content.help_categories(self.catalog)
        self.assertEqual(categories[0], help_content.ALL_CATEGORY)
        for command in self.catalog["commands"]:
            self.assertIn(help_content.command_category(command), categories)
        self.assertEqual(len(categories), len(set(categories)))

    # {
    #   責務: [test_search_filters_by_keyword_and_category: キーワードとカテゴリで絞れる]
    #   処理: [空検索は全件、語の一致、大文字小文字無視、複数語のAND、カテゴリ絞り込み、該当なしを確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_search_filters_by_keyword_and_category(self):
        everything = help_content.search_commands(self.catalog)
        self.assertEqual(len(everything), len(self.catalog["commands"]))
        self.assertEqual(self.ids(help_content.search_commands(self.catalog, "png")), ["export"])
        self.assertEqual(self.ids(help_content.search_commands(self.catalog, "PNG")), ["export"])
        self.assertEqual(self.ids(help_content.search_commands(self.catalog, "細部")), ["edit"])
        self.assertEqual(help_content.search_commands(self.catalog, "png 細部"), [])
        self.assertEqual(help_content.search_commands(self.catalog, "存在しない語zzz"), [])
        reading = help_content.search_commands(self.catalog, "", "読む")
        self.assertEqual(self.ids(reading), ["inspect"])
        self.assertEqual(help_content.search_commands(self.catalog, "png", "読む"), [])

    # {
    #   責務: [test_detail_follows_catalog: 詳細文がカタログの書式・引数・副作用・使用例を含み、未知の副作用を作り替えない]
    #   処理: [全コマンドの詳細に書式と使用例が入ることと、未知の副作用IDがそのまま出ることを確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_detail_follows_catalog(self):
        for command in self.catalog["commands"]:
            text = help_content.command_detail_text(command)
            self.assertIn(command["usage"], text)
            for option in command["options"]:
                self.assertIn(option["name"], text)
            for example in command["examples"]:
                self.assertIn(" ".join(example["argv"]), text)
            for effect in command["side_effects"]:
                self.assertIn(help_content.SIDE_EFFECT_JA.get(effect, effect), text)
        read_only = next(c for c in self.catalog["commands"] if c["id"] == "inspect")
        self.assertIn("変更しません", help_content.command_detail_text(read_only))
        unknown = dict(read_only, side_effects=["something_new"])
        self.assertIn("something_new", help_content.command_detail_text(unknown))

    # {
    #   責務: [test_every_catalog_side_effect_is_explained: カタログの副作用IDがすべて日本語説明を持つ]
    #   処理: [全コマンドの副作用IDが対応表にあることを確認する]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる]
    # }
    def test_every_catalog_side_effect_is_explained(self):
        for command in self.catalog["commands"]:
            for effect in command["side_effects"]:
                self.assertIn(effect, help_content.SIDE_EFFECT_JA)


# {
#   責務: [HelpSearchWindowTests: 実Tkのヘルプ窓が検索でき、作品へ触れず、Escで閉じることを検証する]
#   フィールド: []
# }
class HelpSearchWindowTests(unittest.TestCase):
    # {
    #   責務: [test_search_select_empty_and_escape: 検索・カテゴリ・該当なし・詳細・Escを実窓で確認する]
    #   処理: [
    #     1: 非表示のTkでエディタを作り、作品の履歴と未保存状態を控える
    #     2: ヘルプを開き、検索・カテゴリ選択・該当なし・詳細表示を確認する
    #     3: ヘルプ内のCtrl+Z・Space・矢印が作品へ作用しないことを確認する
    #     4: Escで閉じ、作品が変わっていないことと元のフォーカスを確認する
    #   ]
    #   引数: []
    #   戻り値: [なし、不一致ならテストを失敗させる。表示できない環境ではスキップする]
    # }
    def test_search_select_empty_and_escape(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        root.withdraw()
        try:
            editor = PixelEditor(root)
            history_before = list(editor.history)
            dirty_before = editor.is_dirty()
            editor.help_commands()
            view = editor.help_view
            window = editor.help_window
            total = len(view["found"])
            self.assertGreater(total, 0)
            self.assertEqual(view["results"].size(), total)
            # 詳細は読み取り専用で、最初の結果の書式が出る。
            self.assertEqual(str(view["detail"].cget("state")), "disabled")
            self.assertIn("書式:", view["detail"].get("1.0", "end"))
            # キーワード検索で絞り込み、該当なしの案内が出る。
            view["query"].set("png")
            self.assertEqual([c["id"] for c in view["found"]], ["export"])
            view["query"].set("存在しない語zzz")
            self.assertEqual(view["results"].size(), 0)
            self.assertIn("該当するコマンドはありません", view["status"].cget("text"))
            view["query"].set("")
            # カテゴリ選択で絞り込む。
            view["category"].set("読む")
            self.assertEqual([c["id"] for c in view["found"]], ["inspect"])
            view["category"].set(help_content.ALL_CATEGORY)
            # ヘルプ内のキー操作は作品へ届かない。OSがフォーカスを渡せない環境では、
            # キーイベントが別の窓へ向かうため、この確認と実イベントでのEscは行わない。
            window.deiconify()
            window.update()
            window.focus_force()
            view["entry"].focus_force()
            window.update()
            focus = root.focus_get()
            has_focus = focus is not None and str(focus).startswith(str(window))
            self.assertTrue(window.bind("<Escape>"))
            if has_focus:
                for sequence in ("<Control-z>", "<Control-y>", "<space>", "<Left>", "<Right>"):
                    view["entry"].event_generate(sequence)
                window.update()
                self.assertEqual(editor.history, history_before)
                self.assertEqual(editor.is_dirty(), dirty_before)
                view["entry"].event_generate("<Escape>")
                window.update()
            else:
                editor.close_help(None)
            self.assertIsNone(editor.help_window)
            self.assertEqual(editor.history, history_before)
            self.assertEqual(editor.is_dirty(), dirty_before)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
