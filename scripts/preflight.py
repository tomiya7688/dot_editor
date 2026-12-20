"""Run the same checks as CI before pushing committed changes."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OK, FAIL, SKIP = "OK", "FAIL", "SKIP"


# {
#   責務: [python_command: 使うPython実行ファイルを選ぶ]
#   処理: [1: .venv/bin/pythonがあれば優先する, 2: 無ければ現在のPythonを返す]
#   引数: [root: リポジトリルート]
#   戻り値: [Python実行ファイルのパス文字列]
# }
def python_command(root=ROOT):
    venv = root / ".venv" / "bin" / "python"
    return str(venv) if venv.is_file() else sys.executable


# {
#   責務: [run_command: 外部コマンドを実行して成否と末尾の出力を返す]
#   処理: [1: 実行ファイルの有無を確認する, 2: 実行して出力の最後の数行を残す]
#   引数: [args: コマンドと引数の一覧, cwd: 実行ディレクトリ]
#   戻り値: [(成功か, 失敗時の要点文字列)。コマンドが無い場合も失敗]
# }
def run_command(args, cwd=ROOT):
    if shutil.which(args[0]) is None and not Path(args[0]).is_file():
        return False, f"コマンドが見つかりません: {args[0]}"
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace")
    if done.returncode == 0:
        return True, ""
    lines = (done.stdout + done.stderr).strip().splitlines()
    return False, "\n".join(lines[-8:]) or f"終了コード {done.returncode}"


# {
#   責務: [run_all: 複数コマンドを順に実行し、最初の失敗で止める]
#   処理: [1: 各コマンドを実行する, 2: 失敗したらその要点を返す]
#   引数: [commands: (引数一覧, cwd)の一覧]
#   戻り値: [(成功か, 失敗時の要点)]
# }
def run_all(commands):
    for args, cwd in commands:
        ok, detail = run_command(args, cwd)
        if not ok:
            return False, f"{' '.join(args)}\n{detail}"
    return True, ""


# {
#   責務: [parse_py_modules: pyproject.tomlのpy-modules一覧を読む]
#   処理: [1: tomllibが使えれば解析する, 2: 無ければ正規表現で行を読む]
#   引数: [text: pyproject.tomlの本文]
#   戻り値: [モジュール名の集合]
# }
def parse_py_modules(text):
    try:
        import tomllib
    except ModuleNotFoundError:
        match = re.search(r"^py-modules\s*=\s*\[(.*?)\]", text, re.S | re.M)
        return set(re.findall(r"[\"']([^\"']+)[\"']", match.group(1))) if match else set()
    data = tomllib.loads(text)
    return set(data.get("tool", {}).get("setuptools", {}).get("py-modules", []))


# {
#   責務: [missing_py_modules: src直下のモジュールでpy-modulesに無いものを求める]
#   処理: [1: 先頭が_のファイルを除いてsrc直下の*.pyを集める, 2: 一覧との差を取る]
#   引数: [root: リポジトリルート（pyproject.tomlとsrcを持つ）]
#   戻り値: [足りないモジュール名の昇順リスト]
# }
def missing_py_modules(root=ROOT):
    declared = parse_py_modules((root / "pyproject.toml").read_text(encoding="utf-8"))
    actual = {p.stem for p in (root / "src").glob("*.py") if not p.name.startswith("_")}
    return sorted(actual - declared)


# {
#   責務: [format_check_result: 未コミット変更の有無から整形検査の可否を判定する]
#   処理: [1: 未コミット変更があれば警告つきで失敗にする, 2: 無ければ検査を実行してよいと返す]
#   引数: [status_output: git status --porcelainの出力]
#   戻り値: [失敗理由の文字列。検査を続けてよいときはNone]
# }
def format_check_result(status_output):
    if status_output.strip():
        return "未コミットの変更があります。整形検査はコミット済みの変更だけを見るので、コミットしてから実行してください"
    return None


# {
#   責務: [changed_files: 基準からHEADまでの変更ファイルを列挙する]
#   処理: [1: git diff --name-onlyを実行する]
#   引数: [base: 比較元のref]
#   戻り値: [相対パスのリスト。git失敗時は例外]
# }
def changed_files(base):
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line for line in out.splitlines() if line]


# {
#   責務: [check_declarations: 宣言コメント検査を実行する]
#   処理: [1: 全体検査を実行する, 2: 差分検査を実行する]
#   引数: [py: Python実行ファイル, base: 比較元]
#   戻り値: [(状態, 要点)]
# }
def check_declarations(py, base):
    script = "scripts/check_declaration_comments.py"
    ok, detail = run_all([([py, script], ROOT), ([py, script, "--changed-base", base], ROOT)])
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_format: Pythonの整形検査を実行する]
#   処理: [1: 未コミット変更を確認する, 2: format_python.pyを実行する]
#   引数: [py: Python実行ファイル, base: 比較元]
#   戻り値: [(状態, 要点)]
# }
def check_format(py, base):
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True
    ).stdout
    reason = format_check_result(status)
    if reason:
        return FAIL, reason
    ok, detail = run_command([py, "scripts/format_python.py", "--check", "--base", base])
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_unittest: Python単体テストを実行する]
#   処理: [1: xvfb-runがあれば使い、無ければ使わない旨を表示する]
#   引数: [py: Python実行ファイル]
#   戻り値: [(状態, 要点)]
# }
def check_unittest(py):
    cmd = [py, "-m", "unittest", "discover", "-s", "tests"]
    if shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    else:
        print("  (xvfb-run が無いので仮想画面なしで実行します)")
    ok, detail = run_command(cmd)
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_file_size: 文書とコードの行数の上限を検査する]
#   処理: [1: scripts/check_file_size.py を実行し、結果を返す]
#   引数: [py: 実行するPython]
#   戻り値: [(状態, 要点)]
# }
def check_file_size(py):
    ok, detail = run_command([py, "scripts/check_file_size.py"])
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_evaluate: CIのevaluateジョブと同じ評価スクリプトを実行する]
#   処理: [1: scripts/evaluate.py を実行し、失敗を要点つきで返す]
#   引数: [py: 実行するPython]
#   戻り値: [(状態, 要点)]
#   補足: [単体テストだけでは通るがCIの評価で落ちる不具合を、push前に見つけるため]
# }
def check_evaluate(py):
    cmd = [py, "scripts/evaluate.py"]
    if shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a"] + cmd
    ok, detail = run_command(cmd)
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_packaging: py-modulesの不足を検査する]
#   処理: [1: 不足モジュールを求める, 2: あれば失敗にする]
#   引数: [なし]
#   戻り値: [(状態, 要点)]
# }
def check_packaging():
    missing = missing_py_modules()
    if missing:
        return FAIL, "pyproject.tomlのpy-modulesに足りない: " + ", ".join(missing)
    return OK, ""


# {
#   責務: [check_policy: Agent policyの検査を実行する]
#   処理: [1: ポリシー検査を実行する, 2: ポリシーのテストを実行する]
#   引数: [py: Python実行ファイル]
#   戻り値: [(状態, 要点)]
# }
def check_policy(py):
    ok, detail = run_all(
        [
            ([py, "scripts/check_agent_policy.py", "--ledger-base", "origin/main"], ROOT),
            ([py, "-m", "unittest", "discover", "-s", "tests", "-p", "test_agent_policy.py"], ROOT),
        ]
    )
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [split_doc_warnings: check_docsの出力を変更ファイルに関係する行と無関係な行に分ける]
#   処理: [1: 「警告:」「エラー:」で始まる行を拾う, 2: 行頭のパス(docs基準)をdocs/付きにして変更ファイルと照合する, 3: パスを持たない全体の行は無関係に回す]
#   引数: [output: check_docs.pyの標準出力, changed: 変更ファイルの相対パス一覧]
#   戻り値: [(関係ある行のリスト, 関係ない行のリスト)]
# }
def split_doc_warnings(output, changed):
    changed_set = set(changed)
    related, unrelated = [], []
    for line in output.splitlines():
        match = re.match(r"^(?:警告|エラー):\s*(.*)$", line)
        if not match:
            continue
        body = match.group(1)
        head = body.split(": ", 1)[0] if ": " in body else ""
        if head.endswith(".md") and "docs/" + head in changed_set:
            related.append(line)
        else:
            unrelated.append(line)
    return related, unrelated


# {
#   責務: [docs_warning_result: 文書検査の警告から合否と要約を決める]
#   処理: [1: 警告を関係ありとなしに分ける, 2: 関係ありがあれば失敗にして一覧を出す, 3: 無関係は件数だけ添える]
#   引数: [output: check_docs.pyの標準出力, changed: 変更ファイルの相対パス一覧]
#   戻り値: [(成功か, 要点文字列)]
# }
def docs_warning_result(output, changed):
    related, unrelated = split_doc_warnings(output, changed)
    note = f"警告（既存・今回の変更とは無関係）: {len(unrelated)}件"
    if related:
        return False, "\n".join(related) + "\n" + note
    return True, note if unrelated else ""


# {
#   責務: [check_docs: 変更された文書のリンクと、変更文書に関係する文書警告を検査する]
#   処理: [1: 変更されたdocs配下のMarkdownのリンクを検査する, 2: check_docsを実行し関係する警告だけ失敗にする]
#   引数: [py: Python実行ファイル, changed: 変更ファイル一覧]
#   戻り値: [(状態, 要点)]
# }
def check_docs(py, changed):
    docs = [
        f for f in changed if f.startswith("docs/") and f.endswith(".md") and (ROOT / f).is_file()
    ]
    has_check = (ROOT / "tools" / "check_docs.py").is_file()
    if not docs and not has_check:
        return SKIP, "対象なし"
    if docs:
        ok, detail = run_command([py, "tools/check_links.py", *docs])
        if not ok:
            return FAIL, detail
    if not has_check:
        return OK, ""
    done = subprocess.run(
        [py, "tools/check_docs.py", "docs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        errors="replace",
    )
    ok, detail = docs_warning_result(done.stdout, changed)
    return (OK, detail) if ok else (FAIL, detail)


# {
#   責務: [check_rust: Rustの整形・clippy・テストを実行する]
#   処理: [1: rust/に変更が無ければスキップする, 2: cargoの3検査を順に実行する]
#   引数: [changed: 変更ファイル一覧]
#   戻り値: [(状態, 要点)]
# }
def check_rust(changed):
    if not any(f.startswith("rust/") for f in changed):
        return SKIP, "rust/に変更なし"
    rust = ROOT / "rust"
    ok, detail = run_all(
        [
            (["cargo", "fmt", "--all", "--", "--check"], rust),
            (
                [
                    "cargo",
                    "clippy",
                    "--workspace",
                    "--all-targets",
                    "--all-features",
                    "--",
                    "-D",
                    "warnings",
                ],
                rust,
            ),
            (["cargo", "test", "--workspace"], rust),
        ]
    )
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [check_compat: RustとPythonのCLI・JSON互換を検査する]
#   処理: [1: rust/に変更が無ければスキップする, 2: 互換スクリプトを実行する]
#   引数: [py: Python実行ファイル, changed: 変更ファイル一覧]
#   戻り値: [(状態, 要点)]
# }
def check_compat(py, changed):
    if not any(f.startswith("rust/") for f in changed):
        return SKIP, "rust/に変更なし"
    ok, detail = run_all(
        [
            ([py, "scripts/test_rust_cli_compat.py"], ROOT),
            ([py, "scripts/test_rust_json_compat.py"], ROOT),
            ([py, "scripts/test_rust_import_compat.py"], ROOT),
        ]
    )
    return (OK, "") if ok else (FAIL, detail)


# {
#   責務: [main: 全検査を順に実行して要約を表示する]
#   処理: [1: 引数を読む, 2: 検査を順に実行して結果を出す, 3: 要約を表示する]
#   引数: [argv: コマンドライン引数。省略時はsys.argv]
#   戻り値: [全て成功かSKIPなら0、1つでもFAILなら1]
#   副作用: [標準出力に結果を書く]
# }
def main(argv=None):
    parser = argparse.ArgumentParser(description="pushの前にCIと同じ検査を一括で実行します。")
    parser.add_argument("--base", default="origin/main", help="比較元のref（既定: origin/main）")
    args = parser.parse_args(argv)
    py = python_command()
    try:
        changed = changed_files(args.base)
    except (subprocess.CalledProcessError, OSError) as error:
        print(f"基準 {args.base} との差分を取得できません: {error}")
        return 1
    checks = [
        ("宣言コメント", lambda: check_declarations(py, args.base)),
        ("整形(Python)", lambda: check_format(py, args.base)),
        ("Python単体テスト", lambda: check_unittest(py)),
        ("評価スクリプト", lambda: check_evaluate(py)),
        ("ファイルサイズ", lambda: check_file_size(py)),
        ("パッケージ定義", check_packaging),
        ("Agent policy", lambda: check_policy(py)),
        ("文書", lambda: check_docs(py, changed)),
        ("Rust", lambda: check_rust(changed)),
        ("Rust/Python互換", lambda: check_compat(py, changed)),
    ]
    results = []
    for name, run in checks:
        print(f"[実行] {name}", flush=True)
        status, detail = run()
        results.append((name, status))
        print(f"[{status}] {name}")
        if detail:
            print("    " + detail.replace("\n", "\n    "))
    print("\n== 要約 ==")
    for name, status in results:
        print(f"{status:5} {name}")
    failed = [n for n, s in results if s == FAIL]
    print("preflight: " + ("失敗 " + ", ".join(failed) if failed else "成功"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
