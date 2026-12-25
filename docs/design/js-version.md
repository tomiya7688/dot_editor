# JavaScript版（JavaScript だけで動く組み込みライブラリ）の設計

> 目的: 作品データ（JSON v2）の読み書き、画素の描画・消去、保持細部の編集、取り消し・やり直し、表示の合成を、JavaScript（TypeScript）だけで行う npm パッケージの仕様を定める。ブラウザと Node.js で動く。WebAssembly 版（[ブラウザ版](web-version.md)）とは別の成果物。
> 状態: 実装済み（初版）。格子の変更・分割・細部の破棄・レイヤーの追加と削除・PNG 書き出しを含む。旧形式（version 1・version なし）の読込は未実装で、本文の設計（2.2）に合わせる作業が残ります（[実装の順序](#10-実装の順序と受け入れ条件)）。未実装の操作は [未実装](#8-未実装と既知の制限) を参照。
> 最終確認日: 2026-12-25（`js/src/project-json.ts`・`rust/crates/hyper-dot-core/src/project_json_import.rs`・`js/test/project-json.test.ts` を確認）
> 関連: [CLI契約](../CLI契約.md)（保存形式 JSON v2）、[ブラウザ版](web-version.md)、[組み込みライブラリ](library-embedding.md)（C ABI の方針）、[画像形式](image-formats.md)、[8K 設計](canvas-size-8k.md)
> 対象: [Issue #200](https://github.com/tomiya7688/dot_editor/issues/200)。パッケージの場所は `js/`。

## 要約

- 成果物は npm パッケージ `@dot-editor/core`（`js/`）です。実行時の依存はありません。
- 正本は Rust Core の挙動です（[Rust正本と必須ゲート](rust-canonical-and-gates.md)）。作品の保存形式、保持細部（非破壊の解像度）の規則、上限の値は、Rust Core と同じにします。
- 検証は、Rust CLI（`pixel-cli`）を正解にした遷移の照合です。CLI が 1 手ごとに書いた「前の作品・操作・後の作品」を JS で再現し、結果が一致することを確かめます。
- Rust の C ABI やネイティブライブラリには依存しません（[組み込みライブラリ](library-embedding.md) とは別の成果物です）。
- 作品の読込は、現行の version 2 に加えて、旧形式（version 1、または version の無い作品）を受け付けます。旧形式は Rust と Python と同じく、読込時に version 2 の保持モデルへ移行し、保存は version 2 で行います（2.2）。現行の実装は旧形式を拒否するため、この移行は未実装です（[実装の順序](#10-実装の順序と受け入れ条件)の 1）。
- 設計の判断: 旧形式を拒否すると、既存の利用者の作品（CLI・GUI・Python が保存した旧形式）を JS で開けなくなります。正本の Rust と Python が移行している以上、JS も移行します。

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
| `doc.splitCell(x, y)` | 選択中のレイヤーのセルを展開する（CLI の `detail split`） | `out_of_bounds`・`resource_limit` |
| `doc.splitRegion(x, y, w, h)` | 範囲のセルをまとめて展開し、新たに展開した数を返す（`detail split-region`） | `usage`・`resource_limit` |
| `doc.discardDetail(x, y)` | 表示色を保ったまま、そのセルの保持細部を捨てる（`detail discard`） | `out_of_bounds` |
| `doc.setResolution(w, h, options?)` | 全レイヤーの格子を変える。`options` は `{ discardDetail? }`（`canvas resolution set`） | `usage`・`resource_limit` |
| `doc.addLayer(name)` | 最上層に空のレイヤーを追加して選択する（`layer add`） | `usage`・`resource_limit` |
| `doc.removeLayer(name?)` | レイヤーを削除する。省略時は選択中（`layer remove`） | `usage` |
| `doc.toPng()` | 表示の寸法で合成した PNG（RGBA 8bit）。完成絵の `dtEd` を付ける（`export render`） | なし |
| `doc.nativeResolution()` | 表示（合成）の寸法。展開済みのセルがあれば子セルの寸法 | `resource_limit` |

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

- `version` は次のとおり扱います（Rust `project_json_import.rs` の `from_json` と同じ振り分けです）。
  - `2`: 現行形式として読みます。
  - `1`、または無い: 旧形式として読みます。単一キャンバス（`canvas_size`・`pixels`）と、レイヤー付き（`layers` の各 `source`）の2種類があります。Rust の `legacy_canvas`（親画素と子色から保持細部と分割記録を作る）と同じ規則で、version 2 の状態へ移行します。
  - それ以外（`3` 以上、文字列、`true`、`null` など）: `invalid_project` で拒否します。
- 同じキーが2回現れる作品（重複キー）は、`invalid_project` で拒否します（Rust と同じです。後の値を採ると、利用者の欄を黙って失うためです）。
- 作品の文字列が 256 MiB（268,435,456 バイト）を超えるときは、読み込まずに拒否します（Rust の `from_json` と同じ上限）。
- `layers` は1〜256枚、名前は空でなく重複しません。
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
| 合計画素数（レイヤー追加時） | 1,090,519,040（4160 MiB × 262,144） | CLI の既定の上限（`canvas_limits`）。現在の保持画素の合計と、追加分の w×h を比べる |
| 分割記録の数 | 4096 | Rust `MAX_SPLIT_CELLS` |
| 子の格子 | 2倍の寸法が辺 8192・総画素数の上限以内 | Rust `child_resolution` |
| 保持細部のパッチ数 | 4096 | Rust `MAX_PATCHES` |
| 保持細部の保存画素数（1レイヤー） | 33,177,600 | Rust `MAX_STORED_PIXELS` |
| 色の差分の絶対値 | 1,000,000 | Rust `MAX_OFFSET` |
| 分数の分母・分子 | 16,777,216 以下 | 読込の検査（Rust と同じ） |

超過は `resource_limit`（CLI と同じ種別名）です。

## 4 検証

- **遷移の照合（正解は Rust CLI）。** `js/test/oracle/generate.py` が `pixel-cli` を実行し、固定の手順と乱数の手順から、操作1手ごとの「前の作品・操作・後の作品・changed」を `js/test/fixtures/oracle/transitions.json` に書きます。操作は、画素（paint・erase）、分割（split・split_region）、細部の破棄（discard）、格子の変更（resolution_set）、レイヤーの追加と削除（layer_add・layer_remove）です。JS のテストは、その前の作品を読み、同じ操作をして、後の作品と JSON で一致し、changed も一致することを確かめます（現在 302 件）。
- **PNG の照合。** 最後の状態の `export render` の PNG（11 件）を記録し、`doc.toPng()` のバイト列が CLI の出力と一致することを確かめます（圧縮なしの zlib で、Rust と同じ並びのため一致します）。
- **fixture。** `tests/fixtures/project_json/` の作品（Python/Rust が書いたもの）を読み、書き戻して同じ内容になることを確かめます。
- **旧形式の読込。** 共有の見本 `tests/fixtures/project_json/legacy_refinement_v1.json`（Rust の移行テストと同じ見本）を読み、version 2 で書き戻した結果が Rust の読込結果と一致することを確かめます。version の無い単一キャンバス・レイヤー付きの旧形式も、同じ見本の形で作って確かめます。
- **テスト観点（読込）。** 正常系は、v2 の往復、v1 の移行、version の無い作品の移行、レイヤー付きの旧形式の移行です。異常系は、版（`0`・`3`・`"2"`・`true`・`null`）、重複キー、深さの上限、不正な画素・座標・色差分、パッチの重なりと欠落、分割の上限超過、表示画素と子セル情報の不一致、256 MiB 超です。拒否時は例外だけを投げ、既存の作品の状態を変えないことを確かめます。
- **未確認。** ブラウザでの実行（Chrome・Firefox・Safari などでの読込と PNG 書き出し）は、自動テスト（vitest・Node.js）の対象外で、未確認です。
- **規則の単体テスト。** 分数の計算、編集の規則、検査の拒否（不正な作品の一覧）、レイヤーの追加と削除、格子の変更、分割、PNG のチャンク（`test/structure.test.ts`）を個別に確かめます。
- 生成スクリプトの再実行には、`pixel-cli` のビルドが要ります（`cargo build --release -p hyper-dot-cli`）。生成物は再実行で変わる可能性があるため、変えたときは差分を確認します。

## 5 表示の合成

- 表示の寸法（子セルを含む。`nativeResolution`）に、各レイヤーを最近傍で揃え、保存形式の並び（先頭が一番下）の順に重ねます。
- 重ねる式は Rust の `alpha_composite::blend_over` と同じ整数計算です（浮動小数点を使わない）。出力は RGBA の 0〜255 の整数で、背景は透明黒です。
- PNG（`toPng`）は、この合成の結果を使い、IHDR の直後に `dtEd`（解像度・パレット昇順・拡大率 1）を入れます。色数が 65,536 を超えるときは `dtEd` を入れません（CLI と同じ）。圧縮は行わず、圧縮なしの deflate ブロックで書きます（Rust の `stored_zlib` と同じ）。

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

- **未実装:** レイヤーの名前変更（`layer rename`）・表示の切替（`layer visibility`）・並べ替え（`layer move`）・選択（`layer select`）、子セルの描画（`pixel paint --child`）・折りたたみ（細部の子セルを親へ戻す操作）、塗りつぶし（`pixel fill`）、`export render` の拡大（`--size`・`--resolution`）と非可逆・BMP・JPEG・GIF・WebP の書き出し、画像の取込（`import image`）。
- **エラー種別名の対応:** Rust CLI の `invalid_region`・`last_layer`・`invalid_layer_name` は、JS では `usage` にまとめています（種別名の集合を増やさないため）。`canvas resolution set` の寸法超過は、Rust では `resource_limit`、JS の `setResolution` では `usage` です（`create` と同じ）。
- **性能:** 保持細部を使う描画・書き出しは、セルごとにパッチを探すため遅いです。1024×1024 の作品で、`toJson` が約 0.9 秒、`toPng` が約 1.4 秒です（測定値）。8K の作品では数十秒以上を見込みます。主な時間は既存の `ResolutionField.render` で、合成の処理は透明な画素を飛ばしています。
- **旧形式（version 1・version の無い作品）の読込:** 現行の実装は `version !== 2` で拒否します（`js/src/project-json.ts`）。2.2 の移行は未実装です。
- **JSON の重複キー:** 現行の実装は `JSON.parse` の挙動に従い、後の値を採ります。2.2 のとおり拒否へ直すまで、Rust Core と異なります。
- **入力の上限:** 作品文字列の 256 MiB 上限は未実装です。2.2 のとおり入れるまで、Rust Core と異なります。

## 9 未決事項

1. npm への公開の有無と、公開名（`@dot-editor/core` は仮）。判断: 所有者が決めます。公開は、旧形式の移行（10 の 1）と、8K の速さの確認（10 の 3）が済んでから行うことを勧めます（公開後は読込の仕様を変えにくいため）。
2. 8K の作品の描画・書き出しの速さ（`ResolutionField.render` の改善が必要か）。判断: 計測（10 の 3）の結果で決めます。改善は別の Issue にします。
3. 残りの操作（レイヤーの名前変更・表示切替・並べ替え、子セルの描画・折りたたみ・塗りつぶし）を JS に入れるかどうか。判断: 入れます。ただし、1件ずつ Rust の CLI を正解にした遷移の照合（4）が通ってから、別の作業単位にします。
4. 旧形式のレイヤー付き作品（version の無い `layers`）で、Rust の `legacy_layered_version_one_is_migrated_on_load` と同じ既定値（表示・選択中のレイヤー）を JS でも使うかどうか。判断: 使います。Rust の既定値を正本とし、JS の検査で同じ値を確かめます。

## 10 実装の順序と受け入れ条件

依存の順に進めます。各単位は、テストが通り、設計（本文）と一致した時点で完了とします。

1. **旧形式の読込（2.2）。** 対象は `js/src/project-json.ts`、`js/test/project-json.test.ts`（現行の「版が2でない」を、版 3 以上・文字列などの拒否に書き換えます）。完了条件: 共有の見本 `legacy_refinement_v1.json` を読み、Rust の読込結果と一致すること。version の無い単一キャンバスとレイヤー付きの旧形式が読めること。依存: なし。
2. **読込の拒否の追加（2.2）。** 重複キーの拒否と、256 MiB の上限を入れます。完了条件: 2.2 の異常系のテストが通ること。依存: なし（1 と同じ PR でよい）。
3. **8K の計測。** `js/` で 8192×4096 相当の作品の `toJson`・`toPng` の時間を、[8K 計測の結果](canvas-size-8k-measurements.md)の基準と同じ方法で測ります。完了条件: 結果を本文に書くこと。改善は、結果を見てから別の単位にします。依存: 1（移行後の作品で測るため）。
4. **残りの操作（9 の 3）。** 1操作ずつ、`js/test/oracle/generate.py` で遷移を増やし、照合を通してから追加します。依存: 1。
5. **npm 公開（9 の 1）。** 所有者の判断のあとに行います。依存: 1・2・3。

テスト観点の対応: 1 は 4 の「旧形式の読込」、2 は 4 の「テスト観点（読込）」の異常系に対応します。

子Issue: 上の各単位の子 Issue は、まだ起票していません。[設計書の書き方](../../doc/ワークフロー/設計書.md)に従い、起票後に対応表へ書き加えます。
