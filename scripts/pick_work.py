"""開いているIssueから、更新量の合計が約5000行になるよう、1回の作業のまとまりを選んで表示する。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

TARGET = 5000
MAXIMUM = 6500
DEFAULT_SIZE = 800
REPO = "tomiya7688/dot_editor"
PRIORITY = re.compile(r"\[P([0-4])(?![0-9])")
SIZE = re.compile(r"規模[:：]\s*約?\s*(\d+)\s*行")
DEPENDS = re.compile(r"依存[:：][^\n]*")
ISSUE_REF = re.compile(r"#(\d+)")
BLOCKED_MARKERS = ("所有者待ち", "実機確認待ち")
EXCLUDE_FILE = Path(__file__).with_name("pick_work_exclude.txt")


# {
#   責務: [fetch_issues: GitHubの開いているIssue（PRを除く）を取得する]
#   処理: [1: gh api で全件を読み、pull_request付きを除く]
#   引数: []
#   戻り値: [Issueのdictのリスト]
# }
def fetch_issues() -> list[dict]:
    done = subprocess.run(
        ["gh", "api", "--paginate", f"repos/{REPO}/issues?state=open&per_page=100"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    text = done.stdout.replace("][", ",")
    return [item for item in json.loads(text) if "pull_request" not in item]


# {
#   責務: [load_excluded: 除外ファイルから、候補にしないIssue番号を読む]
#   処理: [1: 空行と#で始まるコメントを飛ばし、行頭の「#番号」を集める]
#   引数: [path: 除外ファイル]
#   戻り値: [Issue番号の集合]
# }
def load_excluded(path: Path = EXCLUDE_FILE) -> set[int]:
    if not path.is_file():
        return set()
    found = re.findall(r"^#(\d+)\b", path.read_text(encoding="utf-8"), re.MULTILINE)
    return {int(number) for number in found}


# {
#   責務: [to_candidate: Issueを優先度・規模・依存・保留の情報へ変換する]
#   処理: [
#     1: タイトルの[P0〜P4]を優先度にする（無ければ3）,
#     2: 本文の「規模: 約N行」を読む（無ければ既定値）,
#     3: 「依存:」行のIssue番号と、保留の目印を調べる
#   ]
#   引数: [issue: Issueのdict]
#   戻り値: [candidateのdict]
# }
def to_candidate(issue: dict) -> dict:
    title, body = issue.get("title", ""), issue.get("body") or ""
    priority = PRIORITY.search(title)
    size = SIZE.search(body)
    depends = DEPENDS.search(body)
    return {
        "number": issue["number"],
        "title": title,
        "priority": int(priority.group(1)) if priority else 3,
        "size": int(size.group(1)) if size else DEFAULT_SIZE,
        "estimated": size is not None,
        "depends": sorted({int(n) for n in ISSUE_REF.findall(depends.group(0))}) if depends else [],
        "blocked": any(marker in body or marker in title for marker in BLOCKED_MARKERS),
    }


# {
#   責務: [eligible: 今すぐ着手できる候補だけを優先順に並べる]
#   処理: [
#     1: P4と保留の目印つきを除く,
#     2: 開いているIssueに依存するものを除く,
#     3: 優先度・番号の順に並べる
#   ]
#   引数: [candidates: 候補のリスト]
#   戻り値: [着手できる候補のリスト]
# }
def eligible(candidates: list[dict]) -> list[dict]:
    open_numbers = {c["number"] for c in candidates}
    ready = [
        c
        for c in candidates
        if c["priority"] < 4 and not c["blocked"] and not (set(c["depends"]) & open_numbers)
    ]
    return sorted(ready, key=lambda c: (c["priority"], c["number"]))


# {
#   責務: [select: 合計が目標に届くまで候補を足して、1回の作業のまとまりを決める]
#   処理: [
#     1: 優先順に、上限を超えない候補を足す,
#     2: 合計が目標以上になったら止める,
#     3: 先頭の候補が単独で上限を超えるときは、それだけを選び分割を促す
#   ]
#   引数: [ready: 着手できる候補, target: 目標の行数, maximum: 上限の行数]
#   戻り値: [選んだ候補のリスト]
# }
def select(ready: list[dict], target: int = TARGET, maximum: int = MAXIMUM) -> list[dict]:
    chosen: list[dict] = []
    total = 0
    for candidate in ready:
        if total >= target:
            break
        if total + candidate["size"] <= maximum or not chosen:
            chosen.append(candidate)
            total += candidate["size"]
    return chosen


# {
#   責務: [main: 候補を選んで表で表示する]
#   処理: [1: Issueを読む, 2: 選ぶ, 3: 合計・見積もりなしの数・分割の要否を出す]
#   引数: [argv: コマンドライン引数]
#   戻り値: [終了コード]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--issues-json", type=Path, help="gh api の結果のファイル（省略時は取得する）"
    )
    parser.add_argument("--target", type=int, default=TARGET)
    parser.add_argument("--max", type=int, default=MAXIMUM, dest="maximum")
    args = parser.parse_args(argv)
    if args.issues_json:
        issues = [
            i
            for i in json.loads(args.issues_json.read_text(encoding="utf-8"))
            if "pull_request" not in i
        ]
    else:
        issues = fetch_issues()
    skip = load_excluded()
    candidates = [to_candidate(i) for i in issues if i["number"] not in skip]
    chosen = select(eligible(candidates), args.target, args.maximum)
    if not chosen:
        print(
            "着手できるIssueがありません（保留・依存待ち・P4だけ）。新しい設計か、改善の起票を先に行ってください。"
        )
        return 0
    total = sum(c["size"] for c in chosen)
    for c in chosen:
        mark = "" if c["estimated"] else "（規模は既定値）"
        print(f"#{c['number']} P{c['priority']} 約{c['size']}行{mark} {c['title']}")
    print(f"合計 約{total} 行 / 目標 {args.target} 行")
    if total < args.target * 0.7:
        print("不足: 既存部分の改良（テスト・設計書・未検証項目）か、次の単位を足してください。")
    if len(chosen) == 1 and total > args.maximum:
        print("単独で上限超過: 設計書の対応表の単位を、PRに収まる大きさへ分割してください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
