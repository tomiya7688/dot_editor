# サブエージェントのモデル配分（dot_editor）

> 状態: 確定 / 最終確認日 2026-12-13 / 関連: [作業別の案内](README.md)、[担当別ワークフロー](../../doc/ワークフロー/ワークフロー.md)、[ハーネス整備](../ENGINEERING.md)

このプロジェクトでサブエージェントを起動するときの、モデルの選び方です。dot_editor は `model-tiers.json` の tier に登録されていないため、既定の **standard** を使います。

## 配分（standard）

| tier | 配分 | 意味 |
| --- | --- | --- |
| standard | haiku 80 / sonnet 18 / opus 2 | 通常の実装・レビュー・調査は haiku、複雑な設計や判断は sonnet、特に専門的・特に複雑な設計だけ opus |

## 起動するエージェントの選び方

| 作業 | 起動するエージェント | モデル |
| --- | --- | --- |
| 通常の実装・修正・テスト追加・調査・レビュー | `implementer` | haiku |
| 複雑な設計や判断を伴う実装（複数ファイルの設計、不具合の原因調査を含む修正） | `implementer-sonnet` | sonnet |
| 特に専門的・特に複雑な設計（構成や境界の判断） | `implementer-opus` | opus |

- 最初は haiku で始めます。**haiku で2回失敗した作業だけ**、1段上げます（sonnet、次に opus）。
- 起動のたびに、使ったモデルと作業内容を完了報告に書きます。
- 調査や読み取りだけで数回の操作で済む作業は、サブエージェントを起動せず主担当が直接行います。

## 根拠

- 配分の正本は、[ユーザーの共通指示](../../doc/ワークフロー/ワークフロー.md)（実装はサブエージェントに任せ、通常は haiku、高度な作業だけ sonnet や opus）と、`E:/projects/small_projects/cloud-sync/model-tiers.json` の tier 定義です。
- 本ファイルは、dot_editor で standard を使うことを明記するためのものです。tier の数値を変えるときは、上の共通指示と tier 定義を先に確認してください。
