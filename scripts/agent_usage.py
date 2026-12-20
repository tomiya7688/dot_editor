"""Show the subagent model mix from docs/agents/model-usage.csv against the standard targets.

Rows count one launch each. A baseline row whose task or reason has "N件" counts N launches.
Exit code is always 0; a warning is printed when sonnet or opus exceeds its target.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs" / "agents" / "model-usage.csv"
# 目標の配分（％）。正本は docs/agents/subagent-models.md の「配分（standard）」。
TARGETS = {"haiku": 80, "sonnet": 18, "opus": 2}
# 超過を判定する上限（％）。haiku は多いこと自体を問題にしないため含めない。
LIMITS = {"sonnet": 18, "opus": 2}
COUNT = re.compile(r"(\d+)\s*件")


# {
#   責務: [load_rows: 使用記録のCSVを行の辞書として読む]
#   処理: [
#     1: UTF-8のCSVを開き、ヘッダ付きの行を集める
#     2: 読めない場合は空の一覧を返す
#   ]
#   引数: [path: 使用記録CSVのパス]
#   戻り値: [各行を表す辞書のリスト]
# }
def load_rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return [
                {key or "": value or "" for key, value in row.items()}
                for row in csv.DictReader(handle)
            ]
    except (OSError, csv.Error, UnicodeDecodeError):
        return []


# {
#   責務: [launch_count: 1行が表す起動件数を求める]
#   処理: [
#     1: baseline行は task 欄、なければ reason 欄の「N件」を読む
#     2: 上記がない行や通常行は1件とする
#   ]
#   引数: [row: 使用記録の1行]
#   戻り値: [起動件数]
# }
def launch_count(row: dict[str, str]) -> int:
    if row.get("target", "").strip() == "baseline":
        for field in ("task", "reason"):
            match = COUNT.search(row.get(field, ""))
            if match:
                return int(match.group(1))
    return 1


# {
#   責務: [tally_models: モデル別の起動件数を集計する]
#   処理: [
#     1: 各行のmodel欄を小文字にそろえる
#     2: 行の起動件数を加算する
#   ]
#   引数: [rows: 使用記録の行の一覧]
#   戻り値: [モデル名から件数への辞書]
# }
def tally_models(rows: list[dict[str, str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        model = row.get("model", "").strip().lower()
        if not model:
            continue
        counts[model] = counts.get(model, 0) + launch_count(row)
    return counts


# {
#   責務: [over_limits: 上限を超えたモデルを表示用の文で返す]
#   処理: [
#     1: モデルごとの割合を計算する
#     2: LIMITSを超えたモデルを文にする
#   ]
#   引数: [
#     counts: モデル別の件数
#     total: 件数の合計
#   ]
#   戻り値: [超過の説明文のリスト、超過がなければ空]
# }
def over_limits(counts: dict[str, int], total: int) -> list[str]:
    messages = []
    for model, limit in LIMITS.items():
        share = percent(counts.get(model, 0), total)
        if share > limit:
            messages.append(f"超過: {model} {share:.1f}%（目標 {limit}%以下）")
    return messages


# {
#   責務: [percent: 件数の割合を百分率で求める]
#   処理: [
#     1: 合計が0なら0を返す
#     2: 件数を合計で割って100を掛ける
#   ]
#   引数: [
#     part: 対象の件数
#     total: 合計件数
#   ]
#   戻り値: [百分率の数値]
# }
def percent(part: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return part * 100 / total


# {
#   責務: [main: 使用割合を表示し、超過時は次の起動の指針を示す]
#   処理: [
#     1: 使用記録を読み、件数と割合を表示する
#     2: 目標との超過があれば警告と次の起動の指針を表示する
#   ]
#   引数: [なし（既定の台帳を読む）]
#   戻り値: [常に0]
# }
def main() -> int:
    rows = load_rows(LEDGER)
    counts = tally_models(rows)
    total = sum(counts.values())
    print(f"サブエージェント使用割合（{LEDGER.relative_to(ROOT).as_posix()}、計{total}件）")
    if total == 0:
        print("記録がありません。")
        return 0
    for model, target in TARGETS.items():
        count = counts.get(model, 0)
        print(f"  {model:<7} {count:>4}件 {percent(count, total):5.1f}%（目標 {target}%）")
    for model in sorted(set(counts) - set(TARGETS)):
        print(
            f"  {model:<7} {counts[model]:>4}件 {percent(counts[model], total):5.1f}%（目標なし）"
        )
    warnings = over_limits(counts, total)
    if warnings:
        for message in warnings:
            print(message)
        print("次の起動は haiku を使う。sonnet/opus を使うなら理由を reason 欄に書く。")
    else:
        print("目標内です。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# {
#   責務: [ledger_at_ref: 指定した参照（ブランチ等）の使用記録を行の辞書として読む]
#   処理: [
#     1: git show で参照先の CSV を取り出す
#     2: 取り出せなければ空の一覧を返す
#   ]
#   引数: [ref: git の参照名（例: origin/main）]
#   戻り値: [各行を表す辞書のリスト]
# }
def ledger_at_ref(ref: str) -> list[dict[str, str]]:
    result = subprocess.run(
        ["git", "show", f"{ref}:docs/agents/model-usage.csv"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        return []
    return [
        {key or "": value or "" for key, value in row.items()}
        for row in csv.DictReader(io.StringIO(result.stdout))
    ]


# {
#   責務: [non_haiku_launches: haiku 以外の起動件数を求める]
#   処理: [各行の model を見て haiku 以外の起動件数を合計する]
#   引数: [rows: 使用記録の行の一覧]
#   戻り値: [haiku 以外の起動件数]
# }
def non_haiku_launches(rows: list[dict[str, str]]) -> int:
    return sum(
        launch_count(row)
        for row in rows
        if row.get("model", "").strip().lower() not in ("", "haiku")
    )


# {
#   責務: [check_ledger: 使用記録の変更が割合の規則を守るかを検査する]
#   処理: [
#     1: 追加された行のうち haiku 以外は reason が必須にする
#     2: 割合が上限を超えている間は、haiku 以外の起動を増やす変更を拒否する
#     3: 基準が無い場合（参照なし）は、追加行の reason 検査だけを行う
#   ]
#   引数: [
#     head: 変更後の使用記録の行の一覧
#     base: 基準（既定の参照）の使用記録の行の一覧。None なら参照なし
#   ]
#   戻り値: [問題の説明文のリスト、問題がなければ空]
# }
def check_ledger(head: list[dict[str, str]], base: list[dict[str, str]] | None) -> list[str]:
    problems: list[str] = []
    base_len = len(base) if base is not None else len(head)
    for index, row in enumerate(head[base_len:], start=base_len + 1):
        model = row.get("model", "").strip().lower()
        if model not in ("", "haiku") and not row.get("reason", "").strip():
            problems.append(f"使用記録 {index} 行目: {model} は reason 欄が必要です")
    if base is not None and over_limits(tally_models(head), sum(launch_count(r) for r in head)):
        if non_haiku_launches(head) > non_haiku_launches(base):
            problems.append(
                "サブエージェントの割合が上限を超えています。haiku で行い、"
                "sonnet・opus の起動を増やさないでください（docs/agents/model-usage.csv）"
            )
    return problems
