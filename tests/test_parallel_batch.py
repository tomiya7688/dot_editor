"""並列作業の台帳の検査・消費と、起動ゲートの拒否を確認する。"""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

import scripts.parallel_batch as batch

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "parallel_batch_gate.py"
SPEC = importlib.util.spec_from_file_location("parallel_batch_gate", HOOK)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


# {
#   "責務": ["ファイルが重ならない単位の一覧を作る"],
#   "処理": ["指定件数の単位を作る"],
#   "引数": [{"count": "件数"}],
#   "戻り値": ["単位の一覧"]
# }
def units(count=8):
    return [{"id": f"u{n}", "files": [f"src/f{n}.py"], "depends_on": []} for n in range(count)]


# {
#   "責務": ["台帳の検査とゲートの判定を一時フォルダで検査する"],
#   "フィールド": [{"ledger": "テストごとの台帳のパス"}]
# }
class ParallelBatchTests(unittest.TestCase):
    # {
    #   "責務": ["一時フォルダに台帳の置き場所を用意する"],
    #   "処理": ["一時フォルダを作り後始末を登録する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ledger = Path(temp.name) / "parallel-batch.json"

    # {
    #   "責務": ["起動の入力をフックに通す"],
    #   "処理": ["入力を JSON にして判定する"],
    #   "引数": [{"description": "説明", "prompt": "依頼文", "kind": "subagent_type"}],
    #   "戻り値": ["拒否の理由。通す場合は None"]
    # }
    def call(self, description="", prompt="", kind="implementer"):
        raw = json.dumps(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {
                    "subagent_type": kind,
                    "description": description,
                    "prompt": prompt,
                },
            }
        )
        output = gate.run(raw, self.ledger)
        return (
            json.loads(output)["hookSpecificOutput"]["permissionDecisionReason"] if output else None
        )

    # {
    #   "責務": ["plan が条件違反を拒否することを確かめる"],
    #   "処理": ["8未満・id重複・files重なり・同じbatchへの依存を検査する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_plan_rejects_invalid(self):
        cases = {"件以上": units(7)}
        duplicated = units()
        duplicated[1]["id"] = "u0"
        cases["重複"] = duplicated
        overlapping = units()
        overlapping[1]["files"] = ["./src/f0.py"]
        cases["重なって"] = overlapping
        folder = units()
        folder[1]["files"] = ["src"]
        cases["重なっています"] = folder
        dependent = units()
        dependent[1]["depends_on"] = ["u0"]
        cases["depends_on"] = dependent
        for word, value in cases.items():
            with self.subTest(word=word):
                with self.assertRaisesRegex(batch.BatchError, word):
                    batch.plan(value, self.ledger)
                self.assertFalse(self.ledger.exists())

    # {
    #   "責務": ["CLI の終了コードと残件表示を確かめる"],
    #   "処理": ["plan・launched・status を順に実行する", "8未満の plan が非0になることを確かめる"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_cli(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(batch.main(["plan", json.dumps(units(7))], self.ledger), 1)
            self.assertEqual(batch.main(["plan", json.dumps(units())], self.ledger), 0)
            self.assertEqual(batch.main(["launched", "u3"], self.ledger), 0)
            self.assertEqual(batch.main(["launched", "u3"], self.ledger), 1)
            self.assertEqual(batch.main(["status"], self.ledger), 0)
        self.assertIn("未起動7件", out.getvalue())

    # {
    #   "責務": ["起動のたびに単位が1つずつ消費され、使い切ると拒否することを確かめる"],
    #   "処理": ["順に起動する", "同じ単位の再起動と使い切り後を確かめる"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_consumption_order(self):
        batch.plan(units(), self.ledger)
        self.assertIsNone(self.call(description="u1 の実装"))
        self.assertIn("未起動の単位 id", self.call(description="u1 の実装"))
        self.assertIsNone(self.call(prompt="単位u0\n本文", kind="implementer-sonnet"))
        pending = [u["id"] for u in batch.load_units(self.ledger) if not u["launched"]]
        self.assertEqual(pending, [f"u{n}" for n in range(2, 8)])
        for name in pending:
            self.assertIsNone(self.call(description=name, kind="implementer-opus"))
        self.assertIn("未起動の単位がありません", self.call(description="u0"))

    # {
    #   "責務": ["台帳なしと8未満の台帳を拒否することを確かめる"],
    #   "処理": ["台帳なしで起動する", "手書きの7単位の台帳で起動する", "壊れた台帳で起動する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_missing_small_broken_ledger_denied(self):
        self.assertIn("parallel_batch.py plan", self.call(description="u0"))
        self.ledger.write_text(json.dumps({"units": units(7)}), encoding="utf-8")
        self.assertIn("件以上", self.call(description="u0"))
        self.ledger.write_text("{", encoding="utf-8")
        self.assertIn("読めません", self.call(description="u0"))

    # {
    #   "責務": ["照合できない id と複数指定を拒否して台帳を消費しないことを確かめる"],
    #   "処理": ["id なし・部分一致・2件指定・2行目だけの指定を試す"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_unmatched_id_denied(self):
        batch.plan(units(), self.ledger)
        for description, prompt in (
            ("実装", ""),
            ("u10", ""),
            ("u1 と u2", ""),
            ("実装", "概要\nu1"),
        ):
            with self.subTest(description=description, prompt=prompt):
                self.assertIsNotNone(self.call(description, prompt))
        self.assertFalse(any(u["launched"] for u in batch.load_units(self.ledger)))

    # {
    #   "責務": ["読み取り専用の起動は台帳なしでも通すことを確かめる"],
    #   "処理": ["調査系の型で判定する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_readonly_agents_pass(self):
        for kind in ("search", "grep", "docs", "Explore", "code-reviewer"):
            self.assertIsNone(self.call(kind=kind))

    # {
    #   "責務": ["直列のまま終わる場合だけ警告し、止めないことを確かめる"],
    #   "処理": ["起動1件と2件で Stop を判定する"],
    #   "引数": [],
    #   "戻り値": ["なし"]
    # }
    def test_stop_warning(self):
        raw = json.dumps({"hook_event_name": "Stop"})
        self.assertEqual(gate.run(raw, self.ledger), "")
        batch.plan(units(), self.ledger)
        batch.mark_launched("u0", self.ledger)
        output = json.loads(gate.run(raw, self.ledger))
        self.assertEqual(list(output), ["systemMessage"])
        batch.mark_launched("u1", self.ledger)
        self.assertEqual(gate.run(raw, self.ledger), "")


if __name__ == "__main__":
    unittest.main()
