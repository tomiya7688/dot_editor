# Issue選定の判断を、同じ入力から毎回同じ結果になるように機械的に行うスクリプト。
# 規則の正本は doc/ワークフロー/Issue選定.md。読み取り専用で、Issueを変更しない。
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "doc" / "ワークフロー" / "Issue選定設定.json"
PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "P4": 4}


# {
#   責務: [gh_json: gh CLIで読み取り専用の情報をJSONとして得る]
#   処理: [gh の引数を渡し、標準出力のJSONを解析する]
#   引数: [args: gh に渡す引数の列]
#   戻り値: [解析済みのJSON]
# }
def gh_json(args: list[str]):
    # Windowsの既定の文字コードではなく、GitHubの応答と同じUTF-8で読む
    result = subprocess.run(
        ["gh", *args], capture_output=True, encoding="utf-8", errors="replace", check=False
    )
    if result.returncode != 0:
        # 失敗の理由を表示して止める。再試行はしない(GitHubの一時的な失敗は利用者が再実行する)
        sys.exit(
            f"gh の実行に失敗しました（終了コード {result.returncode}）: {result.stderr.strip()}"
        )
    return json.loads(result.stdout)


# {
#   責務: [priority_of: Issueの優先度を、タイトルの [P0] などか本文の優先度の行から得る]
#   処理: [タイトルのP記号を優先し、なければ本文の「優先度」節の最初の行を見る。どちらもなければ9]
#   引数: [issue: タイトルと本文を持つ辞書]
#   戻り値: [0〜4の優先度。判定できなければ9]
# }
def priority_of(issue: dict) -> int:
    match = re.search(r"\[(P[0-4])\]", issue["title"])
    if match:
        return PRIORITY_ORDER[match.group(1)]
    body = issue.get("body") or ""
    section = re.search(r"### 優先度\s*\n\s*(P[0-4])", body)
    if section:
        return PRIORITY_ORDER[section.group(1)]
    return 9


# {
#   責務: [dependencies_of: 本文の「依存:」の行か「## 依存」節の一覧からIssue番号を取り出す]
#   処理: [「依存: なし」は空、「依存: #N」の番号を全部集める。「## 依存」節があれば、次の「#」見出しまでの一覧項目（「- #N」）の番号も加える。どちらもなければ空]
#   引数: [body: Issue本文の文字列]
#   戻り値: [依存するIssue番号の昇順かつ重複なしの列]
# }
def dependencies_of(body: str) -> list[int]:
    numbers: set[int] = set()
    line = re.search(r"依存[:：]\s*(.+)", body)
    if line and not line.group(1).strip().startswith("なし"):
        numbers.update(int(n) for n in re.findall(r"#(\d+)", line.group(1)))
    # 「## 依存」見出しの節を、次の「#」で始まる行の手前まで読む
    # 空白は改行を含まない[ \t]で書き、見出し行の終わりを確実に止める
    section = re.search(r"^##[ \t]*依存[ \t]*$", body, re.MULTILINE)
    if section:
        for item in body[section.end() :].splitlines()[1:]:
            if item.startswith("#"):
                break
            if item.strip().startswith("-"):
                numbers.update(int(n) for n in re.findall(r"#(\d+)", item))
    return sorted(numbers)


# {
#   責務: [select: 規則の順に候補を並べ、次に選ぶIssueと除外理由を決める]
#   処理: [開いているIssueを、所有者判断の除外、依存の未完了による除外、の順に判定する。残りを優先度、依存の少なさ、Issue番号の若さの順に並べる]
#   引数: [issues: 開いているIssueの列, closed: 閉じたIssueの番号の集合, owner_blocked: 所有者判断が必要なIssue番号と理由]
#   戻り値: [(選んだIssueまたはNone, 候補の列, 除外の列)]
# }
def select(issues: list[dict], closed: set[int], owner_blocked: dict[str, str]):
    eligible, skipped = [], []
    for issue in issues:
        number = issue["number"]
        if str(number) in owner_blocked:
            skipped.append((number, "所有者判断: " + owner_blocked[str(number)]))
            continue
        open_deps = [d for d in dependencies_of(issue.get("body") or "") if d not in closed]
        if open_deps:
            skipped.append((number, "依存が未完了: " + ", ".join(f"#{d}" for d in open_deps)))
            continue
        # 依存の数は並べ替えに使わない。ここまで残ったIssueは未完了の依存を持たず、完了済みの依存の数で順位を変えるのは規則の意図に合わないため
        key = (priority_of(issue), number)
        eligible.append((key, issue))
    eligible.sort(key=lambda item: item[0])
    chosen = eligible[0][1] if eligible else None
    return chosen, [item[1] for item in eligible], skipped


# {
#   責務: [main: 開いているIssueから次の候補を1つ決めて表示する]
#   処理: [gh でIssueを読み、設定を読み、selectで決める。結果を表示する。候補がなければ終了コード1]
#   引数: []
#   戻り値: [選べたら0、候補がなければ1]
# }
def main() -> int:
    # Windowsの既定の文字コードで日本語が崩れないよう、表示をUTF-8に固定する
    sys.stdout.reconfigure(encoding="utf-8")
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    owner_blocked = settings["所有者判断が必要"]
    open_issues = gh_json(
        ["issue", "list", "--state", "open", "--limit", "500", "--json", "number,title,body"]
    )
    closed_issues = gh_json(
        ["issue", "list", "--state", "closed", "--limit", "500", "--json", "number"]
    )
    closed = {issue["number"] for issue in closed_issues}
    chosen, eligible, skipped = select(open_issues, closed, owner_blocked)
    print("候補（規則の順）:")
    for issue in eligible:
        print(f"  #{issue['number']} P{priority_of(issue)} {issue['title']}")
    print("除外:")
    for number, reason in skipped:
        print(f"  #{number} {reason}")
    if chosen is None:
        print("選べるIssueはありません。")
        return 1
    print(f"選択: #{chosen['number']} {chosen['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
