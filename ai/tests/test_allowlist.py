"""許可コマンドの集合と、本体CLIのコマンド表との対応の単体テスト。"""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

from ai import actor_schema as schema

REPO_ROOT = Path(__file__).resolve().parents[2]
RUST_COMMAND_TABLE = REPO_ROOT / "rust" / "crates" / "hyper-dot-cli" / "src" / "command_table.rs"


# {
#   責務: [許可コマンドの集合と本体CLIとの対応を確認するテストケース。]
#   フィールド: [なし。unittest.TestCase を継承する]
# }
class AllowlistTest(unittest.TestCase):
    """
    責務: 許可コマンドの集合と、本体CLIとの対応を確認する。
    処理: 設計書6節の12件と一致すること、Rust CLIのコマンド表に実在することを検査する。
    引数: なし（unittestが実行する）。
    戻り値: なし。
    フィールド: なし。
    """

    EXPECTED = {
        "canvas.resolution.set",
        "pixel.paint",
        "pixel.erase",
        "pixel.fill",
        "detail.split",
        "detail.split_region",
        "detail.discard",
        "layer.add",
        "layer.select",
        "layer.move",
        "layer.visibility",
        "layer.rename",
    }

    # {
    #   責務: [許可コマンドは設計書6節の表と一致する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_allowlist_matches_design_table(self):
        """許可コマンドは設計書6節の表と一致する。"""
        self.assertEqual(set(schema.allowed_command_names()), self.EXPECTED)

    # {
    #   責務: [許可コマンドの CLI 経路は、Rust 版のコマンド表に実在する。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_every_allowed_command_exists_in_rust_command_table(self):
        """許可コマンドの CLI 経路は、Rust 版のコマンド表に実在する。"""
        text = RUST_COMMAND_TABLE.read_text(encoding="utf-8")
        cli_paths = set()
        for match in re.finditer(r"path:\s*&\[([^\]]*)\]", text):
            cli_paths.add(tuple(re.findall(r'"([^"]+)"', match.group(1))))
        for name in schema.allowed_command_names():
            cli = schema.cli_path_of(name)
            with self.subTest(cmd=name):
                self.assertIn(cli, cli_paths)

    # {
    #   責務: [読み取り・画像取り込み・準備/保存系の CLI 経路は許可されない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_read_only_and_runner_commands_are_not_allowed(self):
        """読み取り・画像取り込み・準備/保存系の CLI 経路は許可されない。"""
        for cli in [
            ("pixel", "sample"),
            ("detail", "info"),
            ("layer", "list"),
            ("canvas", "info"),
            ("status",),
            ("import", "image"),
            ("export", "render"),
            ("project", "new"),
            ("batch", "apply"),
        ]:
            with self.subTest(cli=cli):
                self.assertNotIn(
                    cli, {schema.cli_path_of(n) for n in schema.allowed_command_names()}
                )

    # {
    #   責務: [Actor 側スキーマモジュールは、ファイル・ネットワーク・プロセスへの権限を import しない。]
    #   処理: [
    #     1: unittest のアサートで期待どおりの受理と拒否を検査する。
    #   ]
    #   引数: [
    #     self: テストケース。
    #   ]
    #   戻り値: [なし。]
    # }
    def test_module_has_no_io_or_network_imports(self):
        """Actor 側スキーマモジュールは、ファイル・ネットワーク・プロセスへの権限を import しない。"""
        source = (REPO_ROOT / "ai" / "actor_schema.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        allowed = {"__future__", "copy", "math", "re", "typing", "dataclasses"}
        self.assertLessEqual(imported, allowed)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, {"open", "eval", "exec", "__import__"})


if __name__ == "__main__":
    unittest.main()
