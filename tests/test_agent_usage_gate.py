"""サブエージェントの使用割合の検査（check_ledger）を確認するテスト。"""

import unittest

import scripts.agent_usage as usage


def row(model, reason=""):
    """使用記録の1行を作る。

    引数: model（モデル名）、reason（理由）。
    戻り値: 使用記録の1行の辞書。
    """
    return {
        "date": "2026-12-20",
        "target": "t",
        "agent": "a",
        "model": model,
        "task": "x",
        "reason": reason,
    }


class CheckLedgerTest(unittest.TestCase):
    """check_ledger が割合の規則を守らせることを確認する。"""

    def test_non_haiku_without_reason_is_refused(self):
        """haiku 以外で reason が無い追加行を拒否することを確認する。"""
        base = [row("haiku")]
        head = base + [row("sonnet", "")]
        self.assertTrue(usage.check_ledger(head, base))

    def test_haiku_only_addition_is_ok(self):
        """haiku だけの追加は、割合が上限を超えていても通すことを確認する。"""
        base = [row("haiku")] * 4 + [row("sonnet", "理由")]
        head = base + [row("haiku")]
        self.assertEqual(usage.check_ledger(head, base), [])

    def test_adding_sonnet_while_over_limit_is_refused(self):
        """上限超過の状態で sonnet の起動を増やす変更を拒否することを確認する。"""
        base = [row("haiku")] * 4 + [row("sonnet", "理由")]
        head = base + [row("sonnet", "理由")]
        self.assertTrue(usage.check_ledger(head, base))

    def test_no_base_only_checks_reason(self):
        """基準が無いときは、追加行の reason 検査だけを行うことを確認する。"""
        head = [row("haiku"), row("sonnet", "理由あり")]
        self.assertEqual(usage.check_ledger(head, None), [])


if __name__ == "__main__":
    unittest.main()
