"""PR のマージ前確認を行い、通ったときだけ squash マージする。

責務: PR の head SHA を API から取得し、同じ SHA の pull_request CI が全て success のときだけマージする。SHA を手で指定させない。
引数: pr（PR番号）、--title（コミットタイトル）、--dry-run（確認のみ）。
戻り値: 0=マージまたは確認OK、1=CI未完了・失敗・マージ拒否、2=使い方の誤り。
副作用: --dry-run でない場合、GitHub の PR を squash マージする。
"""

import argparse
import json
import subprocess
import sys

REPO = "tomiya7688/dot_editor"


# {
#   責務: [gh_json: gh api で JSON を取得する]
#   処理: [gh api を実行し、標準出力を JSON として解析する]
#   引数: [path: API パス, extra: 追加の引数]
#   戻り値: [解析済みの JSON の値]
#   エラー: [gh が失敗したら RuntimeError]
# }
def gh_json(path: str, *extra: str) -> object:
    result = subprocess.run(
        ["gh", "api", path, *extra],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


# {
#   責務: [check_ci: 同じ SHA の pull_request CI が全て success かを確認する]
#   処理: [SHA で絞った実行一覧を取り、未完了・失敗・実行なしを不合格にする]
#   引数: [head_sha: PR の先頭コミットの SHA]
#   戻り値: [(合格か, 理由の文字列) の組]
# }
def check_ci(head_sha: str) -> tuple[bool, str]:
    runs = gh_json(f"repos/{REPO}/actions/runs?head_sha={head_sha}&event=pull_request&per_page=20")[
        "workflow_runs"
    ]
    if not runs:
        return False, "pull_request の CI 実行がまだありません（待ちます）"
    pending = [r["name"] for r in runs if r["status"] != "completed"]
    if pending:
        return False, f"CI 未完了: {', '.join(pending)}"
    failed = [f"{r['name']}={r['conclusion']}" for r in runs if r["conclusion"] != "success"]
    if failed:
        return False, f"CI 不合格: {', '.join(failed)}"
    return True, f"CI 全件 success（{len(runs)}件）"


# {
#   責務: [main: 引数を解析し、確認とマージを行う]
#   処理: [PR を取得して CI を判定し、合格で dry-run でなければ squash マージする]
#   引数: [argv: コマンドライン引数の一覧]
#   戻り値: [終了コード（0=成功、1=確認・マージの失敗、2=使い方の誤り）]
# }
def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="CI 確認後に squash マージする")
    parser.add_argument("pr", type=int)
    parser.add_argument("--title", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    try:
        pr = gh_json(f"repos/{REPO}/pulls/{args.pr}")
    except RuntimeError as error:
        print(f"PR #{args.pr} を取得できません: {error}")
        return 1
    if pr["state"] != "open" or pr["merged"]:
        print(f"PR #{args.pr} は開いていません")
        return 1
    head_sha = pr["head"]["sha"]
    ok, reason = check_ci(head_sha)
    print(f"PR #{args.pr} head={head_sha[:7]}: {reason}")
    if not ok:
        return 1
    if args.dry_run:
        print("dry-run: マージしません")
        return 0
    merged = subprocess.run(
        [
            "gh",
            "api",
            "-X",
            "PUT",
            f"repos/{REPO}/pulls/{args.pr}/merge",
            "-f",
            "merge_method=squash",
            "-f",
            f"sha={head_sha}",
            "-f",
            f"commit_title={args.title}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if merged.returncode != 0:
        print(merged.stderr.strip())
        return 1
    print("マージしました")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
