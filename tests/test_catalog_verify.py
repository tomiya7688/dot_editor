"""Check that the GUI help refuses catalogs that do not match the running CLI (#129)."""

import copy
import json
import unittest
from unittest import mock

import command_catalog
import help_content


# {
#   責務: [CatalogVerifyTests: 同梱コマンド表の厳格検証の回帰テストを保持する]
#   フィールド: [live: このCLI自身の定義から作ったカタログ]
# }
class CatalogVerifyTests(unittest.TestCase):
    # {
    #   責務: [setUp: 照合の基準になる実カタログを用意する]
    #   処理: [build_catalogでカタログを作る]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        self.live = command_catalog.build_catalog()

    # {
    #   責務: [load_with: 同梱ファイルの中身を差し替えてload_catalogを呼ぶ]
    #   処理: [read_textを偽物にし、installed_packageを指定どおりにする]
    #   引数: [self: テストケース, text: 同梱ファイルの中身または例外, installed: インストール済みか]
    #   戻り値: [load_catalogの結果]
    # }
    def load_with(self, text, installed=True):
        with (
            (
                mock.patch("hyper_dot_editor_help.read_text", side_effect=text)
                if isinstance(text, BaseException)
                else mock.patch("hyper_dot_editor_help.read_text", return_value=text)
            ),
            mock.patch.object(help_content, "installed_package", return_value=installed),
        ):
            return help_content.load_catalog()

    # {
    #   責務: [test_matching_bundle_is_accepted: 正規の同梱表が受け入れられることを検証する]
    #   処理: [実カタログをそのままJSONにして読ませる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_matching_bundle_is_accepted(self):
        catalog, error = self.load_with(json.dumps(self.live))
        self.assertEqual((catalog, error), (self.live, ""))

    # {
    #   責務: [test_mismatches_are_refused_in_japanese: 食い違う表を日本語の理由で拒否することを検証する]
    #   処理: [実装種別・版・形式の版・コマンド・オプションを1つずつ変えて拒否を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_mismatches_are_refused_in_japanese(self):
        # {
        #   責務: [change: 実カタログの複製に変更を加えてJSON文字列にする]
        #   処理: [複製してeditを適用しJSON化する]
        #   引数: [edit: 複製を書き換える関数]
        #   戻り値: [JSON文字列]
        # }
        def change(edit):
            data = copy.deepcopy(self.live)
            edit(data)
            return json.dumps(data)

        cases = {
            "別の実装": change(lambda d: d.update(cli_implementation="rust")),
            "版が一致": change(lambda d: d.update(cli_version="0.0.0-other")),
            "形式の版": change(lambda d: d.update(schema_version=2)),
            "コマンドの一覧": change(lambda d: d["commands"].append({"id": "future"})),
            "オプション": change(lambda d: d["commands"][0]["options"].pop()),
            "項目が壊れて": change(lambda d: d["commands"][0].pop("options")),
            "項目が壊れて2": change(lambda d: d["commands"].append({"id": []})),
            "項目が壊れて3": change(lambda d: d.update(commands=[1, "x"])),
            "形式が正しく": json.dumps([1, 2]),
            "JSONとして": "{broken",
        }
        for expected, text in cases.items():
            with self.subTest(expected):
                catalog, error = self.load_with(text)
                self.assertIsNone(catalog)
                self.assertIn("この版のヘルプを表示できません", error)
                self.assertIn(expected.rstrip("23"), error)

    # {
    #   責務: [test_missing_file_fails_closed_only_when_installed: 欠落時の挙動を検証する]
    #   処理: [インストール済みでは拒否、ソース実行では実カタログを使うことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_missing_file_fails_closed_only_when_installed(self):
        catalog, error = self.load_with(FileNotFoundError("x"), installed=True)
        self.assertIsNone(catalog)
        self.assertIn("見つかりません", error)
        catalog, error = self.load_with(FileNotFoundError("x"), installed=False)
        self.assertEqual((catalog, error), (self.live, ""))

    # {
    #   責務: [test_working_directory_catalog_is_ignored: 作業フォルダの同名ファイルを読まないことを検証する]
    #   処理: [偽のcommands.jsonを置いた作業フォルダで、欠落時に拒否されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_working_directory_catalog_is_ignored(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "commands.json"), "w", encoding="utf-8") as handle:
                handle.write(json.dumps(self.live))
            before = os.getcwd()
            os.chdir(folder)
            try:
                catalog, error = self.load_with(FileNotFoundError("x"), installed=True)
            finally:
                os.chdir(before)
        self.assertIsNone(catalog)
        self.assertIn("見つかりません", error)


if __name__ == "__main__":
    unittest.main()
