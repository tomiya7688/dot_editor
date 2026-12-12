"""1回の作業の更新量（追加+削除の行数）を測り、目安（約5000行）に対する過不足を報告する。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = 5000
MINIMUM = 3500
MAXIMUM = 6500
# 生成物・ロックファイル・バイナリは更新量に数えない。
EXCLUDED_SUFFIXES = (".lock", ".png", ".ico", ".zip", ".lock.json")
EXCLUDED_NAMES = ("Cargo.lock", "package-lock.json")


# {
#   責務: [is_excluded: 更新量に数えないパスかを返す]
#   処理: [1: 拡張子と名前を除外一覧と照合する]
#   引数: [path: リポジトリ相対のパス]
#   戻り値: [数えないならTrue]
# }
def is_excluded(path: str) -> bool:
    return path.endswith(EXCLUDED_SUFFIXES) or path.rsplit("/", 1)[-1] in EXCLUDED_NAMES


# {
#   責務: [parse_numstat: git diff --numstat の出力を(追加, 削除, パス)の列にする]
#   処理: [1: 行をタブで分け、バイナリ（-）と除外パスを捨てる]
#   引数: [text: numstatの出力]
#   戻り値: [(追加行数, 削除行数, パス)のリスト]
# }
def parse_numstat(text: str) -> list[tuple[int, int, str]]:
    rows = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 3 or not (parts[0].isdigit() and parts[1].isdigit()):
            continue
        if not is_excluded(parts[2]):
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    return rows


# {
#   責務: [classify: 更新量の合計を目安の帯に分類する]
#   処理: [1: 下限未満は不足、上限超過は超過、それ以外は適量とする]
#   引数: [total: 追加+削除の合計, minimum: 下限, maximum: 上限]
#   戻り値: [under / ok / over のいずれか]
# }
def classify(total: int, minimum: int = MINIMUM, maximum: int = MAXIMUM) -> str:
    if total < minimum:
        return "under"
    return "over" if total > maximum else "ok"


# {
#   責務: [git: リポジトリでgitを実行して標準出力を返す]
#   処理: [1: 失敗したら標準エラーを添えて例外にする]
#   引数: [arguments: gitの引数]
#   戻り値: [標準出力の文字列]
# }
def git(arguments: list[str]) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or "git failed")
    return done.stdout


# {
#   責務: [measure: 基準から作業ツリーまでの更新量を測る]
#   処理: [
#     1: 追跡ファイルの差分（コミット済み+未コミット）をnumstatで数える,
#     2: 未追跡ファイルは全行を追加として数える
#   ]
#   引数: [base: 比較元のリビジョン]
#   戻り値: [(追加, 削除, パス)のリスト]
# }
def measure(base: str) -> list[tuple[int, int, str]]:
    rows = parse_numstat(git(["diff", "--numstat", base]))
    for path in git(["ls-files", "-o", "--exclude-standard"]).splitlines():
        target = ROOT / path
        if is_excluded(path) or not target.is_file():
            continue
        try:
            rows.append((len(target.read_text(encoding="utf-8").splitlines()), 0, path))
        except UnicodeDecodeError:
            continue
    return rows


# {
#   責務: [main: 引数を読み、更新量と判定を表示する]
#   処理: [1: 測定する, 2: 合計と判定と大きいファイル上位を出す]
#   引数: [argv: コマンドライン引数]
#   戻り値: [終了コード。--strict で上限超過のときだけ1]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--min", type=int, default=MINIMUM, dest="minimum")
    parser.add_argument("--max", type=int, default=MAXIMUM, dest="maximum")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    rows = measure(args.base)
    total = sum(added + removed for added, removed, _ in rows)
    verdict = classify(total, args.minimum, args.maximum)
    if args.json:
        print(json.dumps({"total": total, "target": TARGET, "verdict": verdict}))
    else:
        labels = {
            "under": "目安より少ない（次の単位を足せる）",
            "ok": "適量",
            "over": "多すぎる（分割する）",
        }
        print(
            f"更新量 {total} 行 / 目安 {TARGET} 行（帯 {args.minimum}〜{args.maximum}）: {labels[verdict]}"
        )
        for added, removed, path in sorted(rows, key=lambda r: -(r[0] + r[1]))[:5]:
            print(f"  +{added} -{removed} {path}")
    return 1 if args.strict and verdict == "over" else 0


if __name__ == "__main__":
    sys.exit(main())
