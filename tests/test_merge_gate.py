"""scripts/merge_gate.py の CI 判定を確認するテスト。"""

import unittest
from unittest import mock

import scripts.merge_gate as gate


# {
#   責務: [CheckCiTest: check_ci が同じ SHA の pull_request 実行だけで判定することを確認する]
#   フィールド: []
# }
class CheckCiTest(unittest.TestCase):
    # {
    #   責務: [_runs: API の応答を模擬する]
    #   処理: [gh_json を、与えた実行一覧を返すパッチに差し替える]
    #   引数: [runs: workflow_runs の一覧]
    #   戻り値: [gh_json を差し替えたパッチ]
    # }
    def _runs(self, runs):
        return mock.patch.object(gate, "gh_json", return_value={"workflow_runs": runs})

    # {
    #   責務: [test_no_runs_is_not_ok: 実行が無いときは合格にしないことを確認する]
    #   処理: [check_ci に実行なし を渡して結果を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし（assert で確認する）]
    # }
    def test_no_runs_is_not_ok(self):
        with self._runs([]):
            ok, _ = gate.check_ci("abc")
        self.assertFalse(ok)

    # {
    #   責務: [test_queued_is_not_ok: 未完了の実行があるときは合格にしないことを確認する]
    #   処理: [check_ci に未完了 を渡して結果を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし（assert で確認する）]
    # }
    def test_queued_is_not_ok(self):
        with self._runs([{"name": "CI", "status": "queued", "conclusion": None}]):
            ok, reason = gate.check_ci("abc")
        self.assertFalse(ok)
        self.assertIn("未完了", reason)

    # {
    #   責務: [test_failure_is_not_ok: 失敗が1件でもあれば合格にしないことを確認する]
    #   処理: [check_ci に失敗 を渡して結果を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし（assert で確認する）]
    # }
    def test_failure_is_not_ok(self):
        runs = [
            {"name": "CI", "status": "completed", "conclusion": "success"},
            {"name": "Lint", "status": "completed", "conclusion": "failure"},
        ]
        with self._runs(runs):
            ok, reason = gate.check_ci("abc")
        self.assertFalse(ok)
        self.assertIn("Lint=failure", reason)

    # {
    #   責務: [test_all_success_is_ok: 全件 success のときだけ合格にすることを確認する]
    #   処理: [check_ci に全件 success を渡して結果を調べる]
    #   引数: [self: テストケース]
    #   戻り値: [なし（assert で確認する）]
    # }
    def test_all_success_is_ok(self):
        runs = [{"name": "CI", "status": "completed", "conclusion": "success"}]
        with self._runs(runs):
            ok, _ = gate.check_ci("abc")
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
