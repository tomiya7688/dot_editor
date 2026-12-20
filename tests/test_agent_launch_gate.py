"""Check the Agent launch gate for haiku, over-limit and unreadable usage records."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HOOK = (
    Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "agent_launch_gate.py"
)
SPEC = importlib.util.spec_from_file_location("agent_launch_gate", HOOK)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

HEADER = "date,target,agent,model,task,reason\n"
# 合計10件中 sonnet が3件（30%）で上限 18% を超える
OVER_SONNET = (
    HEADER
    + "".join("2026-12-20,#1,implementer-sonnet,sonnet,t,r\n" for _ in range(3))
    + "".join("2026-12-20,#1,implementer,haiku,t,r\n" for _ in range(7))
)
# 合計10件中 sonnet が1件（10%）で上限内、opus は 0 件
UNDER_SONNET = (
    HEADER
    + "2026-12-20,#1,implementer-sonnet,sonnet,t,r\n"
    + "".join("2026-12-20,#1,implementer,haiku,t,r\n" for _ in range(9))
)
# 合計2件中 opus が1件（50%）で上限 2% を超える
OVER_OPUS = (
    HEADER
    + "2026-12-20,#1,implementer-opus,opus,t,r\n2026-12-20,#1,implementer,haiku,t,r\n"
)


# {
#   責務: [GateTests: 起動ゲートの判定を一時的な使用記録で検査する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class GateTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダを作り、テストごとの使用記録の置き場所を用意する]
    #   処理: [
    #     1: 一時フォルダを作る
    #     2: 後始末を登録する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    # {
    #   責務: [ledger: 指定内容の使用記録CSVを一時フォルダに書く]
    #   処理: [
    #     1: 内容を UTF-8 のファイルとして書く
    #     2: そのパスを返す
    #   ]
    #   引数: [
    #     text: CSVの内容
    #     name: ファイル名
    #   ]
    #   戻り値: [書いた使用記録のパス]
    # }
    def ledger(self, text, name="model-usage.csv"):
        path = self.folder / name
        path.write_bytes(text.encode("utf-8"))
        return path

    # {
    #   責務: [call: Agent 起動の入力を作ってフックに通す]
    #   処理: [
    #     1: tool_name と tool_input を JSON にする
    #     2: run で判定し、出力を辞書にして返す
    #   ]
    #   引数: [
    #     model: Agent の model 指定
    #     ledger: 使用記録のパス
    #     tool_name: ツール名
    #   ]
    #   戻り値: [フックの出力の辞書。通す場合は None]
    # }
    def call(self, model, ledger, tool_name="Agent"):
        raw = json.dumps({"tool_name": tool_name, "tool_input": {"model": model}})
        output = gate.run(raw, ledger)
        return json.loads(output) if output else None

    # {
    #   責務: [test_haiku_passes: haiku の起動は使用記録に関係なく通すことを確かめる]
    #   処理: [
    #     1: 超過中の使用記録で haiku を判定する
    #     2: 出力が無いことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_haiku_passes(self):
        self.assertIsNone(self.call("haiku", self.ledger(OVER_SONNET)))

    # {
    #   責務: [test_over_limit_sonnet_denied: 超過中の sonnet を拒否することを確かめる]
    #   処理: [
    #     1: 超過中の使用記録で sonnet を判定する
    #     2: deny と日本語の理由、超過した割合を確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_over_limit_sonnet_denied(self):
        out = self.call("sonnet", self.ledger(OVER_SONNET))
        decision = out["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("sonnet", decision["permissionDecisionReason"])
        self.assertIn("30.0%", decision["permissionDecisionReason"])
        self.assertIn("18%", decision["permissionDecisionReason"])

    # {
    #   責務: [test_under_limit_sonnet_passes: 上限内の sonnet は通すことを確かめる]
    #   処理: [
    #     1: 上限内の使用記録で sonnet を判定する
    #     2: 出力が無いことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_under_limit_sonnet_passes(self):
        self.assertIsNone(self.call("sonnet", self.ledger(UNDER_SONNET)))

    # {
    #   責務: [test_over_limit_opus_denied: 超過中の opus を拒否することを確かめる]
    #   処理: [
    #     1: 超過中の使用記録で opus を判定する
    #     2: deny が返ることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_over_limit_opus_denied(self):
        out = self.call("opus", self.ledger(OVER_OPUS))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    # {
    #   責務: [test_missing_ledger_denied: 使用記録が無い時の sonnet を安全側で拒否することを確かめる]
    #   処理: [
    #     1: 存在しないパスで sonnet を判定する
    #     2: 理由に「使用記録を読めないため」が入ることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_missing_ledger_denied(self):
        out = self.call("sonnet", self.folder / "missing.csv")
        decision = out["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("使用記録を読めないため", decision["permissionDecisionReason"])

    # {
    #   責務: [test_corrupt_ledger_denied: 壊れた使用記録の sonnet を安全側で拒否することを確かめる]
    #   処理: [
    #     1: UTF-8 として読めないバイト列の使用記録を用意する
    #     2: sonnet を判定し、読めない理由で拒否されることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_corrupt_ledger_denied(self):
        path = self.folder / "corrupt.csv"
        path.write_bytes(b"\xff\xfe\x00garbage\x80\x81")
        out = self.call("sonnet", path)
        self.assertIn(
            "使用記録を読めないため",
            out["hookSpecificOutput"]["permissionDecisionReason"],
        )

    # {
    #   責務: [test_non_agent_tool_ignored: Agent 以外のツールは超過中でも無視することを確かめる]
    #   処理: [
    #     1: Edit ツールで sonnet を指定した入力を判定する
    #     2: 出力が無いことを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_non_agent_tool_ignored(self):
        self.assertIsNone(
            self.call("sonnet", self.ledger(OVER_SONNET), tool_name="Edit")
        )

    # {
    #   責務: [test_full_model_id_gated: 完全IDの sonnet も対象になることを確かめる]
    #   処理: [
    #     1: 超過中の使用記録で完全IDの sonnet を判定する
    #     2: deny が返ることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_full_model_id_gated(self):
        out = self.call("claude-sonnet-4-5", self.ledger(OVER_SONNET))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
