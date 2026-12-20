"""サブエージェントの使用割合の検査（check_ledger）を確認するテスト。"""

import unittest

import scripts.agent_usage as usage


# {
#   責務: [row: 使用記録の1行を作る]
#   処理: [
#     1: 指定の内容で使用記録の辞書を組み立てる
#     2: 組み立てた辞書を返す
#   ]
#   引数: [
#     model: モデル名
#   ]
#   戻り値: [使用記録の1行の辞書]
# }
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


# {
#   責務: [CheckLedgerTest: check_ledger の割合の規則を確認するテストの集まり]
#   フィールド: []
# }
class CheckLedgerTest(unittest.TestCase):
    """check_ledger が割合の規則を守らせることを確認する。"""

    # {
    #   責務: [test_non_haiku_without_reason_is_refused: haiku以外でreasonが無い追加行の拒否を確認する]
    #   処理: [
    #     1: 指定の内容で使用記録の辞書を組み立てる
    #     2: 組み立てた辞書を返す
    #   ]
    #   引数: [
    #     なし（unittestから呼ばれる）
    #   ]
    #   戻り値: [なし（失敗時は例外を送出する）]
    # }
    def test_non_haiku_without_reason_is_refused(self):
        """haiku 以外で reason が無い追加行を拒否することを確認する。"""
        base = [row("haiku")]
        head = base + [row("sonnet", "")]
        self.assertTrue(usage.check_ledger(head, base))

    # {
    #   責務: [test_haiku_only_addition_is_ok: haikuだけの追加は上限超過でも通ることを確認する]
    #   処理: [
    #     1: 指定の内容で使用記録の辞書を組み立てる
    #     2: 組み立てた辞書を返す
    #   ]
    #   引数: [
    #     なし（unittestから呼ばれる）
    #   ]
    #   戻り値: [なし（失敗時は例外を送出する）]
    # }
    def test_haiku_only_addition_is_ok(self):
        """haiku だけの追加は、割合が上限を超えていても通すことを確認する。"""
        base = [row("haiku")] * 4 + [row("sonnet", "理由")]
        head = base + [row("haiku")]
        self.assertEqual(usage.check_ledger(head, base), [])

    # {
    #   責務: [test_adding_sonnet_while_over_limit_is_refused: 上限超過の状態でsonnetを増やす変更の拒否を確認する]
    #   処理: [
    #     1: 指定の内容で使用記録の辞書を組み立てる
    #     2: 組み立てた辞書を返す
    #   ]
    #   引数: [
    #     なし（unittestから呼ばれる）
    #   ]
    #   戻り値: [なし（失敗時は例外を送出する）]
    # }
    def test_adding_sonnet_while_over_limit_is_refused(self):
        """上限超過の状態で sonnet の起動を増やす変更を拒否することを確認する。"""
        base = [row("haiku")] * 4 + [row("sonnet", "理由")]
        head = base + [row("sonnet", "理由")]
        self.assertTrue(usage.check_ledger(head, base))

    # {
    #   責務: [test_no_base_only_checks_reason: 基準が無いときのreason検査だけを確認する]
    #   処理: [
    #     1: 指定の内容で使用記録の辞書を組み立てる
    #     2: 組み立てた辞書を返す
    #   ]
    #   引数: [
    #     なし（unittestから呼ばれる）
    #   ]
    #   戻り値: [なし（失敗時は例外を送出する）]
    # }
    def test_no_base_only_checks_reason(self):
        """基準が無いときは、追加行の reason 検査だけを行うことを確認する。"""
        head = [row("haiku"), row("sonnet", "理由あり")]
        self.assertEqual(usage.check_ledger(head, None), [])


if __name__ == "__main__":
    unittest.main()
