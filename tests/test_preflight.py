"""Check the pure decision parts of scripts/preflight.py without running commands."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preflight import (
    docs_warning_result,
    format_check_result,
    missing_py_modules,
    parse_py_modules,
)


# {
#   責務: [PreflightTests: preflightの判定部分の回帰テストを保持する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class PreflightTests(unittest.TestCase):
    # {
    #   責務: [make_root: 一時ディレクトリにpyprojectとsrcを作る]
    #   処理: [1: srcにファイルを作る, 2: pyprojectを書く]
    #   引数: [tmp: 一時ディレクトリ, declared: 宣言するモジュール名, files: srcのファイル名]
    #   戻り値: [作成したルートのPath]
    # }
    def make_root(self, tmp, declared, files):
        root = Path(tmp)
        (root / "src").mkdir()
        for name in files:
            (root / "src" / name).write_text("", encoding="utf-8")
        names = ", ".join(f'"{n}"' for n in declared)
        (root / "pyproject.toml").write_text(
            f"[tool.setuptools]\npy-modules = [{names}]\n", encoding="utf-8"
        )
        return root

    # {
    #   責務: [test_missing_module_detected: 足りないモジュールの検出を確認する]
    #   処理: [1: 不足を検出させる, 2: 結果を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_missing_module_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp, ["a"], ["a.py", "b.py", "__init__.py"])
            self.assertEqual(missing_py_modules(root), ["b"])

    # {
    #   責務: [test_all_modules_declared: 揃っているときに不足が無いことを確認する]
    #   処理: [1: 揃った構成を作る, 2: 不足が無いことを比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_all_modules_declared(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp, ["a", "b"], ["a.py", "b.py"])
            self.assertEqual(missing_py_modules(root), [])
            self.assertEqual(parse_py_modules((root / "pyproject.toml").read_text()), {"a", "b"})

    # {
    #   責務: [test_uncommitted_fails_format: 未コミット変更で整形検査が失敗扱いになることを確認する]
    #   処理: [1: 変更ありの出力を渡す, 2: 空の出力を渡す]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_uncommitted_fails_format(self):
        self.assertIn("未コミット", format_check_result(" M src/a.py\n"))
        self.assertIsNone(format_check_result("\n"))

    # {
    #   責務: [test_unrelated_doc_warnings_pass: 変更外の警告だけなら成功になることを確認する]
    #   処理: [1: 変更外の警告と全体の警告を渡す, 2: 成功と件数表示を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_unrelated_doc_warnings_pass(self):
        output = "警告: 提案.md: 要約なし\n警告: 目次(README.md)がありません\n"
        ok, detail = docs_warning_result(output, ["docs/他.md", "src/a.py"])
        self.assertTrue(ok)
        self.assertIn("2件", detail)

    # {
    #   責務: [test_related_doc_warning_fails: 変更ファイルの警告があれば失敗になることを確認する]
    #   処理: [1: 変更ファイルと無関係ファイルの警告を渡す, 2: 失敗と出力内容を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_related_doc_warning_fails(self):
        output = "警告: 提案.md: 要約なし\n警告: dot-editor-ai/設計書.md: 要約なし\n"
        ok, detail = docs_warning_result(output, ["docs/dot-editor-ai/設計書.md"])
        self.assertFalse(ok)
        self.assertIn("dot-editor-ai/設計書.md", detail)
        self.assertNotIn("提案.md: 要約なし", detail.split("\n警告（")[0])


if __name__ == "__main__":
    unittest.main()
