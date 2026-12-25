# 設計書の一覧（Issueから設計書へ）

> 目的: 機能ごとの設計書の目次と索引を示す。最終確認日: 2026-12-18

担当者が「このIssueの設計はどれか」を最初に探すための一覧です。実装の前に、対応する設計書を読んでください。設計書がないIssueは、先に[設計書の書き方](../../doc/ワークフロー/設計書.md)に従って書きます。更新日: 2026-12-12。

## 状態の意味

| 状態 | 意味 |
| --- | --- |
| 実装済み | 設計と実装が一致し、テストがある。文書は現行の挙動を説明する |
| 設計案 | 設計を確定したが、実装していない。文書の冒頭に「未実装」と書く |
| 方針 | 実装ではなく、判断の基準や手順（運用）を定めた文書 |
| 履歴 | 当時の評価記録。実装の優先順位としては使わない |

## 本体（Dot Editor）

| Issue | 内容 | 設計書・仕様 | 状態 |
| --- | --- | --- | --- |
| #34 #39 #40 | Rust正本、Python参照実装、互換検証、必須CIゲート | [Rust正本と必須ゲート](rust-canonical-and-gates.md) | 方針 |
| #35 #36 | Rust Coreの解像度・保持/破棄・レイヤー・JSON・PNG | [非破壊解像度の仕様](../Non_destructive_resolution.md)、[開発予定](../開発予定.md) | 実装済み |
| #31 #37 | シェルCLIの契約とRust実装 | [CLI契約](../CLI契約.md) | 実装済み |
| #32 #33 | 別名、SKILL.md、リリースバイナリのE2E | [別名・SKILL.md・E2E](cli-alias-skill-e2e.md) | 実装済み |
| #38 | 3 OSの単体実行ファイル配布 | [配布の設計](release-distribution.md) | 一部実装（3 OSのビルド・アーカイブ・展開後E2Eまで。署名・公開・サイズ測定は未実装） |
| #63 | 同時編集の保護（revisionと排他保存） | [保存安全性](cli-concurrency.md) | 一部実装（revision・ロック・置換禁止の新規作成・unsafe_path） |
| #148 #152 | Rust版CLIのPNG読込（復号器と`import image`） | [PNG読込](cli-import-image.md) | IM1・IM2 実装済み |
| #64 | 順序付きの原子的バッチ編集 | [バッチAPI](cli-batch.md) | 実装済み（B1〜B5。メモリは未測定） |
| #66 | コマンド表の自動生成と同梱 | [コマンド表の同梱](command-reference-delivery.md)、[スキーマ](catalog-schema-v1.json) | 実装済み（Rust表・Python表・Windows ZIP・wheel/sdist・Rustアーカイブへ同梱。署名後の最終配布物の照合のみ#55待ち） |
| — | 3実装（Python・Rust・Godot）の機能対等、Rust版GUI | [機能対等とRust版GUI](gui-parity.md) | 設計案（Rust版GUIの第1段階は`rust/crates/hyper-dot-gui/`に実装済み） |
| — | GUI操作性（灰色・パレット保存・画素数変更・Altキー） | [GUI操作性](gui-usability.md) | 設計案（実装なし。未決あり） |
| #162 | 画像形式（作業データ・完成絵形式・GIF/JPEG/BMP/WebP） | [画像形式の対応](image-formats.md) | 設計案（HEICは対象外。未決2件） |
| #181 | 作品の大きさの上限を8Kまで広げる（辺8192・総画素数33,177,600、合計メモリ上限） | [作品サイズを8Kまで広げる設計](canvas-size-8k.md) | 設計案（実装なし。未決8件） |
| #181 計測 | 8Kの計測結果（基準値・作業データJSON・1点描画の応答） | [8K計測の結果](canvas-size-8k-measurements.md) | 計測済み |
| #223 | 8Kの1点描画が遅い。履歴の保存を差分方式にし、履歴のメモリ上限を持つ | [履歴を差分で持つ設計](history-diff.md) | 設計案（実装なし。未決あり） |
| #196 | ブラウザ版（Rust Coreの WebAssembly 化と、Rust版GUIのWeb配布） | [ブラウザ版の設計](web-version.md) | 設計案（組み込みライブラリは実装済み） |
| #197 | 組み込みライブラリ（C ABI、Python・Unity・Godot向けの部品） | [組み込みライブラリの設計](library-embedding.md) | C ABIの核は実装済み・部品は設計案 |
| #199 | Unity版（C# 組み込みパッケージ、`unity/`） | [Unity版の設計](unity-version.md) | 一部実装（Unity Editor での確認・配布の整備・パレットは未実装） |
| — | Python版を import して使う組み込みAPI（dot_editor_api） | [Python組み込みライブラリ](python-library.md) | 実装済み |
| #201 | JVM版（Kotlinだけで動く組み込みライブラリ） | [JVM版の設計](jvm-version.md) | 一部実装（`jvm/`。PRESERVE編集・細部からの再描画・セル分割は未対応） |
| #200 | JavaScript版（JSだけで動く npm 組み込みライブラリ、`js/`） | [JavaScript版の設計](js-version.md) | 実装済み |
| #198 | タブレット・スマホ版（Android先行、iOS後。Godot版の書き出しを前提） | [タブレット・スマホ版の設計](mobile-version.md) | 設計案 |
| #198 | モバイル版（Android・Kotlin ネイティブ。Godot 書き出し版は併設可） | [モバイル版（Android）](mobile-android.md) |
| #26 〜 #30 | GUIのキーボード操作 | [キーボード操作](keyboard-operation.md) | 一部実装（#26〜#29は実装済み。#30のWindows実機確認K1〜K10は未実施） |
| #67 | 軽量GUIとオフラインヘルプ | [軽量GUI](lightweight-gui.md)、[画面の操作仕様](../ユーザー操作インターフェース仕様.md) | 一部実装（ヘルプ (H)、保存確認、最近使った作品、固定のボタン列、題名の未保存マーク。画面構成の再編、DPI別の確認は未実装） |
| #75 | GUIのキャンバス入力が起動直後に登録されない | [キーボード操作](keyboard-operation.md)の「現状」 | 修正済み（閉じた） |

## 安全性・運用

| Issue | 内容 | 設計書・手順 | 状態 |
| --- | --- | --- | --- |
| #113 #67 | ワンクリック起動確認と確認手順 | [起動確認の設計](startup-check.md)、[起動確認の手順](../起動確認の手順.md) | 実装済み（実機での実行は未実施） |
| — | コード索引ツールGraphifyの導入検討（見送り） | [導入検討](graphify-evaluation.md) | 判断済み |
| #54 #55 | Pythonの信頼ストア更新、署名と出所の検証 | [供給網の設計](supply-chain-security.md)、[成果物の検証](../成果物の検証.md) | 一部実装済み |
| #46 | mainの保護設定と必須チェック | [保護設定の手順書](main-protection-runbook.md) | 方針（所有者が適用） |
| #51 | 案内の効果を実セッションで測る | [実験計画](context-routing-experiment.md) | 計画のみ |
| #44 | 担当者向けの規約とCI | [担当者向けの案内](../agents/README.md)、[担当別ワークフロー](../../doc/ワークフロー/ワークフロー.md) | 実装済み（閉じた） |

## 将来のアプリ（Dot Editor AI）

| Issue | 内容 | 設計書 | 状態 |
| --- | --- | --- | --- |
| #69 | 画像を見ないコマンド学習型の描画AI | [設計書](../dot-editor-ai/設計書.md)、[ActorとRunnerの実行契約](../dot-editor-ai/ActorとRunnerの実行契約.md)、[学習と評価の実験計画](../dot-editor-ai/学習と評価の実験計画.md)、[優先度とロードマップ](../優先度とロードマップ.md) | 設計案（P4） |

## 実装単位の子Issue（親から子へ辿る）

親Issueは全体の追跡だけに使い、実装は子Issueを1件ずつ（レビュー・テスト・マージが可能な1つの成果）進めます。設計書の「実装の順序・受け入れ条件」の対応表と、この表を同じPRで更新してください。起票時点の状態は2026-11-28にIssue一覧で確認しました。

| 親Issue | 設計書 | 子Issue（実装単位） | 状態 |
| --- | --- | --- | --- |
| #149 | [起動引数](gui-launch-args.md) | #249 Python版、#250 Rust版、#251 README・両版の確認 | 設計案 |
| #67 | [軽量GUI](lightweight-gui.md) | #115 GUI-A、#116 GUI-B、#117 GUI-C、#129 GUI-D、#113 起動確認 | #113・#115・#116・#117・#129は完了 |
| #63 | [保存安全性](cli-concurrency.md) | #118 障害注入検証（C4）、#119 3 OSの実機検証（C5） | #118は大半が完了（残りは保存の段階を指定したkill等、安全な注入手段が要る項目）。#119は未実装 |
| #148 | [PNG読込](cli-import-image.md) | #152 IM1 復号器、#148 IM2 `import image` | 実装済み |
| #69 | [描画AI設計書](../dot-editor-ai/設計書.md) | #120〜#127、#130、#131（P5-01〜P5-10） | 未実装・保留（P4。本体v1の完了前に学習の実装を始めない。別リポジトリへの移管時にURLを対応づける） |

## 履歴

| Issue | 内容 | 扱い |
| --- | --- | --- |
| #1 #42 | 外部評価と進捗確認 | 履歴。実装順は[優先度とロードマップ](../優先度とロードマップ.md)を使う |

## この一覧の保ち方

- 設計書を足したら、この一覧に1行足します（`Agent policy`のチェックが、一覧にない設計書を検出します）。
- 状態が変わったら（設計案→実装済み）、設計書の冒頭の「状態」と、この一覧を同じPRで直します。
- 実装していない機能を、現行の挙動として説明する節に書きません。
