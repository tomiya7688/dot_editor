"""Check the small agent context, shared Claude entrypoint and PR evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_usage  # noqa: E402  使用割合の規則を共有する

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 2400
MAX_LINES = 55
REQUIRED = (
    "AGENTS.md",
    "CLAUDE.md",
    "コーディング規約.md",
    "doc/ワークフロー/ワークフロー.md",
    "docs/agents/README.md",
    "docs/agents/collaboration.md",
    "docs/agents/quality-gates.md",
    "docs/agents/development.md",
    "docs/agents/task-map.md",
    ".github/pull_request_template.md",
)
SECTIONS = ("Issue", "Summary", "Validation", "Risks", "Handoff")
USER_DOCS = (
    "README.md",
    "docs/Command_API.md",
    "docs/CUI_detail_operations.md",
    "docs/Non_destructive_resolution.md",
)
DEVELOPER_ONLY_REFERENCES = re.compile(
    r"AGENTS\.md|CLAUDE\.md|docs/agents/|doc/ワークフロー/|"
    r"コーディング規約\.md|Claude Code|Codex|共同開発|開発ワークフロー",
    re.IGNORECASE,
)
# Issueの参照は `#123`・`owner/repo#123`・`…/issues/123` のどれでもよい。
# `owner/repo#123` は `#` の直前が語の文字なので、`#123` だけの規則では拾えない。
ISSUE_REFERENCE = re.compile(r"(?<!\w)#\d+\b|[\w.-]+/[\w.-]+#\d+\b|/issues/\d+\b")


# {
#   責務: [check_repository: エージェント入口の上限と参照ファイルを検証する]
#   処理: [
#     1: 必須ファイルが存在するか調べる
#     2: AGENTS.mdのサイズとClaude用の単一参照を確認する
#     3: 索引の参照先と利用者向け文書への開発ルール混入を検査する
#   ]
#   引数: [root: 対象リポジトリのルートパス]
#   戻り値: [違反を表すメッセージのリスト]
# }
def check_repository(root: Path) -> list[str]:
    problems = []
    for name in REQUIRED:
        if not (root / name).is_file():
            problems.append(f"missing required file: {name}")
    entry = root / "AGENTS.md"
    if entry.is_file():
        data = entry.read_bytes()
        if len(data) > MAX_BYTES:
            problems.append(f"AGENTS.md exceeds {MAX_BYTES} UTF-8 bytes")
        if len(data.splitlines()) > MAX_LINES:
            problems.append(f"AGENTS.md exceeds {MAX_LINES} lines")
    claude = root / "CLAUDE.md"
    if claude.is_file() and claude.read_text(encoding="utf-8").strip() != "@AGENTS.md":
        problems.append("CLAUDE.md must contain only @AGENTS.md")
    for relative in (
        "AGENTS.md",
        "docs/agents/README.md",
        "docs/agents/task-map.md",
        "docs/agents/development.md",
        "docs/agents/collaboration.md",
        "docs/agents/quality-gates.md",
        "docs/design/README.md",
    ):
        path = root / relative
        if not path.is_file():
            continue
        # References to external websites are informational; local routes are verified.
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("#"):
                continue
            destination = (path.parent / target.split("#", 1)[0]).resolve()
            if not destination.is_relative_to(root.resolve()) or not destination.exists():
                problems.append(f"{relative}: broken/outside local link: {target}")
    for relative in USER_DOCS:
        guide = root / relative
        if not guide.is_file():
            if relative == "README.md":
                problems.append(f"missing user guide: {relative}")
            continue
        for match in DEVELOPER_ONLY_REFERENCES.finditer(guide.read_text(encoding="utf-8")):
            problems.append(
                f"{relative}: developer-only work rule/reference at char {match.start()}: "
                f"{match.group()}"
            )
    problems.extend(check_design_index(root))
    problems.extend(check_implementation_units(root))
    return problems


# {
#   責務: [check_design_index: 設計書がすべて設計書の一覧に載っていることを検査する]
#   処理: [
#     1: docs/designがなければ検査しない
#     2: 一覧のREADME.mdが存在することを確認する
#     3: 一覧以外のmdとjsonが、一覧のリンク先として実在の文書を指していることを確認する
#   ]
#   引数: [root: 対象リポジトリのルートパス]
#   戻り値: [違反を表すメッセージのリスト]
# }
def check_design_index(root: Path) -> list[str]:
    design = root / "docs" / "design"
    if not design.is_dir():
        return []
    index = design / "README.md"
    if not index.is_file():
        return ["missing design index: docs/design/README.md"]
    listing = index.read_text(encoding="utf-8")
    # ファイル名の部分一致では別の語に偶然含まれても通るため、リンク先の実体で照合する。
    linked = {
        (design / target.split("#", 1)[0]).resolve()
        for target in re.findall(r"\[[^\]]+\]\(([^)]+)\)", listing)
        if "://" not in target and not target.startswith("#")
    }
    documents = sorted([*design.glob("*.md"), *design.glob("*.json")])
    # 一覧への追加漏れは、設計書が見つけられず重複や食い違いの原因になる。
    return [
        f"docs/design/README.md does not link {document.name}"
        for document in documents
        if document.name != "README.md" and document.resolve() not in linked
    ]


# {
#   責務: [check_implementation_units: 設計書の実装単位の対応表が子Issueへ1対1で対応していることを検査する]
#   処理: [
#     1: docs/design直下のmdから「実装単位」と「対応Issue番号」の列を持つ表だけを探す
#     2: 各行の対応Issue番号に#Nがあり、未起票が残っていないことを確認する
#     3: 実装単位が2つ以上あるのに、別々のIssueへ対応していない表を拒否する
#   ]
#   引数: [root: 対象リポジトリのルートパス]
#   戻り値: [違反を表すメッセージのリスト]
#   補足: [GitHubへ問い合わせず、文書の表だけを読む。対応表を持たない既存の設計書は検査しない]
# }
def check_implementation_units(root: Path) -> list[str]:
    design = root / "docs" / "design"
    if not design.is_dir():
        return []
    problems = []
    for document in sorted(design.glob("*.md")):
        header = None
        rows: list[list[str]] = []
        # 表の終端（空行や表以外の行）を忘れずに処理するため、末尾へ番兵の空行を足す。
        lines = [*document.read_text(encoding="utf-8").splitlines(), ""]
        for line in lines:
            if line.lstrip().startswith("|"):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if header is None:
                    header = cells
                elif not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells if cell):
                    rows.append(cells)
                continue
            if header is not None and "実装単位" in header and "対応Issue番号" in header:
                column = header.index("対応Issue番号")
                numbers = []
                for cells in rows:
                    found = re.findall(r"#(\d+)", cells[column]) if column < len(cells) else []
                    if not found or "未起票" in cells[column]:
                        problems.append(
                            f"{document.name}: 実装単位に子Issue(#N)が未対応: {cells[0]}"
                        )
                    numbers.append(found[0] if found else None)
                if len(rows) >= 2 and len({n for n in numbers if n}) < len(rows):
                    problems.append(
                        f"{document.name}: 実装単位{len(rows)}件が別々のIssueに対応していない"
                    )
            header, rows = None, []
    return problems


# {
#   責務: [check_pr_body: PR本文の検証記録と引き継ぎ情報を検査する]
#   処理: [
#     1: Markdownの雛形コメントを除いて見出しを検出する
#     2: 必須見出しの欠落、重複、未記入を調べる
#     3: Issue参照と検証結果の記載を確認する
#   ]
#   引数: [body: pull_requestイベントのPR本文]
#   戻り値: [不足項目と違反のメッセージ]
# }
def check_pr_body(body: str) -> list[str]:
    source = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
    headings = list(re.finditer(r"^## ([A-Za-z]+)[ \t]*$", source, flags=re.MULTILINE))
    problems = []
    for section in SECTIONS:
        found = [
            (index, heading)
            for index, heading in enumerate(headings)
            if heading.group(1) == section
        ]
        if len(found) != 1:
            problems.append(f"PR needs exactly one ## {section} section")
            continue
        index, heading = found[0]
        end = headings[index + 1].start() if index + 1 < len(headings) else len(source)
        content = source[heading.end() : end].strip()
        if len(content) < 12 or re.search(
            r"\b(?:TODO|TBD|WIP|PLACEHOLDER)\b|未記入", content, re.IGNORECASE
        ):
            problems.append(f"PR ## {section} needs a concrete report")
        if section == "Issue" and not ISSUE_REFERENCE.search(content):
            problems.append("PR ## Issue needs a GitHub Issue reference")
        if section == "Validation" and not re.search(
            r"python|cargo|CI|build|pytest|unittest|未実施|not run", content, re.IGNORECASE
        ):
            problems.append("PR ## Validation needs commands/results or not-run explanation")
    return problems


# {
#   責務: [main: 共有ルールと必要なPR証跡をコマンド行から検査する]
#   処理: [
#     1: PRイベントの任意パスを読み取る
#     2: 共有ファイルとPR本文の問題を収集する
#     3: 違反理由を表示して終了コードを返す
#   ]
#   引数: [argv: CLI引数、Noneならsys.argvを使用する]
#   戻り値: [正常0、違反1の終了コード]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr-event", type=Path)
    parser.add_argument(
        "--ledger-base",
        help="比較する基準の参照（例: origin/main）。指定時は使用記録の変更を検査する",
    )
    args = parser.parse_args(argv)
    problems = check_repository(ROOT)
    if args.ledger_base:
        head = agent_usage.load_rows(agent_usage.LEDGER)
        base = agent_usage.ledger_at_ref(args.ledger_base)
        problems.extend(agent_usage.check_ledger(head, base))
    if args.pr_event is not None:
        try:
            event = json.loads(args.pr_event.read_text(encoding="utf-8"))
            body = event["pull_request"].get("body") or ""
            problems.extend(check_pr_body(body))
        except (OSError, ValueError, KeyError, TypeError) as error:
            problems.append(f"cannot parse PR event: {error}")
    for problem in problems:
        print(f"[agent-policy] {problem}")
    if problems:
        return 1
    print("[agent-policy] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
