"""Check work-size measurement and work-unit selection."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pick_work import eligible, load_excluded, select, to_candidate
from work_size import classify, is_excluded, parse_numstat


# {
#   責務: [WorkScriptTests: 更新量の測定と作業の選択の回帰テストを保持する]
#   フィールド: [unittest.TestCaseの検証状態のみ]
# }
class WorkScriptTests(unittest.TestCase):
    # {
    #   責務: [test_numstat_and_bands: numstatの解析と帯の分類を検査する]
    #   処理: [1: バイナリ・ロックを除く, 2: 帯の境界を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_numstat_and_bands(self):
        text = "10\t2\ta.py\n-\t-\tb.png\n5\t0\tCargo.lock\n1\t1\trust/x.rs\n"
        rows = parse_numstat(text)
        self.assertEqual(rows, [(10, 2, "a.py"), (1, 1, "rust/x.rs")])
        self.assertTrue(is_excluded("rust/Cargo.lock"))
        self.assertEqual(classify(3499), "under")
        self.assertEqual(classify(3500), "ok")
        self.assertEqual(classify(6500), "ok")
        self.assertEqual(classify(6501), "over")

    # {
    #   責務: [test_selection: 候補の選別と、目標に届くまでの足し込みを検査する]
    #   処理: [1: P4・保留・依存待ちを除く, 2: 約5000行で止まる, 3: 単独超過は1件だけ選ぶ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_selection(self):
        # {
        #   責務: [issue: テスト用のIssueのdictを作る]
        #   処理: [1: 番号・題名・本文を束ねる]
        #   引数: [number: 番号, title: 題名, body: 本文]
        #   戻り値: [Issueのdict]
        # }
        def issue(number, title, body=""):
            return {"number": number, "title": title, "body": body}

        issues = [
            issue(1, "[P1] a", "規模: 約3000行"),
            issue(2, "[P1] b", "規模: 約2500行"),
            issue(3, "[P2] c", "規模: 約2000行"),
            issue(4, "[P4] ai", "規模: 約100行"),
            issue(5, "[P1] wait", "所有者待ち"),
            issue(6, "[P1] dep", "依存: #1"),
        ]
        ready = eligible([to_candidate(i) for i in issues])
        self.assertEqual([c["number"] for c in ready], [1, 2, 3])
        chosen = select(ready)
        self.assertEqual([c["number"] for c in chosen], [1, 2])
        big = [to_candidate(issue(9, "[P1] big", "規模: 約9000行"))]
        self.assertEqual(len(select(big)), 1)
        self.assertEqual(to_candidate(issue(7, "x"))["size"], 800)

    # {
    #   責務: [test_exclude_file: 除外ファイルの番号が読めることを検査する]
    #   処理: [1: 実ファイルを読み、保留の番号が含まれ、コメント行が混ざらないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_exclude_file(self):
        excluded = load_excluded()
        self.assertTrue({40, 46, 55} <= excluded)
        self.assertNotIn(0, excluded)


if __name__ == "__main__":
    unittest.main()
