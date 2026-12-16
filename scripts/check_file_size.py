#!/usr/bin/env python3
# {
#   責務: [check_file_size: 追跡中の文書とコードの行数が上限を超えていないか検査し、肥大化の再発を防ぐ]
#   処理: [
#     1: 追跡中の対象ファイル（コード・文書）の行数を数える
#     2: 既定の上限（コード800行、文書400行）と、基準ファイルの許容行数を比べる
#     3: 超えたファイルと、基準より増えたファイルを表示し、あれば終了コード1で終わる
#   ]
#   引数: [--update: 基準ファイルを現在の行数で書き換える（超えているものを減らした後だけ使う）]
#   戻り値: [終了コード。0は合格、1は超過あり]
#   補足: [既存で上限を超えているファイルは、基準の許容行数までは残す。分割で減らしたら基準も下げる]
# }
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "scripts" / "file_size_baseline.json"
CODE_LIMIT = 800
DOC_LIMIT = 400
CODE_SUFFIXES = {".py", ".rs"}
DOC_SUFFIXES = {".md"}
# 生成物・データは対象外（行数に意味がない）
SKIP_NAMES = {"Cargo.lock"}
SKIP_PARTS = ("tests/fixtures/",)


# {
#   責務: [tracked_files: 追跡中のファイルのパスを返す]
#   処理: [git ls-files の結果から、対象外を除く]
#   引数: []
#   戻り値: [相対パスの一覧]
# }
def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [line for line in out.splitlines() if line]


# {
#   責務: [limit_for: ファイルごとの上限行数を返す]
#   処理: [拡張子で、コードか文書かを分けて上限を返す。対象外は None]
#   引数: [path: 相対パス]
#   戻り値: [上限行数。対象外は None]
# }
def limit_for(path: str) -> int | None:
    if Path(path).name in SKIP_NAMES or path.startswith(SKIP_PARTS):
        return None
    suffix = Path(path).suffix
    if suffix in CODE_SUFFIXES:
        return CODE_LIMIT
    if suffix in DOC_SUFFIXES:
        return DOC_LIMIT
    return None


# {
#   責務: [line_count: ファイルの行数を数える]
#   処理: [バイト列の改行数を数え、末尾に改行がなければ1行足す]
#   引数: [path: 相対パス]
#   戻り値: [行数]
# }
def line_count(path: str) -> int:
    data = (ROOT / path).read_bytes()
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


# {
#   責務: [load_baseline: 基準ファイルの許容行数を読む]
#   処理: [存在しなければ空の辞書を返す]
#   引数: []
#   戻り値: [パス→許容行数の辞書]
# }
def load_baseline() -> dict[str, int]:
    if not BASELINE.exists():
        return {}
    return json.loads(BASELINE.read_text(encoding="utf-8"))


# {
#   責務: [main: 行数の上限を検査する（--update で基準を書き換える）]
#   処理: [
#     1: 対象ファイルの行数を数える
#     2: 上限を超え、かつ基準の許容行数も超えたファイルを失敗にする
#     3: --update の時は、上限を超えるファイルの許容行数を現在の行数にして保存する
#   ]
#   引数: [なし（コマンドライン引数の --update を見る）]
#   戻り値: [終了コード]
# }
def main() -> int:
    update = "--update" in sys.argv
    baseline = load_baseline()
    failures: list[str] = []
    new_baseline: dict[str, int] = {}
    for path in tracked_files():
        limit = limit_for(path)
        if limit is None:
            continue
        lines = line_count(path)
        if lines <= limit:
            continue
        allowed = baseline.get(path)
        new_baseline[path] = lines
        if update or allowed is None:
            if allowed is None and not update:
                failures.append(f"{path}: {lines}行（上限{limit}行。新規に超過）")
            continue
        if lines > allowed:
            failures.append(f"{path}: {lines}行（基準{allowed}行を超えた）")
    if update:
        BASELINE.write_text(
            json.dumps(new_baseline, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"基準を書き換えました: {len(new_baseline)}件")
        return 0
    if failures:
        print("ファイルサイズの検査: 失敗")
        for line in failures:
            print(f"  {line}")
        print(
            "分割して上限内にするか、基準を下げてください（scripts/check_file_size.py --update）。"
        )
        return 1
    print(f"ファイルサイズの検査: 成功（基準つきの超過 {len(new_baseline)}件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
