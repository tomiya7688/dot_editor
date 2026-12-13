"""Check the pure decision parts of scripts/preflight.py without running commands."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preflight import format_check_result, missing_py_modules, parse_py_modules


# {
#   責務: [PreflightTests: preflightの判定部分の回帰テストを保持する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class PreflightTests(unittest.TestCase):
    # {
    #   責務: [make_root: 一時ディレクトリにpyprojectとsrcを作る]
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
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_missing_module_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp, ["a"], ["a.py", "b.py", "__init__.py"])
            self.assertEqual(missing_py_modules(root), ["b"])

    # {
    #   責務: [test_all_modules_declared: 揃っているときに不足が無いことを確認する]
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
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_uncommitted_fails_format(self):
        self.assertIn("未コミット", format_check_result(" M src/a.py\n"))
        self.assertIsNone(format_check_result("\n"))


if __name__ == "__main__":
    unittest.main()
