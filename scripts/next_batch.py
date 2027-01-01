"""次の並列作業の候補を、Issue と候補表から毎回同じ手順で選ぶ。

責務: 作業の種類（実装・設計・Issue起票・評価・学習）から、互いに依存せず変更ファイルが重ならない単位を 8〜12 件選ぶ。
処理: 1. オープンな Issue を取得する（PR は除く）。
      2. scripts/batch_candidates.json の候補のうち、Issue が開いていて変更ファイルが既に選ばれたものと重ならないものを順に取る。
      3. 12 件まで選ぶ。8 件に届かない時は不足数と、候補表に無い Issue（設計・起票が必要なもの）を報告する。
      4. parallel_batch.py の plan に渡せる JSON を標準出力に出す。
引数: --min は下限（既定 8）、--max は上限（既定 12）。--json で JSON だけを出す。
戻り値: 0（選べた）、2（下限に届かない）。
副作用: なし（読み取りのみ）。
エラー: gh api の失敗は標準エラーに出して終了コード 1。
補足: 候補表は作業ごとに追記する。候補表が空でも設計・起票の対象を報告するので、次に何をするか毎回分かる。
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = "tomiya7688/dot_editor"
CANDIDATES = Path(__file__).with_name("batch_candidates.json")


# {
#   責務: [open_issue_numbers: 開いているIssueの番号を集める（PRを除く）]
#   処理: [
#     1: gh api で開いているIssueを読む
#     2: pull_request を持つ項目を除いて番号を集める
#   ]
#   引数: []
#   戻り値: [Issue番号の集合]
#   エラー: [RuntimeError（gh api が失敗したとき）]
# }
def open_issue_numbers() -> set[int]:
    out = subprocess.run(
        ["gh", "api", f"repos/{REPO}/issues?state=open&per_page=100"],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip())
    return {item["number"] for item in json.loads(out.stdout) if "pull_request" not in item}


# {
#   責務: [select: 候補表から、変更ファイルが重ならない単位を順に選ぶ]
#   処理: [
#     1: 開いているIssueの候補だけを見る
#     2: 既に選んだ単位とファイルが重なる候補と、上限を超える候補は外す
#     3: 選んだ単位と外した候補を返す
#   ]
#   引数: [
#     candidates: 候補表の辞書のリスト,
#     open_numbers: 開いているIssue番号の集合,
#     maximum: 選ぶ上限
#   ]
#   戻り値: [(選んだ単位のリスト, 外した候補のリスト)]
# }
def select(
    candidates: list[dict], open_numbers: set[int], maximum: int
) -> tuple[list[dict], list[dict]]:
    chosen: list[dict] = []
    skipped: list[dict] = []
    used: set[str] = set()
    for cand in candidates:
        if cand["issue"] not in open_numbers:
            continue
        files = set(cand["files"])
        if files & used or len(chosen) >= maximum:
            skipped.append(cand)
            continue
        used |= files
        chosen.append(cand)
    return chosen, skipped


# {
#   責務: [main: 候補を選び、並列作業の plan に渡せる JSON を出す]
#   処理: [
#     1: 引数（下限・上限・JSONのみ）を読む
#     2: 開いているIssueと候補表から単位を選ぶ
#     3: JSONまたは要約を出し、下限に届かなければ終了コード2を返す
#   ]
#   引数: [argv: CLI引数。Noneならsys.argv]
#   戻り値: [0（下限以上）、2（下限に届かない）、1（Issueの取得に失敗）]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--min", type=int, default=8)
    parser.add_argument("--max", type=int, default=12)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        open_numbers = open_issue_numbers()
    except RuntimeError as err:
        print(f"Issue の取得に失敗: {err}", file=sys.stderr)
        return 1
    candidates = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    chosen, skipped = select(candidates, open_numbers, args.max)
    units = [
        {"id": f"i{c['issue']}", "title": c["title"], "files": c["files"], "check": c["check"]}
        for c in chosen
    ]
    if args.json:
        print(json.dumps(units, ensure_ascii=False, indent=2))
    else:
        print(f"選んだ単位: {len(chosen)}件（下限 {args.min}、上限 {args.max}）")
        for c in skipped:
            print(f"  外した（ファイル重なり）: #{c['issue']} {c['title']}")
    if len(chosen) < args.min:
        print(
            f"不足 {args.min - len(chosen)} 件。候補表に追記するか、設計・Issue起票の単位を足す。"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
