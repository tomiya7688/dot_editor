# JavaScript版（JavaScript だけで動く組み込みライブラリ）の設計

> 目的: 作品データ（JSON v2）の読み書き、画素の描画・塗りつぶし・消去、保持細部の編集、取り消し・やり直し、表示の合成、PNG の読み書きを、JavaScript（TypeScript）だけで行う npm パッケージの仕様を定める。ブラウザと Node.js で動く。WebAssembly 版（[ブラウザ版](web-version.md)）とは別の成果物。
> 状態: 一部実装済み。実装済みは、格子の変更・分割・細部の破棄・レイヤーの追加と削除・塗りつぶし・PNG の読み書きです。未実装は、旧形式（version 1・version なし）の読込、読込の厳密な検査（重複キー・深さ・256 MiB）、レイヤーの操作の残り、子セルの操作です（[未実装](#8-未実装と既知の制限)、[実装の順序](#10-実装の順序と受け入れ条件)）。
> 最終確認日: 2026-12-31（`js/src/document.ts`・`js/src/project-json.ts`・`rust/crates/hyper-dot-core/src/project_json_import.rs`・`rust/crates/hyper-dot-core/src/layered_project_json.rs`・`src/pixel_canvas_source.py` を確認）
> 関連: [CLI契約](../CLI契約.md)（保存形式 JSON v2）、[ブラウザ版](web-version.md)、[組み込みライブラリ](library-embedding.md)（C ABI の方針）、[画像形式](image-formats.md)、[8K 設計](canvas-size-8k.md)、[8K 計測](canvas-size-8k-measurements.md)
> 対象: [Issue #200](https://github.com/tomiya7688/dot_editor/issues/200)。パッケージの場所は `js/`。

## 要約

- 成果物は npm パッケージ `@dot-editor/core`（`js/`）です。実行時の依存はありません。`js/package.json` は `private` のままで、公開は[未決事項](#9-未決事項)の判断どおり後の単位で行います。
- 正本は Rust Core の挙動です（[Rust正本と必須ゲート](rust-canonical-and-gates.md)）。作品の保存形式、保持細部（非破壊の解像度）の規則、上限の値は、Rust Core と同じにします。Python は参照実装として、同じ振り分けを持つ箇所だけ合わせます。
- 検証は、Rust CLI（`pixel-cli`）を正解にした遷移の照合です。CLI が 1 手ごとに書いた「前の作品・操作・後の作品」を JS で再現し、結果が一致することを確かめます。
- Rust の C ABI やネイティブライブラリには依存しません（[組み込みライブラリ](library-embedding.md) とは別の成果物です）。
- 読込の扱いは、Rust に合わせて次のとおり直します（2.2）。旧形式を移行して読み、version 2 で保存します。重複キーと深さの超過は拒否します。256 MiB は UTF-8 のバイト数で数えます。

## 1 公開する操作

| 操作 | 内容 | 失敗の種別名 |
| --- | --- | --- |
| `Document.create(width, height)` | 透明な背景1枚の新規作品 | `usage`（解像度の範囲外） |
| `Document.fromJson(text)` | JSON v2 を検査して読む（履歴は空） | `invalid_project` |
| `Document.fromPng(bytes)` | PNG を背景1枚の作品として読む（履歴は空）。8bit の RGB・RGBA だけを受け付ける | `usage`（壊れた・未対応の PNG、寸法の超過） |
| `doc.toJson()` | JSON v2 の文字列を作る（履歴は含めない） | `resource_limit` |
| `doc.paint(x, y, color, options?)` | 画素に色を描く。`options` は `{ layer?, discardDetail? }` | `invalid_color`・`out_of_bounds`・`usage`・`resource_limit` |
| `doc.erase(x, y, options?)` | 画素を透明にする | 同上 |
| `doc.fill(x, y, color, options?)` | 起点と同じ表示色の4近傍の連結領域を塗る。変更した画素数を返す。`options` は `{ layer?, discardDetail?, erase? }`（`erase` は透明にする）。1回の編集として履歴に積む | `out_of_bounds`・`invalid_color`・`resource_limit` |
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
- `fromPng` の取込は、画素を背景レイヤーに写すだけです。保持細部は持たず、作品は履歴が空の状態になります。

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
- 変更がない編集は、変更なし（`false`、`fill` は 0）で、履歴に積みません。
- 取り消し・やり直しは、編集の前後の状態（不変な値）を参照で持ちます。
- `fill` は、起点の表示色を基準に領域を集めてから、領域の各画素を `paint`（または `erase`）と同じ規則で描きます。同色への置換は変更なしです。

### 2.2 読込の検査

読込は次の順に行い、どこかで反すれば全体を `invalid_project` で拒否します（既存の作品の状態は変えません）。

1. **文字列の大きさ。** UTF-8 のバイト数が 256 MiB（268,435,456 バイト）を超えるときは、解析せずに拒否します。Rust の `parse_project` が `text.len()`（バイト数）で数えるのと同じです。JS では文字数（UTF-16）ではなく、UTF-8 のバイト数で数えます。
2. **JSON としての解析。** 重複キーを拒否します（後の値を採ると、利用者の欄を黙って失うためです）。コンテナの深さは、ルートを含めて128以下です。末尾の余分な内容は拒否します。ルートはオブジェクトでなければなりません。`JSON.parse` は重複キーを検出できないため、Rust の `strict_json.rs` に合わせた厳密な解析器を `js/src` に置きます。
3. **版の振り分け。** `version` は整数の `1` か `2`、または無い作品（旧形式として扱う）だけを受け付けます。それ以外（`3` 以上、文字列の `"2"`、`true`、`null`、小数）は拒否します。
   - `2`: 現行形式として読みます（以下の検査）。
   - `1`、または無い: 旧形式として読みます（2.3）。
4. **version 2 の検査。** `layers` は1〜256枚、名前は空でなく重複しません。`active_layer` は省略時に先頭のレイヤーです。`visible` は省略時に真です（Rust の `layer_entry` と同じです）。各レイヤーの `canvas_size`・`resolution` は作品と一致する必要があります。
5. **保持細部と画素の検査。** 保持細部は1〜4096件で、clip ⊆ extent、全域を重なりなく覆うこと（掃引線で検査）が必要です。`pixels` は、保持細部と分割記録から描いた結果と一致する必要があります。`refined_cells` は、状態から求めた正規の値と一致する必要があります（キーの順は問いません）。
6. **未知のキー。** ルート・レイヤー・`source` の未知のキーは、損失を防ぐためにそのまま書き戻します（version 2 だけの規則です）。

### 2.3 旧形式の移行（version 1・version なし）

旧形式は、Rust の `legacy_canvas`（`project_json_import.rs`）と同じ規則で、version 2 の状態へ移行します。移行後の保存は必ず version 2 です。

- **単一キャンバス（トップレベルに `canvas_size`・`pixels`）。** 解像度は `[canvas_size, canvas_size]`（正方形）です。Rust の `LayeredCanvas::from_canvas` と同じく、背景1枚の作品として包みます（レイヤー名は `背景`、表示・選択中）。
- **レイヤー付き（`layers` あり、version 1 または無し）。** 各レイヤーの `source` は、その中の `version`（無ければ 1）で振り分けます。レイヤーの `visible`・`name` と `active_layer` は version 2 と同じ既定値に従います（Python の `pixel_canvas_source.py` の振り分けも、版 1・版なしを同じく移行します）。
- **分割の移行。** `refined_cells` の各要素（`x`・`y`・`expanded`（省略時は真）・`children`（2×2））は、次のとおり変換します。
  1. `x`・`y` は親の格子（`canvas_size`）の範囲内で、同じ座標が重複しないこと。件数は4096以下。
  2. 展開するとき（`expanded`）、子の格子 `2×canvas_size` が辺8192・総画素数の上限以内であること。
  3. 子の2×2の色を、`discard` の規則で子の格子の対応する画素へ書きます（保持細部の予算を超えるときは `invalid_project`）。
  4. 親の色（`pixels` の値）を基準色にして、分割記録（展開状態を含む）を作ります。
- 移行後の保存では、旧形式の未知のキーは残しません（Rust の移行と同じです）。
- 旧形式の検査で拒否する例: 範囲外・重複の座標、件数超過、子の色の形式違い、`expanded` が真偽値でない、保持細部の予算超過です。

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
| 作品の文字列（UTF-8 バイト） | 268,435,456（256 MiB） | Rust `parse_project` |
| JSON のコンテナの深さ | 128（ルートを含む） | Rust `parse_project` |

超過は `resource_limit`（CLI と同じ種別名）です。ただし、読込時の文字列・深さ・重複キーの超過は `invalid_project` です（Rust の `parse_project` と同じです）。

## 4 検証

- **遷移の照合（正解は Rust CLI）。** `js/test/oracle/generate.py` が `pixel-cli` を実行し、固定の手順と乱数の手順から、操作1手ごとの「前の作品・操作・後の作品・changed」を `js/test/fixtures/oracle/transitions.json` に書きます。操作は、画素（paint・erase）、分割（split・split_region）、細部の破棄（discard）、格子の変更（resolution_set）、レイヤーの追加と削除（layer_add・layer_remove）です。JS のテストは、その前の作品を読み、同じ操作をして、後の作品と JSON で一致し、changed も一致することを確かめます（現在 302 件）。`fill` の遷移は、残りの操作の単位で追加します。
- **PNG の照合。** 最後の状態の `export render` の PNG（11 件）を記録し、`doc.toPng()` のバイト列が CLI の出力と一致することを確かめます（圧縮なしの zlib で、Rust と同じ並びのため一致します）。
- **fixture。** `tests/fixtures/project_json/` の作品（Python/Rust が書いたもの）を読み、書き戻して同じ内容になることを確かめます。
- **旧形式の読込。** 共有の見本 `tests/fixtures/project_json/legacy_refinement_v1.json`（Rust の移行テストと同じ見本）を読み、version 2 で書き戻した結果を、Rust 側の読込結果（`rust/crates/hyper-dot-core/examples/json_compat_fixture.rs` で書き出した正解）と比べます。version の無い単一キャンバス・レイヤー付きの旧形式は、同じ見本から作って確かめます。
- **テスト観点（読込）。** 正常系は、v2 の往復、v1 の移行、version の無い作品の移行、レイヤー付きの旧形式の移行です。異常系は、版（`0`・`3`・`"2"`・`true`・`null`・`2.0`）、重複キー（ネストした中も含む）、深さ 129、末尾の余分な内容、不正な画素・座標・色差分、パッチの重なりと欠落、分割の上限超過、表示画素と子セル情報の不一致、256 MiB 超（UTF-8 のバイト数で判定すること）です。拒否時は例外だけを投げ、既存の作品の状態を変えないことを確かめます。
- **規則の単体テスト。** 分数の計算、編集の規則、検査の拒否（不正な作品の一覧）、レイヤーの追加と削除、格子の変更、分割、塗りつぶし、PNG のチャンク（`test/structure.test.ts`）を個別に確かめます。
- 生成スクリプトの再実行には、`pixel-cli` のビルドが要ります（`cargo build --release -p hyper-dot-cli`）。生成物は再実行で変わる可能性があるため、変えたときは差分を確認します。

## 5 表示の合成

- 表示の寸法（子セルを含む。`nativeResolution`）に、各レイヤーを最近傍で揃え、保存形式の並び（先頭が一番下）の順に重ねます。
- 重ねる式は Rust の `alpha_composite::blend_over` と同じ整数計算です（浮動小数点を使わない）。出力は RGBA の 0〜255 の整数で、背景は透明黒です。
- PNG（`toPng`）は、この合成の結果を使い、IHDR の直後に `dtEd`（解像度・パレット昇順・拡大率 1）を入れます。色数が 65,536 を超えるときは `dtEd` を入れません（CLI と同じ）。圧縮は行わず、圧縮なしの deflate ブロックで書きます（Rust の `stored_zlib` と同じ）。
- PNG の読込（`fromPng`）は、8bit の RGB・RGBA だけを受け付けます。それ以外（8bit 以外、パレット、インターレースを含む）は `usage` で拒否します（`js/src/png.ts` の検査どおりです）。

## 6 配布

- `js/` の `package.json` は `private` です。公開（npm への発行）は、2.2 と 2.3 の読込、8K の計測が済んだあとに行います（[未決事項](#9-未決事項)の 1）。
- 開発の手順: `npm install`、`npm test`（vitest）、`npm run typecheck`、`npm run build`（`dist/` に出力）。

## 7 JavaScript 版の位置づけ

| 版 | 目的 | 関係 |
| --- | --- | --- |
| Rust Core（CLI・GUI） | 正本 | 挙動の基準 |
| WebAssembly 版（[ブラウザ版](web-version.md)） | Rust Core をブラウザで動かす | 同じ Rust の処理 |
| JavaScript 版（本文書） | JS だけで動く部品 | Rust の規則を JS で再実装し、遷移の照合で一致を確かめる |

## 8 未実装と既知の制限

- **未実装（操作）:** レイヤーの名前変更（`layer rename`）・表示の切替（`layer visibility`）・並べ替え（`layer move`）・選択（`layer select`）、子セルの描画（`pixel paint --child`）・折りたたみ（細部の子セルを親へ戻す操作）、`export render` の拡大（`--size`・`--resolution`）。
- **未実装（形式）:** 旧形式（version 1・version なし）の読込（2.3）、読込の厳密な検査（重複キー・深さ・256 MiB、2.2 の 1・2）。PNG 以外の書き出し（非可逆・BMP・JPEG・GIF・WebP）と、PNG 以外の取込は JS の対象外です（[未決事項](#9-未決事項)の 5）。
- **エラー種別名の対応:** Rust CLI の `invalid_region`・`last_layer`・`invalid_layer_name` は、JS では `usage` にまとめています（種別名の集合を増やさないため）。`canvas resolution set` の寸法超過は、Rust では `resource_limit`、JS の `setResolution` では `usage` です（`create` と同じ）。
- **性能:** 保持細部を使う描画・書き出しは、セルごとにパッチを探すため遅いです。1024×1024 の作品で、`toJson` が約 0.9 秒、`toPng` が約 1.4 秒です（測定値）。8K の作品では数十秒以上を見込みます。主な時間は既存の `ResolutionField.render` で、合成の処理は透明な画素を飛ばしています。
- **JSON の重複キー・深さ・入力の上限:** 現行の実装は `JSON.parse` の挙動に従い、重複キーの後の値を採ります。深さと 256 MiB の上限も入れていません。2.2 の 2 で直すまで、Rust Core と異なります。

## 9 未決事項（判断）

各項目の判断と理由です。判断は本文に反映済みか、10 の単位で反映します。

1. **npm への公開。** 判断: 公開します。公開名は `@dot-editor/core` のままにします。ただし、公開は 10 の 2・3（読込の厳密化と 8K の計測）の後に行います。理由: 公開後は読込の仕様を変えにくく、拒否の範囲を後から広げると既存の利用者の作品が開けなくなるためです。実行（`private` を外して発行すること）は、外部へ公開する操作なので、所有者の明示の指示を受けてから行います。
2. **8K の描画・書き出しの速さ。** 判断: 先に計測します（10 の 3）。改善（`ResolutionField.render` の見直し）は、計測の結果が [8K 計測](canvas-size-8k-measurements.md)の基準を超えたときだけ、別の単位にします。理由: 基準を決めずに最適化すると、手戻りと過剰な複雑さが増えるためです。
3. **残りの操作を JS に入れるか。** 判断: 入れます。1操作ずつ、Rust CLI を正解にした遷移の照合（4）が通ってから追加します。順序は、レイヤーの操作（名前変更・表示・並べ替え・選択）、子セルの描画、折りたたみ、拡大の書き出しです。理由: 照合で一致を確かめられる単位に分けると、誤りを早く見つけられるためです。
4. **旧形式のレイヤー付き作品の既定値。** 判断: Rust と同じ既定値を使います（`active_layer` は先頭のレイヤー、`visible` は真）。JS の現行の実装は、この既定値をすでに使っています（`project-json.ts` の `layers[0]` と `visible ?? true`）。Rust の `legacy_layered_version_one_is_migrated_on_load` で、同じ値を確かめます。理由: 正本の Rust と同じ値にすると、3実装で結果が揃うためです。
5. **PNG 以外の形式。** 判断: JS の対象外にします。JS は作品（JSON v2）と PNG（`export render` の既定と取込）だけを扱います。理由: 非可逆・BMP・JPEG・GIF・WebP の符号化を JS に増やすと、実装と検証の量が大きくなり、利用者の需要も確かめられていないためです。需要が出た時点で、別の Issue として設計します。
6. **厳密な JSON 解析器。** 判断: JS に専用の解析器を置き、重複キー・深さ・末尾の余分な内容を Rust と同じく拒否します。理由: 後の値を採る挙動は、利用者の欄を黙って失わせるため、正しさの問題です。`JSON.parse` の後に検査を重ねる案は、重複キーを検出できないため採りません。

## 10 実装の順序と受け入れ条件

依存の順に進めます。各単位は、テストが通り、設計（本文）と一致した時点で完了とします。

1. **旧形式の読込（2.3）。** 対象は `js/src/project-json.ts`、`js/test/project-json.test.ts`（現行の「版が2でない」を、版 1・版なしの移行と、それ以外の拒否に書き換えます）。完了条件: 共有の見本 `legacy_refinement_v1.json` を読み、Rust の読込結果と一致すること。version の無い単一キャンバスとレイヤー付きの旧形式が読めること。依存: なし。
2. **読込の厳密化（2.2 の 1・2）。** 専用の解析器（重複キー・深さ 128・末尾の内容の拒否）と、UTF-8 バイト数の 256 MiB 上限を入れます。完了条件: 4 の「テスト観点（読込）」の異常系がすべて通ること。依存: なし（1 と同じ単位でよい）。
3. **8K の計測。** `js/` で 8192×4096 相当の作品の `toJson`・`toPng` の時間を、[8K 計測の結果](canvas-size-8k-measurements.md)の基準と同じ方法で測ります。完了条件: 結果を本文に書くこと。改善は、結果を見てから別の単位にします（9 の 2）。依存: 1（移行後の作品で測るため）。
4. **残りの操作（9 の 3）。** 1操作ずつ、`js/test/oracle/generate.py` で遷移を増やし、照合を通してから追加します。依存: 1。
5. **npm 公開（9 の 1）。** 所有者の指示のあとに行います。依存: 1・2・3。

テスト観点の対応: 1 は 4 の「旧形式の読込」、2 は 4 の「テスト観点（読込）」の異常系に対応します。

子Issue: 上の各単位の子 Issue は、まだ起票していません。[設計書の書き方](../../doc/ワークフロー/設計書.md)に従い、起票後に対応表へ書き加えます。
