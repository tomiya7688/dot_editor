"""並列作業のフックが、起動の拒否と Stop の停止を実際に行うことを確認する。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


# {
#   "責務": ["ファイルが重ならない単位の一覧を作る"],
#   "処理": ["指定件数の未起動の単位を作る"],
#   "引数": [{"count": "件数"}],
#   "戻り値": ["単位の一覧"]
# }
def units(count):
    return [{"id": f"u{n}", "files": [f"src/f{n}.py"], "launched": False} for n in range(count)]


# {
#   "責務": ["フックを別プロセスで動かし、Claude Code が受け取る出力を検査する"],
#   "フィールド": [{"root": "フックと台帳を写した一時リポジトリ"}]
# }
class ParallelBatchGateTests(unittest.TestCase):
    # {
    #   "責務": ["本物の台帳に触れない一時リポジトリを用意する"],
    #   "処理": ["フックと判定スクリプトを写す"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in (
            ".claude/hooks/parallel_batch_gate.py",
            ".claude/hooks/agent_launch_gate.py",
            "scripts/parallel_batch.py",
        ):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, target)

    # {
    #   "責務": ["単位の一覧を台帳に直接書く"],
    #   "処理": ["plan の検査を通さず、件数不足の台帳も作る"],
    #   "引数": [{"value": "単位の一覧"}],
    #   "戻り値": ["なし"]
    # }
    def write_ledger(self, value):
        path = self.root / ".claude" / "parallel-batch.json"
        path.write_text(json.dumps({"units": value}), encoding="utf-8")

    # {
    #   "責務": ["フックに入力を渡して出力を読む"],
    #   "処理": ["別プロセスで実行し、終了コード0を確かめる"],
    #   "引数": [{"data": "フックの入力"}],
    #   "戻り値": ["出力の JSON。出力が無ければ None"]
    # }
    def hook(self, data):
        result = subprocess.run(
            [sys.executable, str(self.root / ".claude" / "hooks" / "parallel_batch_gate.py")],
            input=json.dumps(data).encode("utf-8"),
            capture_output=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=True,
        )
        return json.loads(result.stdout) if result.stdout else None

    # {
    #   "責務": ["実装系の起動を判定する"],
    #   "処理": ["単位 u0 を指定した Agent の入力を渡す"],
    #   "引数": [],
    #   "戻り値": ["出力の JSON。許可なら None"]
    # }
    def launch(self):
        return self.hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "implementer", "description": "u0"},
            }
        )

    # {
    #   "責務": ["起動が指定の理由で拒否されることを確かめる"],
    #   "処理": ["deny と理由の文言を検査する"],
    #   "引数": [{"word": "理由に含まれる文言"}],
    #   "戻り値": ["なし"]
    # }
    def assert_denied(self, word):
        output = self.launch()["hookSpecificOutput"]
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn(word, output["permissionDecisionReason"])

    # {
    #   "責務": ["台帳が無ければ拒否することを確かめる"],
    #   "処理": ["台帳を作らずに起動する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_no_ledger_denied(self):
        self.assert_denied("台帳がありません")

    # {
    #   "責務": ["8件未満の台帳では拒否することを確かめる"],
    #   "処理": ["7件の台帳で起動する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_small_ledger_denied(self):
        self.write_ledger(units(7))
        self.assert_denied("8件以上")

    # {
    #   "責務": ["8件以上の台帳では起動できることを確かめる"],
    #   "処理": ["8件の台帳で起動する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_enough_units_allowed(self):
        self.write_ledger(units(8))
        self.assertIsNone(self.launch())

    # {
    #   "責務": ["未起動が残る間は起動件数によらず Stop を止めることを確かめる"],
    #   "処理": ["起動0件・2件・7件で block と未起動件数を検査し、全件起動後は何も出ないことを確かめる"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_stop_blocks_while_pending(self):
        value = units(8)
        for launched in (0, 2, 7):
            for unit in value[:launched]:
                unit["launched"] = True
            self.write_ledger(value)
            with self.subTest(launched=launched):
                output = self.hook({"hook_event_name": "Stop", "stop_hook_active": False})
                self.assertEqual(output["decision"], "block")
                self.assertIn(f"未起動{8 - launched}件", output["reason"])
                self.assertIn("systemMessage", output)
        value[7]["launched"] = True
        self.write_ledger(value)
        self.assertIsNone(self.hook({"hook_event_name": "Stop"}))

    # {
    #   "責務": ["Stop フックで続行中なら再び止めないことを確かめる"],
    #   "処理": ["stop_hook_active を true にして Stop を判定する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_stop_hook_active_not_blocked(self):
        self.write_ledger(units(8))
        output = self.hook({"hook_event_name": "Stop", "stop_hook_active": True})
        self.assertEqual(list(output), ["systemMessage"])


if __name__ == "__main__":
    unittest.main()
