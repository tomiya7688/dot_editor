# JavaScript版（JavaScript だけで動く組み込みライブラリ）の設計

> 目的: 作品データ（JSON v2）の読み書き、画素の描画・消去、保持細部の編集、取り消し・やり直し、表示の合成を、JavaScript（TypeScript）だけで行う npm パッケージの仕様を定める。ブラウザと Node.js で動く。WebAssembly 版（[ブラウザ版](web-version.md)）とは別の成果物。
> 状態: 実装済み（初版）。ただし PNG 書き出し・格子の変更・分割の操作は未実装（[未実装](#8-未実装と既知の制限)）。
> 最終確認日: 2026-12-18
> 関連: [CLI契約](../CLI契約.md)（保存形式 JSON v2）、[ブラウザ版](web-version.md)、[組み込みライブラリ](library-embedding.md)（C ABI の方針）、[画像形式](image-formats.md)、[8K 設計](canvas-size-8k.md)
> 対象: [Issue #200](https://github.com/tomiya7688/dot_editor/issues/200)。パッケージの場所は `js/`。

## 要約

- 成果物は npm パッケージ `@dot-editor/core`（`js/`）です。実行時の依存はありません。
- 正本は Rust Core の挙動です（[Rust正本と必須ゲート](rust-canonical-and-gates.md)）。作品の保存形式、保持細部（非破壊の解像度）の規則、上限の値は、Rust Core と同じにします。
- 検証は、Rust CLI（`pixel-cli`）を正解にした遷移の照合です。CLI が 1 手ごとに書いた「前の作品・操作・後の作品」を JS で再現し、結果が一致することを確かめます。
- Rust の C ABI やネイティブライブラリには依存しません（[組み込みライブラリ](library-embedding.md) とは別の成果物です）。

## 1 公開する操作

| 操作 | 内容 | 失敗の種別名 |
| --- | --- | --- |
| `Document.create(width, height)` | 透明な背景1枚の新規作品 | `usage`（解像度の範囲外） |
| `Document.fromJson(text)` | JSON v2 を検査して読む（履歴は空） | `invalid_project` |
| `doc.toJson()` | JSON v2 の文字列を作る（履歴は含めない） | `resource_limit` |
| `doc.paint(x, y, color, options?)` | 画素に色を描く。`options` は `{ layer?, discardDetail? }` | `invalid_color`・`out_of_bounds`・`usage`・`resource_limit` |
| `doc.erase(x, y, options?)` | 画素を透明にする | 同上 |
| `doc.pixel(x, y, layer?)` | 表示の色（`null` または `#RRGGBB` / `#RRGGBBAA`） | `out_of_bounds`・`usage` |
| `doc.undo()` / `doc.redo()` | 直前の編集を取り消す・やり直す（上限50件） | なし |
| `doc.renderRgba()` | 表示中のレイヤーを合成した RGBA（幅×高さ×4 バイト） | なし |
| `doc.setActiveLayer(name)` | 編集の対象のレイヤーを選ぶ | `usage` |

- `discardDetail: true` は、CLI の `--discard-detail` と同じ意味です（細部を捨てて単色にする）。省略時は細部を残します（CLI の既定と同じ）。
- 色の指定は `#RRGGBB` か `#RRGGBBAA` の文字列です。大文字・小文字は問いませんが、保存時は大文字になります。

## 2 データの持ち方（Rust Core と同じ）

1レイヤーは次の3つで表します（Rust の `Canvas`）。

| 要素 | 内容 | JSON の欄 |
| --- | --- | --- |
| 格子の寸法 | 現在の画素数（幅・高さ） | `resolution`・`canvas_size` |
| 保持細部 | 矩形（パッチ）の並び。各パッチは分数の範囲（clip）、元画像（extent・pixels）、色の差分（offset）を持つ | `retained_field` |
| 分割記録 | 細部を持つ親セルの基準色と展開状態 | `retained_splits`（と、子セルの `refined_cells`） |

- 画素（`pixels`）は保存のための派生値です。読込時に、保持細部と分割記録から描いた結果と一致することを確かめます。
- 新規作品の保持細部は、全域を覆う1枚のパッチです（CLI の `project new` と同じ）。
- 座標の範囲は分数（BigInt の既約分数）で表します。Rust の `u64`・`u128` の計算と同じ結果になるよう、桁あふれなく計算します。

### 2.1 編集の規則（Rust `canvas/edit.rs`・`resolution_field.rs` と同じ）

- セルの色を変えるとき、そのセルに細部が無ければ（`preserve` でも `discard` でも）、保持細部を分割して、そのセルを単色のパッチにします。
- 細部がある時、`preserve` はセルに重なるパッチの色を**差分だけずらし**、細部を残します。`discard` はセルを単色にし、細部を捨てます。
- 分割記録は、`preserve` では基準色を変えるだけで、`discard` では覆われた記録を消すか、中心が入る時に基準色を置き換えます。
- 変更がない編集は、変更なし（`false`）で、履歴に積みません。
- 取り消し・やり直しは、編集の前後の状態（不変な値）を参照で持ちます。

### 2.2 読込の検査

- `version` は 2 だけを受け付けます。`layers` は1〜256枚、名前は空でなく重複しません。
- 各レイヤーの `canvas_size`・`resolution` は作品と一致する必要があります。
- 保持細部は1〜4096件で、clip ⊆ extent、全域を重なりなく覆うこと（掃引線で検査）が必要です。
- `pixels` は、保持細部と分割記録から描いた結果と一致する必要があります。
- `refined_cells` は、状態から求めた正規の値と一致する必要があります（キーの順は問いません）。
- 上記に反する作品は、全体を `invalid_project` で拒否します。
- 未知のキー（ルート・レイヤー・`source`）は、損失を防ぐためにそのまま書き戻します。

## 3 上限

| 項目 | 値 | 根拠 |
| --- | --- | --- |
| 辺（幅・高さ各） | 8192 | [8K 設計](canvas-size-8k.md)（C2・C3 で Rust と Python に反映済み） |
| 総画素数 | 33,177,600（7680×4320） | 同上 |
| レイヤー数 | 256 | Rust Core と同じ |
| 保持細部のパッチ数 | 4096 | Rust `MAX_PATCHES` |
| 保持細部の保存画素数（1レイヤー） | 33,177,600 | Rust `MAX_STORED_PIXELS` |
| 色の差分の絶対値 | 1,000,000 | Rust `MAX_OFFSET` |
| 分数の分母・分子 | 16,777,216 以下 | 読込の検査（Rust と同じ） |

超過は `resource_limit`（CLI と同じ種別名）です。

## 4 検証

- **遷移の照合（正解は Rust CLI）。** `js/test/oracle/generate.py` が `pixel-cli` を実行し、固定の手順と乱数の手順（格子の変更・分割・編集を含む）から、編集1手ごとの「前の作品・操作・後の作品」を `js/test/fixtures/oracle/transitions.json` に書きます。JS のテストは、その前の作品を読み、同じ操作をして、後の作品と JSON で一致することを確かめます（現在 99 件）。
- **fixture。** `tests/fixtures/project_json/` の作品（Python/Rust が書いたもの）を読み、書き戻して同じ内容になることを確かめます。
- **規則の単体テスト。** 分数の計算、編集の規則、検査の拒否（不正な作品の一覧）を個別に確かめます。
- 生成スクリプトの再実行には、`pixel-cli` のビルドが要ります（`cargo build --release -p hyper-dot-cli`）。生成物は再実行で変わる可能性があるため、変えたときは差分を確認します。

## 5 表示の合成

- 表示中のレイヤーを、保存形式の並び（先頭が一番下）の順に、直線アルファの source over で重ねます。
- 出力は RGBA の 0〜255 の整数です。背景は透明黒です。

## 6 配布

- `js/` の `package.json` は `private` です。公開（npm への発行）は、別の判断として行います（未決事項）。
- 開発の手順: `npm install`、`npm test`（vitest）、`npm run typecheck`、`npm run build`（`dist/` に出力）。

## 7 JavaScript 版の位置づけ

| 版 | 目的 | 関係 |
| --- | --- | --- |
| Rust Core（CLI・GUI） | 正本 | 挙動の基準 |
| WebAssembly 版（[ブラウザ版](web-version.md)） | Rust Core をブラウザで動かす | 同じ Rust の処理 |
| JavaScript 版（本文書） | JS だけで動く部品 | Rust の規則を JS で再実装し、遷移の照合で一致を確かめる |

## 8 未実装と既知の制限

- **未実装:** PNG 書き出し、格子の変更（`canvas resolution set`）、分割（`detail split`）、単独の細部の捨て（`detail discard`）、レイヤーの追加・削除・並べ替え。これらは作品の読込・保存と、画素の描画・消去で扱えます。
- **性能:** 保持細部を使う描画は、セルごとにパッチを探します。8K の作品では、全域の描画・保存に時間がかかります（計測は未実施）。
- **JSON の重複キー:** Rust Core は重複キーを拒否しますが、JS は `JSON.parse` の挙動に従い、後の値を採ります（未対応）。
- **入力の上限:** 作品文字列の 256 MiB 上限は未実装です。

## 9 未決事項

1. npm への公開の有無と、公開名（`@dot-editor/core` は仮）。
2. 格子の変更・分割の操作を JS に入れるかどうか（入れる場合は、Rust の `canvas/edit.rs` の該当処理を同じ規則で移す）。
3. PNG 書き出しを JS に入れるか（ブラウザでは `renderRgba` から作れる。Node.js の圧縮は依存が要る）。
