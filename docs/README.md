# 設計書・仕様の目次（docs）

> 目的: docs 配下の全文書への入口として、主題ごとの一覧を示す。状態: 有効。最終確認日: 2026-12-17。

ここから読む入口です。作業に合う文書を、下の節から選んで読んでください。Issueから設計書を探す場合は[設計書の一覧](design/README.md)を使います。担当者の作業手順は[担当者の入口](../AGENTS.md)から始めてください。

## 利用者向けの仕様

- [ユーザー操作インターフェース仕様](ユーザー操作インターフェース仕様.md): 人・ゲームエンジン・自動化ツールが使う操作の目標仕様
- [CLI契約](CLI契約.md): Rust版 `pixel-cli` のコマンド・出力・終了値の契約
- [共通 Command API](Command_API.md): GUI・CUI・自動化が共有する `PixelCommandAPI` の操作面
- [CUIの細部操作と読み取り専用検査](CUI_detail_operations.md): 細部の保持・破棄を含むCUI操作と読み取り専用の検査
- [任意解像度と非破壊の保持モデル](Non_destructive_resolution.md): 任意解像度の公開API、細部の保持と破棄の意味
- [セル分割の保持・破棄と回帰検証](Refinement_regressions.md): セル分割の境界と、任意解像度との組み合わせの回帰検証
- [最終成果物と出所の検証](成果物の検証.md): 配布物のSHA-256とattestationによる確認手順と現在の制限
- [起動確認の手順（Windows）](起動確認の手順.md): ダブルクリック1回で窓の起動と基本操作を確かめる手順

## 計画・優先度・構想

- [優先度区分・実装順・Dot Editor AIとの境界](優先度とロードマップ.md): 優先度の意味、本体の実装順、AIとの分離ルール
- [開発予定](開発予定.md): 開発予定の項目と、Rust Coreへの移植などの計画
- [構想メモ（初期構想の履歴）](提案.md): 初期の構想の記録。現行の設計は AI 設計書を正本とする

## 共通ルール

- [共通コーディングルール](コーディングルール.md): コーディングの要点。詳細規約の正本は `コーディング規約.md` とする

## 設計書（design/）

設計書の全体一覧は [設計書の一覧（Issueから設計書へ）](design/README.md) にあります。この節は主題ごとに並べ直したものです。

### CLI・データ

- [Rust CLI 同時更新・保存安全性](design/cli-concurrency.md): revision・ロック・原子的保存の契約（一部実装）
- [Rust CLI 原子的バッチ編集API](design/cli-batch.md): 順序付きの原子的バッチ編集のJSON形式と検証（実装済み）
- [Rust CLI 別名・SKILL.md・リリースバイナリE2E](design/cli-alias-skill-e2e.md): 別名、SKILL.md、E2E検証の設計
- [Rust版CLIのPNG読込](design/cli-import-image.md): `import image` によるPNG読込の設計（実装済み）
- [コマンドカタログ生成・同梱](design/command-reference-delivery.md): コマンド表の生成と配布物への同梱の設計
- [画像形式の対応](design/image-formats.md): 取込・書き出し・作業データ・完成絵形式の対応範囲
- [履歴を参照で持つ設計](design/history-diff.md): 操作ごとの全体複製をやめ、差分で履歴を持つ方式

### 作品サイズ

- [作品サイズを8Kまで広げる設計](design/canvas-size-8k.md): 上限の拡張方針と、メモリ・保存・性能の確認計画
- [8K 作品サイズの計測結果](design/canvas-size-8k-measurements.md): 8Kの基準値・保存・応答の計測結果

### GUI

- [GUI操作性の設計](design/gui-usability.md): 灰色・パレット保存・画素数変更・Altキーによる操作
- [GUIのキーボード操作](design/keyboard-operation.md): メニュー・フォーカス・セルカーソル・Space描画の設計
- [軽量GUIとオフライン操作ヘルプ](design/lightweight-gui.md): 軽量GUIの画面構成、作品とUI状態の分離、ヘルプの契約
- [3実装の機能対等とRust版GUI](design/gui-parity.md): Python・Rust・Godotの機能対等とRust版GUIの段階

### 組み込み・プラットフォーム

- [組み込みライブラリ（C ABI・Python・Unity・Godot）](design/library-embedding.md): Rust Coreを共有ライブラリとして公開する設計
- [Unity版（C# 組み込みパッケージ）](design/unity-version.md): C# で同じ仕様を実装する Unity パッケージの設計（一部実装）
- [ブラウザ版（WebAssembly）](design/web-version.md): Rust版GUIをブラウザで動かす方式と、組み込みライブラリ hyper-dot-wasm の範囲
- [JVM版（Kotlinライブラリ）](design/jvm-version.md): JNIなしで動く作品データ・描画・履歴の部品
- [JavaScript版（npm 組み込みライブラリ）](design/js-version.md): JSだけで動く作品データの読み書き・描画・取り消しの部品。Rust の規則を移し、CLI との遷移の照合で確かめる
- [タブレット・スマホ版](design/mobile-version.md): Android・iOS版の対象OS、作り方、初版の範囲

### 配布・品質・運用

- [Rust正本・Python参照実装・必須CIゲート](design/rust-canonical-and-gates.md): 判断の優先順位と必須ゲートの設計
- [Rust CLIの単体実行ファイル配布（3 OS）](design/release-distribution.md): 配布物の中身、サイズ方針、CIの構成
- [Pythonの信頼ストア更新と成果物の署名・出所](design/supply-chain-security.md): 証明書と依存の扱い、署名・出所の検証
- [mainの保護設定と必須チェックの手順書](design/main-protection-runbook.md): 保護設定の内容と適用手順、テストPR
- [ワンクリック起動確認と確認手順](design/startup-check.md): 起動確認の利用者の流れと結果ファイルの契約

### 検討・評価

- [コード索引ツールGraphifyの導入検討](design/graphify-evaluation.md): 今は導入しないという結論と再検討の条件
- [task-first routerの効果を測る実験計画](design/context-routing-experiment.md): 担当者向けの入口が作業を速くするかを測る計画

## Dot Editor AI（dot-editor-ai/）

将来の独立アプリの設計です。本体の実装とは分けて読んでください。

- [Dot Editor AI 設計書](dot-editor-ai/設計書.md): AIの目的、必須仕様、全体構成、画像非参照の方針
- [ActorとRunnerの実行契約](dot-editor-ai/ActorとRunnerの実行契約.md): Actorの観測・行動スキーマと許可コマンド
- [学習・評価・PoC計画](dot-editor-ai/学習と評価の実験計画.md): 学習方式の比較実験と評価の計画

## エージェントの作業ルール（agents/）

作業の場所と担当の決め方は [作業別の案内](agents/README.md) から読みます。

- [作業別の案内](agents/README.md): 作業ごとに読む文書を選ぶための入口
- [タスクから場所への対応表](agents/task-map.md): 作業内容からソース・テスト・仕様の場所を引く表
- [よく触る場所の案内](agents/hotspots.md): 編集の多い場所と、先に読むべき文書
- [Claude Code × Codex の分担](agents/collaboration.md): 同じ作業を上書きしないための担当と引き継ぎ
- [開発者向け：構成・ビルド・評価](agents/development.md): ソース構成、ビルド、自動評価の手順
- [品質ゲート](agents/quality-gates.md): 必須ゲートの優先順位、自動検査、ローカル確認
- [サブエージェントのモデル配分](agents/subagent-models.md): 作業の大きさに応じたモデルの選び方
