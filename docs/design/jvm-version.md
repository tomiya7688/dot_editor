# JVM版（Kotlin組み込みライブラリ）の設計

> 目的: JVM（Kotlin）だけで動く、作品データの読み書き・描画・取り消し・やり直しの部品を定める。対象Issueは #201。
> 状態: 一部実装（`jvm/`）。Rust版・Python版との差は「未対応と差分」に書く
> 最終確認日: 2026-12-18
> 関連: [ブラウザ版](web-version.md)、[組み込みライブラリ](library-embedding.md)、[機能対等とRust版GUI](gui-parity.md)

## 要約

`jvm/` に、JNI を使わず Kotlin だけで動く Gradle ライブラリ（`dot-editor-embed`、jar）を置きます。作品 JSON（version 1・2）の読込と version 2 の書出し、画素の描画・消去・塗りつぶし、レイヤー操作、解像度変更、作品単位の取り消し・やり直しを持ちます。Rust Core の C ABI を呼ぶ版ではなく、独立した実装です。

## 構成

パッケージは `dot.editor.embed` です。

| ファイル | 役割 |
|---|---|
| `Json.kt` | 依存なしの厳格な JSON 解析と直列化。重複キー、NaN・Infinity、深さ128超、末尾ゴミを拒否 |
| `Rgba.kt` | 8ビット色。作品 JSON の色文字列（`#RRGGBB`・`#RRGGBBAA`、完全透明は null）。Pillow 互換の整数演算による合成 |
| `PixelCanvas.kt` | 1枚の画素格子。描画・消去・塗りつぶし・単独の履歴・最近傍の拡縮 |
| `Retained.kt` | 保持細部（`retained_field`・`retained_splits`・`refined_cells`）の検証と失効規則 |
| `Document.kt` | レイヤー列、作品単位の履歴、レイヤー操作、解像度変更、合成 |
| `ProjectJson.kt` | 作品 JSON の読込・書出し |

## 作品データ

- `layers` があれば複数レイヤー、無ければ単一キャンバスを 1 レイヤー（名前 `Layer 1`）として読みます。
- 版は未指定（1）・1・2 を受け付け、書出しは常に version 2（`canvas_size`・`resolution`・`active_layer`・`layers`）です。
- 検証は Rust 版に揃えます。レイヤー数 1〜256、名前は空白のみ不可で重複不可、全レイヤー同寸、`visible` は真偽値、`active_layer` は既存名、`canvas_size`・`resolution`（version 2 の複数レイヤーでは必須）が画素数と一致すること。不正はすべて `ProjectFormatException` で、文書全体を拒否します。
- 履歴は保存しません。読込直後の履歴は空です。
- 画素数の上限は 1 枚あたり、および全レイヤーの合計で 2^26 です。Rust 版の既定上限（約 11 億）より小さい、JVM の配列に収まる値です。

## 保持細部の扱い

画素（`pixels`）を表示の正本とします。保持細部は形を検証して持ち、描画には使いません。画素を編集すると、Rust 版の `DetailPolicy::Discard` に揃えて重なる部分を失効させます。

座標は単位正方形の有理数です。セル `(x, y)` の対象矩形は `[x/w, (x+1)/w) × [y/h, (y+1)/h)` です。

1. `retained_field`: クリップが対象と正の面積で重なるパッチを取り除きます。
2. `retained_splits`: 対象に完全に含まれる記録は取り除きます。はみ出す記録は、中心が対象内なら親色（`base`）を塗った色に変え、それ以外は変えません。
3. `refined_cells`: 同じセルの導出値を取り除きます。

塗りつぶしは領域の各セルに同じ規則を当て、1 回の取り消しで戻ります。同じ色を塗る操作は、画素も細部も変わらなければ何も記録しません。

## 操作と履歴

`Document` のメソッドが作品単位の履歴（最大 256 段）に 1 操作ずつ残ります。

- 画素: `paint`・`erase`・`fill`（選択中レイヤー）
- レイヤー: `addLayer`（最上段に追加して選択）・`removeLayer`（最後の 1 枚は不可、選択中を消すと最下段を選択）・`setLayerVisibility`・`setActive`（履歴に残さない）
- 解像度: `setResolution`・`upscale`・`halve`。最近傍法で全レイヤーを同時に変えます。保持（PRESERVE）では細部と分割記録を単位座標のまま残し、導出値の `refined_cells` だけ捨てます。破棄（DISCARD）では保持細部をすべて捨てます。
- 履歴: `undo`・`redo`。履歴は画素配列を共有し、編集前に選択中レイヤーだけ複製します。取り消すと `Layer` と `PixelCanvas` の実体は作り直されるため、以前の参照は使えません。

`Layer.paint` は `PixelCanvas` への直接編集で、作品の履歴には残りません。履歴が要る編集は `Document` から行います。

## 未対応と差分

Rust 版・Python 版との差です。すべて未解決として残します。

- 編集方針は DISCARD 相当だけです。細部を残したまま表示を変える PRESERVE 編集は未対応です。
- 部分的に重なる `retained_field` のパッチは、Rust 版が切り詰めると思われるところを、丸ごと取り除きます（保守的）。Rust 版の切り詰め結果とは一致しない場合があります。
- 保持細部を使った描画（解像度変更で細部から再描画する動き）は未対応です。解像度変更は表示画素の最近傍拡縮で、Rust 版の再描画結果とは異なる場合があります。
- セルの分割・展開・子セルの描画（`split_cell`・`paint_child` ほか）、レイヤーの名前変更・並べ替え、画像の取り込み・書出しは未対応です。
- Rust 版・Python 版が書いた実ファイルとの突き合わせ（往復比較）は未実施です。

## 検査

`jvm/` で `gradle build`（`gradle test` を含む）を実行します。テストは Json・PixelCanvas・ProjectJson・DocumentEdit の 4 クラスです。
