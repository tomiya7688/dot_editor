"""scripts/merge_gate.py の CI 判定を確認するテスト。"""

import unittest
from unittest import mock

import scripts.merge_gate as gate


class CheckCiTest(unittest.TestCase):
    """check_ci が、同じ SHA の pull_request 実行だけで判定することを確認する。"""

    def _runs(self, runs):
        """API の応答を模擬する。

        引数: runs（workflow_runs の一覧）。
        戻り値: gh_json を差し替えたパッチ。
        """
        return mock.patch.object(gate, "gh_json", return_value={"workflow_runs": runs})

    def test_no_runs_is_not_ok(self):
        """CI 実行が無いときは合格にしないことを確認する。"""
        with self._runs([]):
            ok, _ = gate.check_ci("abc")
        self.assertFalse(ok)

    def test_queued_is_not_ok(self):
        """未完了の実行があるときは合格にしないことを確認する。"""
        with self._runs([{"name": "CI", "status": "queued", "conclusion": None}]):
            ok, reason = gate.check_ci("abc")
        self.assertFalse(ok)
        self.assertIn("未完了", reason)

    def test_failure_is_not_ok(self):
        """失敗が1件でもあれば合格にしないことを確認する。"""
        runs = [
            {"name": "CI", "status": "completed", "conclusion": "success"},
            {"name": "Lint", "status": "completed", "conclusion": "failure"},
        ]
        with self._runs(runs):
            ok, reason = gate.check_ci("abc")
        self.assertFalse(ok)
        self.assertIn("Lint=failure", reason)

    def test_all_success_is_ok(self):
        """全件 success のときだけ合格にすることを確認する。"""
        runs = [{"name": "CI", "status": "completed", "conclusion": "success"}]
        with self._runs(runs):
            ok, _ = gate.check_ci("abc")
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
