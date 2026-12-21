---
name: dot-editor-cycle
description: dot_editorの1回の作業（選ぶ→設計→実装→評価→マージ→報告）を通しで行う。「次」・Issue対応・機能追加・改良のときに最初に使う。1回の更新量は約5000行を目安にまとめる。
---

# dot_editor：1回の作業を通しで行う

依頼対象: $ARGUMENTS（無ければ `pick_work.py` で選ぶ）。手順の正本は `doc/ワークフロー/1回の作業.md`。**まずそれを読み、段階0〜6の順に進める。** 確認せずに既定値で進め、確認するのは破壊的操作・課金・秘密・保護設定・必須CIの迂回だけ。

## 最短の流れ

1. **開始**: `git fetch origin`、`git status`、開いているPR（`gh api repos/tomiya7688/dot_editor/pulls?state=open`）。前のPRが開いていれば先にそれを片付ける。環境が空なら `.venv`（Python 3.12）と `pip install -e .`、`ruff==0.17.2` を用意する。
2. **選ぶ**: `python scripts/pick_work.py`。合計が約5000行（3500〜6500）になる束を決める。依頼・直前の続きが先。足りなければ次の単位か既存部分の改良を足す。大きすぎる単位は分割して子Issueを起票する。
3. **設計**: 各Issueで `python scripts/task_brief.py 番号`。設計書が無ければ skill `design-doc` と `doc/ワークフロー/設計書.md` で先に書く。実装単位ごとの子Issueと対応表、`docs/design/README.md` の行を揃える。
4. **実装**: 失敗するテスト → 実装 → 通す。単位ごとにコミット。宣言コメントは skill `json-like-comment`。Rustが正本、Pythonは参照実装。
5. **評価**: `1回の作業.md` の「評価の一覧」をすべて実行（`python scripts/work_size.py` で更新量）。コミットしてから `python scripts/preflight.py` を通す。FAILのままpushしない。skill `cloud-review` でレビュー。失敗・未確認を成功扱いしない。
6. **マージ**: 作業の依頼があれば段階5（コミット・push・PR作成・CI確認・マージ）は依頼の一部で、個別の確認は不要（保護設定の変更・必須CIの迂回・強制push・ブランチ削除は含まない）。`python scripts/pr_body.py` で本文を作り、Issue欄に `#番号` と12文字以上の説明を入れる。PRは `gh api` のRESTで作り、CI全ジョブ成功を確認し、HEADのSHA指定でsquashマージ、マージ後にmainのCIまで確認する。拒否・失敗が出たら、まずpreflightとCIのログを読んで原因を直す。同じ操作を言い換えて再試行しない。原因が権限のときだけ短く報告して判断を仰ぐ。
7. **報告**: 結果・未確認・次の候補を1回だけ短く。Issueは完了条件を満たしたときだけ閉じる。

## 守ること

- 依存していない単位（Issueを跨いでも、変更ファイルが重ならず、互いの入力にならないもの）は並列に進める（目安は1回に8単位。各単位の実装はサブエージェントで行い、起動数を報告する）。手順は `doc/ワークフロー/1回の作業.md` の「並列作業」に従う。共有ファイル（`docs/design/README.md`、`docs/README.md`、`docs/agents/model-usage.csv`、`scripts/pick_work_exclude.txt`）は並列に含めず、直列の最後に一度だけ更新する。
- 長い待ちは `run_in_background`。前景の `sleep` は使わない。GitHubは `gh api` のRESTのみ。
- 作業ブランチは `claude/festive-davinci-kzdpsk`。強制pushはしない。古い履歴と食い違ったら `git merge -s ours origin/<そのブランチ>` で取り込む。
- コミットメッセージとPR本文の末尾の署名行は、その時点の指示に従う。個人情報・ローカルの絶対パスを入れない。
- 選べる候補が無いときは、その旨を報告し、新しい設計か調査の起票を先に行う。
