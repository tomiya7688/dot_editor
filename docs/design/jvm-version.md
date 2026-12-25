# JVM版（Kotlin組み込みライブラリ）の設計

> 目的: JVM（Kotlin）だけで動く、作品データの読み書き・描画・取り消し・やり直しの部品を定める。対象Issueは #201。
> 状態: 一部実装（`jvm/`）。Rust版・Python版との差は「未対応と差分」に書く。未決事項の決定と実装単位は本書に書いた
> 最終確認日: 2026-12-25（確認範囲: `jvm/` のソースとテスト、`.github/workflows/ci.yml`、[設計書の一覧](README.md)）
> 関連: [ブラウザ版](web-version.md)、[組み込みライブラリ](library-embedding.md)、[機能対等とRust版GUI](gui-parity.md)、[JavaScript版](js-version.md)

## 要約

- 言語は **Kotlin** に決めます（Java 版は作りません）。既存の `jvm/` 本体・テストは Kotlin（2,869 行、Kotlin 2.0.21）で、null 安全とデータクラスを使えます。Java の利用者も生成された JVM バイトコードを通して jar を呼べます。
- ビルドは **Gradle（Kotlin DSL）** で、JDK 21 の toolchain に固定します。Gradle wrapper は未コミットのため、実装単位 2 で追加します。
- テストは **JUnit Platform**（`kotlin("test")`）で、`gradle test` で実行します。Rust CLI は実行せず、Rust 版が出した正解（JSON Lines）を読みます。現在は CI で実行されていないため、実装単位 3 で追加します。
- JVM 版は Rust Core の C ABI を呼ぶ版ではなく、Kotlin だけで動く独立した実装です。作品 JSON（version 1・2）の読込と version 2 の書出し、画素の描画・消去・塗りつぶし、レイヤー操作、解像度変更、作品単位の取り消し・やり直しを持ちます。

## 構成

パッケージは `dot.editor.embed` です。

| ファイル | 役割 |
|---|---|
| `Json.kt` | 依存なしの厳格な JSON 解析と直列化。重複キー、NaN・Infinity、深さ128超、末尾ゴミを拒否 |
| `Rgba.kt` | 8ビット色。作品 JSON の色文字列（`#RRGGBB`・`#RRGGBBAA`、完全透明は null）。Pillow 互換の整数演算による合成 |
| `PixelCanvas.kt` | 1枚の画素格子。描画・消去・塗りつぶし・単独の履歴・最近傍の拡縮 |
| `RetainedGeometry.kt` | 保持細部の分数（BigInteger の既約分数）と矩形。切り抜き・内分・格子の寸法 |
| `RetainedPatch.kt` | 保持パッチ（単色か画素）。検査、切り詰め（cropped）、保存形式への書出し |
| `Retained.kt` | 1レイヤーの保持細部（パッチの並び・分割記録・展開セル）。画素編集の失効規則と検査 |
| `Document.kt` | レイヤー列、作品単位の履歴、レイヤー操作、解像度変更、合成 |
| `ProjectJson.kt` | 作品 JSON の読込・書出し |
| `PngCodec.kt` | PNG の書出し（作品の合成画像と、作品の情報を持つ絵データ形式）と読込・検査 |
| `RatioPreset.kt` | 新規作品の比率プリセット（比率名と幅・高さ）。大きさは [8K 設計](canvas-size-8k.md)の表と同じ |

## 作品データ

- `layers` があれば複数レイヤー、無ければ単一キャンバスを 1 レイヤー（名前 `Layer 1`）として読みます。
- 版は未指定（1）・1・2 を受け付け、書出しは常に version 2（`canvas_size`・`resolution`・`active_layer`・`layers`）です。
- 検証は Rust 版に揃えます。レイヤー数 1〜256、名前は空白のみ不可で重複不可、全レイヤー同寸、`visible` は真偽値、`active_layer` は既存名、`canvas_size`・`resolution`（version 2 の複数レイヤーでは必須）が画素数と一致すること。不正はすべて `ProjectFormatException` で、文書全体を拒否します。
- 履歴は保存しません。読込直後の履歴は空です。
- 画素数の上限は 1 枚あたり、および全レイヤーの合計で 2^26 です。Rust 版の既定上限（約 11 億）より小さい、JVM の配列に収まる値です。

## 保持細部の扱い

画素（`pixels`）を表示の正本とします。保持細部は形を検証して持ち、描画には使いません。画素を編集すると、Rust 版の `DetailPolicy::Discard`（`canvas/edit.rs`・`resolution_field.rs` の `paint`）と同じ規則で、パッチを切り詰めて単色のパッチを足します。

座標は単位正方形の有理数です（分子・分母は BigInteger で持つ）。セル `(x, y)` の対象矩形は `[x/w, (x+1)/w) × [y/h, (y+1)/h)` です。

1 セルの編集（`discardCell`）は次の順で、新しい並びを作ります。

1. 対象と正の面積で重なるパッチは、その矩形の残り（上・下・左・右の帯の順、面積が正のもの）に切り詰めたパッチに置き換え、元の並びの位置に残します。切り詰めは `cropped` で、画像のパッチは残りを画素の境界へ外向きに丸めた区画の画素だけを複製します（範囲は `extent` に合わせて更新）。単色のパッチは単色のままです。
2. 重ならないパッチは変えません。
3. 対象の単色のパッチを、並びの最後に足します。
4. `retained_splits`: 対象に完全に含まれる記録は取り除きます。はみ出す記録は、中心が対象内なら親色（`base`）を塗った色に変え、それ以外は変えません。
5. `refined_cells`: 同じセルの導出値を取り除きます。

細部の判定（`hasDetailAt`）は、対象と重なるパッチが 2 つ以上、または最初のパッチの格子が現在の格子より大きいときに真です。同じ色を塗る編集は、細部が無ければ何もせず、履歴にも残しません。細部があれば単色にします。

解像度変更（`setResolution`）:

- 保持（PRESERVE）では細部と分割記録を単位座標のまま残し、導出値の `refined_cells` だけ捨てます。
- 破棄（DISCARD）では細部と分割記録を捨て、変更後の画素を全域の 1 枚のパッチにします（Rust 版の `from_raster` と同じ）。

読込で `retained_field` が無い旧形式は、画素から全域の 1 枚のパッチを作ります（Rust 版の `from_raster` と同じ）。新規作品も同じです。

上限（パッチ数 4096、保存画素数 33,177,600）を超える編集は `RetainedBudgetExceededException` で失敗し、何も変えません。読込時の件数・画素数の超過は `ProjectFormatException` です。

塗りつぶしは領域の各セルに同じ規則を当て、1 回の取り消しで戻ります。

## 操作と履歴

`Document` のメソッドが作品単位の履歴（最大 256 段）に 1 操作ずつ残ります。

- 画素: `paint`・`erase`・`fill`（選択中レイヤー）
- レイヤー: `addLayer`（最上段に追加して選択）・`removeLayer`（最後の 1 枚は不可、選択中を消すと最下段を選択）・`setLayerVisibility`・`setActive`（履歴に残さない）
- 解像度: `setResolution`・`upscale`・`halve`。最近傍法で全レイヤーを同時に変えます。保持（PRESERVE）では細部と分割記録を単位座標のまま残し、導出値の `refined_cells` だけ捨てます。破棄（DISCARD）では保持細部をすべて捨てます。
- 履歴: `undo`・`redo`。履歴は画素配列を共有し、編集前に選択中レイヤーだけ複製します。取り消すと `Layer` と `PixelCanvas` の実体は作り直されるため、以前の参照は使えません。

`Layer.paint` は `PixelCanvas` への直接編集で、作品の履歴には残りません。履歴が要る編集は `Document` から行います。

## 未決事項の決定

| 項目 | 決定 | 理由 |
|---|---|---|
| 言語 | Kotlin | 既存の本体とテストが Kotlin（2,869 行）。Java 版を並行して作ると二重実装になり、Rust 版との照合が二倍になる。null 安全とデータクラスを使える。Java 利用者は jar を通して呼べる |
| ビルド | Gradle（Kotlin DSL）、JDK 21 の toolchain | 既存の `build.gradle.kts` と揃える。Maven は既存設定がないため採らない。版は wrapper で固定する（実装単位 2） |
| テスト | JUnit Platform（`kotlin("test")`）、`gradle test` | 既存設定を使う。Rust CLI は CI で実行しない。正解は `retained_parity_rust.jsonl` に固定し、再生成は Rust 版の変更時に人が行う |
| CI | `ci.yml` に JVM のジョブを足す（JDK 21、`./gradlew test`） | 現在は JVM のテストが CI で実行されていない。実装単位 3 で追加する |
| 追跡されている生成物 | `jvm/.kotlin/errors/*.log` を追跡から外し、`jvm/.gitignore` に `.kotlin/` を足す | Kotlin のエラーログは生成物。追跡すると差分が汚れる（実装単位 1） |
| 公開（Maven Central など） | 未決。所有者が決める | 公開名・署名・配布先は所有者の判断。担当者は決めない |
| Java 向けの API 注釈（`@JvmStatic` など） | 未決。Java の利用者が出た時に決める | 今は必要がない。後から付けても既存の呼び出しは壊れない |

## 実装の順序・受け入れ条件

実装単位の対応表です。「対応Issue番号」は、子Issueを起票するまで「未起票」と書きます。

| 順 | 実装単位 | 対応Issue番号 | 依存Issue | 対象コード/テスト | 完了条件 |
|---|---|---|---|---|---|
| 1 | 生成物の整理（`jvm/.kotlin/` を追跡から外し、`.gitignore` に足す） | 未起票 | なし | `jvm/.gitignore`、`jvm/.kotlin/` | 追跡ファイルに `jvm/.kotlin/` が無く、`gradle test` 後に新しい生成物が追跡対象にならない |
| 2 | Gradle wrapper の追加 | 未起票 | なし（1と同じPRでよい） | `jvm/gradlew`、`jvm/gradle/wrapper/` | JDK 21 で `./gradlew test` が成功する |
| 3 | CI に JVM のジョブを追加 | 未起票 | 2 | `.github/workflows/ci.yml` | PR の CI で JVM のテストが実行され、成功する |
| 4 | 本書の追随（構成表・検査節の更新） | 未起票 | なし | `docs/design/jvm-version.md` | 本書の内容が `jvm/` の現状と一致する（`check_docs.py` が成功） |
| 5 | 残りの操作（PRESERVE 編集、細部からの再描画、セル分割・子セルの描画、レイヤーの名前変更・並べ替え） | 未起票 | 3 | `Retained.kt`、`Document.kt`、`RetainedParityTest` | Rust 版の正解（jsonl の件数を増やす）と一致し、未対応の表から行が消える |
| 6 | Rust 版・Python 版が書いた実ファイルとの往復照合 | 未起票 | 3 | `ProjectJsonTest` と fixture | 実ファイルを読んで書き戻すと内容が一致する |

1. 1 と 2 は JVM の実行環境を整えるだけで、仕様を変えません。最初に行います。
2. 5 と 6 は仕様の差を埋める単位です。範囲が大きいため、1 単位ずつ子Issueにします。
3. 子Issueを起票するまで、この表の「未起票」は残ります。[設計書の書き方](../../doc/ワークフロー/設計書.md)の規則により、設計PRの完了前に起票します。

## テスト観点

確認時点の `@Test` は 59 件です（行数で数えた値）。

| 観点 | 確認するテスト（件数） | 主な確認内容 |
|---|---|---|
| JSON の厳格さ | `JsonTest`（6） | 重複キー（エスケープ形を含む）、NaN・Infinity など非標準の定数、深さの超過、末尾ゴミの拒否、エスケープの往復 |
| 作品 JSON の読込・書出し・検証 | `ProjectJsonTest`（9） | 単一キャンバスと複数レイヤー（version 2）、version 1 の読込、未知のレイヤー項目の往復、不正な文書の拒否、レイヤー数と合計画素数の上限 |
| 画素操作 | `PixelCanvasTest`（8） | 描画・消去、範囲外の拒否、塗りつぶし、取り消し・やり直し、変化のない描画は履歴に残さないこと、合成の算術 |
| 作品単位の操作 | `DocumentEditTest`（12） | レイヤー操作の取り消し、最後の 1 枚の削除の拒否と選択、拡縮・縮小・解像度変更（保持と破棄）、作品単位の取り消し |
| 保持細部の規則 | `RetainedDiscardTest`（4）、`RetainedCoverageTest`（6） | 切り詰めの順序、分割記録の取り除き・親色への変更、同色の編集で何もしないこと、取り消しで細部も戻ること、パッチの穴・重なり・空の場合の拒否 |
| Rust 版との一致 | `RetainedParityTest`（2、jsonl の 25 件） | 画素・保持細部の編集結果が Rust 版の正解と一致すること |
| PNG と上限 | `PngAndLimitTest`（7） | 絵データ付き PNG の往復、絵データの値の範囲、不正な入力の拒否、パレット上限超過時の絵データ省略、8K の上限 |
| 比率プリセット | `RatioPresetTest`（5） | 設計書の表との一致、上限内であること、比率の維持、名前が無いときの null |

人が行う確認（自動テストの対象外）は次のとおりです。

- Windows・macOS の JDK 21 での `gradle test`（未確認）。
- Rust 版・Python 版が書いた実ファイルの往復（未実施。実装単位 6）。
- 大きな作品（8K）の描画・保存・取り消しの速さ（未計測）。

## 検査

`jvm/` で `gradle test`（実装単位 2 の後は `./gradlew test`）を実行します。テストは上の表の 9 クラスです。

- 現在は CI で実行されません（実装単位 3 で追加）。
- `RetainedParityTest` は、Rust Core（`pixel-cli`）が書いた遷移の正解（`src/test/resources/dot/editor/embed/retained_parity_rust.jsonl`、discard 指定の paint・erase の 25 件。`js/test/fixtures/oracle/transitions.json` から抜粋）と、JVM の編集結果の保持細部・画素が一致することを確かめます。
- 解像度変更（DISCARD）の全域の 1 枚のパッチは、Rust 版のソースから導いた期待値で、CLI の照合は未実施です。

## 未対応と差分

Rust 版・Python 版との差です。すべて未解決として残します（実装単位 5・6 で扱う）。

- 編集方針は DISCARD 相当だけです。細部を残したまま表示を変える PRESERVE 編集は未対応です。
- 読込時に、パッチが単位正方形を重なりなく覆うことは検査していません（Rust 版は検査します）。覆われていない作品への編集は、そのセルに単色のパッチを足すだけです。
- 旧形式（version 1）の `refined_cells`（細分化）から保持細部への移行は未対応です。旧形式は画素から全域の 1 枚のパッチを作ります。
- 大きな画像のパッチを切り詰めるとき、残りの画素を複製します（Rust 版と同じ方式）。計測は未実施です。
- 保持細部を使った描画（解像度変更で細部から再描画する動き）は未対応です。解像度変更は表示画素の最近傍拡縮で、Rust 版の再描画結果とは異なる場合があります。PRESERVE の解像度変更後、パッチは元の画素と一致しなくなる場合があります。
- セルの分割・展開・子セルの描画（`split_cell`・`paint_child` ほか）、レイヤーの名前変更・並べ替え、画像の取り込み・書出しは未対応です。
- Rust 版・Python 版が書いた実ファイルとの突き合わせ（往復比較）は未実施です。
