"""オープンなPRのCIを確認し、全件成功したものだけsquashでmainへマージする。

責務: 「CI確認→全件成功ならマージ→残りを報告」を毎回同じ手順で行う。
処理: オープンPRごとに head の pull_request 実行の全 job を見る。
      macOS release の cancelled は重複実行として無視する。
      1件でも失敗・実行中・待機中があればマージせず理由を出す。
引数: --dry-run を付けるとマージしない（確認だけ）。
戻り値: 終了コード 0（正常終了）。マージ・判定の結果は標準出力に出す。
副作用: --dry-run 無しの時は gh api で PR をマージする。
エラー: gh api の失敗は標準エラーに出し、そのPRは保留扱いにする。
補足: CI の完了は待たない。待機中のPRは次回の実行で判定する。
"""

import json
import subprocess
import sys

REPO = "tomiya7688/dot_editor"
IGNORED_JOBS = {"Rust release (macos-arm64)"}


def gh_json(path: str) -> object:
    """gh api で REST を叩き、JSON を返す。

    引数: path は REST のパス。
    戻り値: 解析済みの JSON。
    エラー: 呼び出し失敗時は RuntimeError。
    """
    out = subprocess.run(
        ["gh", "api", path], capture_output=True, text=True, check=False
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or f"gh api failed: {path}")
    return json.loads(out.stdout)


def open_prs() -> list[dict]:
    """オープンなPRの一覧を返す。

    戻り値: PR の辞書のリスト（number, title, head.sha を含む）。
    """
    return gh_json(f"repos/{REPO}/pulls?state=open&per_page=100")


def pr_problems(sha: str) -> list[str]:
    """head SHA の pull_request 実行の全 job を見て、問題の一覧を返す。

    引数: sha は PR の head コミットの SHA。
    戻り値: 問題の説明の一覧。空なら全件成功。
    補足: 実行が無い時も問題とする（CI が起動していない）。
    """
    runs = gh_json(
        f"repos/{REPO}/actions/runs?head_sha={sha}&event=pull_request&per_page=1"
    )["workflow_runs"]
    if not runs:
        return ["CI の実行が無い"]
    jobs = gh_json(f"repos/{REPO}/actions/runs/{runs[0]['id']}/jobs?per_page=100")["jobs"]
    problems = []
    for job in jobs:
        if job["name"] in IGNORED_JOBS:
            continue
        conclusion = job.get("conclusion")
        if conclusion != "success" and conclusion != "skipped":
            problems.append(f"{job['name']}:{conclusion or job['status']}")
    return problems


def merge(pr: dict) -> None:
    """PR を squash でマージする。

    引数: pr は PR の辞書。
    エラー: gh api の失敗は RuntimeError。
    """
    subprocess.run(
        [
            "gh", "api", "-X", "PUT", f"repos/{REPO}/pulls/{pr['number']}/merge",
            "-f", "merge_method=squash", "-f", f"sha={pr['head']['sha']}",
            "-f", f"commit_title={pr['title']} (#{pr['number']})",
        ],
        check=True, capture_output=True, text=True,
    )


def main() -> int:
    """オープンなPRを順に判定し、全件成功のものだけマージする。

    戻り値: 0。
    """
    dry_run = "--dry-run" in sys.argv
    for pr in open_prs():
        try:
            problems = pr_problems(pr["head"]["sha"])
        except RuntimeError as err:
            print(f"#{pr['number']} 保留: {err}")
            continue
        if problems:
            print(f"#{pr['number']} 未マージ: {', '.join(problems)}")
            continue
        if dry_run:
            print(f"#{pr['number']} 全件成功（dry-run のためマージしない）")
            continue
        merge(pr)
        print(f"#{pr['number']} マージした")
    return 0


if __name__ == "__main__":
    sys.exit(main())
