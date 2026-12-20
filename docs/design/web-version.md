# ブラウザ版（WebAssembly）の設計

> 目的: Rust版GUI（egui）の画面をブラウザで動かし、Rust Coreを WebAssembly として使う方式を決める。対象Issueは #196。
> 状態: 設計案
> 最終確認日: 2026-12-18
> 関連: [機能対等とRust版GUI](gui-parity.md)、[作品サイズを8Kまで広げる設計](canvas-size-8k.md)、[GUI操作性](gui-usability.md)、[画像形式の対応](image-formats.md)、[CLI契約](../CLI契約.md)

対象: [Issue #196](https://github.com/tomiya7688/dot_editor/issues/196)。この文書は設計のみです。実装・計測はまだ行っていません。

## 要約

Rust Core（`hyper-dot-core`）を WebAssembly（wasm32）にビルドし、Rust版GUI（`hyper-dot-gui`、egui / eframe）の画面をブラウザで動かします。作品の保存と読込は、ブラウザのストレージに頼らず、JSON v2 のファイルを**ダウンロードとアップロード**で出し入れします。パレットの保存だけはブラウザのストレージ（IndexedDB）を使い、デスクトップ版と同じ形式（`dot-editor-palettes` 版1）で書き出し・読込もできるようにします。

主な決定:

- 対応ブラウザは、デスクトップ版の直近2世代の Chrome・Edge・Firefox・Safari とします（スマホのブラウザは[モバイル版](mobile-version.md)で扱います）。
- **ブラウザのサイズ上限は、デスクトップ版の既定（4160 MiB）をそのまま使えません。** wasm32 の線形メモリは最大4 GiB（4096 MiB）で、既定値の4160 MiBはこれを超えます。さらに実際の上限はブラウザと端末により低くなる可能性があります。Web版の既定と上限は、実測してから決めます（子Issue W-6）。
- 初版の範囲は「描画・消去・取り消し・色とパレット・作品の読込と保存・PNG書き出し」です。取込（PNG読込 #148）と、レイヤーの操作は後の段階にします。

## 1 現状（リポジトリで確認した事実）

| 項目 | 現状 | 場所 |
| --- | --- | --- |
| Rust Coreの依存 | serde、serde_json、image（BMP・JPEG・GIFのみ）、gif、image-webp。C言語の依存はない | `rust/crates/hyper-dot-core/Cargo.toml` |
| Coreの安全性 | `#![forbid(unsafe_code)]` | `rust/crates/hyper-dot-core/src/lib.rs` |
| Coreのファイル入出力 | `std::fs` を使うのは `palette_store.rs` の1か所だけ | `rust/crates/hyper-dot-core/src/palette_store.rs` |
| 作品JSONの入出力 | `LayeredCanvas::to_json` と `from_json` が文字列を扱う（ファイルに触れない） | `rust/crates/hyper-dot-core/src/`（レイヤー付きの作品） |
| PNG書き出し | `Raster::to_png`（dtEdなし）と `Raster::to_png_with_dot_art`（dtEdあり）が、メモリ上でバイト列を作る | [画像形式の対応](image-formats.md) |
| GUIのファイル入出力 | `session.rs` の `load`（`std::fs::read_to_string`）と `write_atomically`（一時ファイルへ書いて置き換え）。作品の保存・読込はこの2つを通る | `rust/crates/hyper-dot-gui/src/session.rs` |
| GUIのパレット | 保存・読込・削除を `main.rs` から呼ぶ（`save_palette`・`reload_saved_palettes` など）。設定フォルダのファイルを使う | `rust/crates/hyper-dot-gui/src/main.rs` |
| 上限（現在） | 辺4096、総画素数4,194,304。8K化（#181）は設計案で、未実装 | [8K設計](canvas-size-8k.md) |
| 既定のメモリ上限（設計案） | 4160 MiB（画素数 1,090,519,040）。辺8192・総画素数33,177,600 | [8K設計](canvas-size-8k.md) |
| 作品JSONの読込上限 | 文字列 256 MiB（`parse_project`） | `project_json_import.rs` |
| 取込 | PNG読込（#148）は未実装 | [CLI契約](../CLI契約.md) |
| GUIの第1段階 | 描画・消去・取り消し・やり直し・JSON v2の保存と読込・PNG書き出し・パレット保存を実装済み。実機の操作確認は未実施 | [機能対等とRust版GUI](gui-parity.md) |

要点: Coreはファイルに触れない部分がほとんどで、作品の読込と書出しは文字列とバイト列で行えます。そのため、ブラウザ版の主な作業は「ファイル入出力をGUIの外へ出すこと」と「wasm向けの画面の組み立て」です。

## 2 対応ブラウザ

| 項目 | 決定（推奨） | 理由 |
| --- | --- | --- |
| 対象 | デスクトップの Chrome・Edge・Firefox・Safari の直近2世代 | 利用者が多く、WebAssemblyと描画（WebGL2等）を標準で持つ |
| 対象外 | 古いブラウザ、Internet Explorer、スマホのブラウザ（モバイル版の文書で扱う） | 保守の範囲を決める。スマホは指の操作が別の設計になる |
| 描画の要件 | eframe の Web 向けの既定（WebGL2 かWebGPU）に従う。必要な要件は実装時に eframe の版で確認する | 推測で書かないため。確認が必要 |

ブラウザごとの差（ダウンロードの扱い、ストレージの容量と永続化）は、子Issue W-3 とW-5 で実機確認します。

## 3 保存先と作品の出し入れ

### 3.1 作品（JSON v2）

| 操作 | 方法 | 理由 |
| --- | --- | --- |
| 保存 | JSON v2 の文字列を Blob にし、ダウンロード（`art.json`）にする | どのブラウザでも同じ動きにできる |
| 読込 | ファイル選択（`<input type="file">`）またはドラッグ＆ドロップで、JSON v2 を読む | 標準の仕組みで動く |
| 上書き保存 | 初版は行わない（ダウンロードは常に新しいファイル） | 上書きの権限をブラウザから得るには、ブラウザ固有の API が要るため |

- 形式は既存の JSON v2 のまま（[CLI契約](../CLI契約.md)の「保存形式」）。Web版で保存した作品を `pixel-cli` で読めること、逆も成り立つことを子Issue W-7 で確認します。
- 読込の上限は、デスクトップ版と同じ文字列256 MiBです。ただし、ブラウザでは読込の途中で文字列の複製が増えるため、実際の上限はさらに低くなる可能性があります（W-6で測ります）。
- ブラウザ内の「自動退避（最後の作品を残す）」は初版には入れません（未決1）。
- File System Access API（ファイルを上書きできる API）は、一部のブラウザにしかありません。初版では使わず、後で任意の機能として足す案にします。

### 3.2 パレット

- 保存先: ブラウザの IndexedDB（非同期で使え、容量はブラウザの仕組みに従う）。作品の中には入れません。
- 形式と制限は、デスクトップ版と同じ `dot-editor-palettes` 版1（[GUI操作性](gui-usability.md)の「2 パレットの保存」）。名前は1〜40文字、同じ名前は1つ、1パレットは1〜64色、保存は50件まで、1 MiB以下です。
- 他の版との行き来: パレットを `palettes.json` として**ダウンロード・アップロードできる**ようにします。IndexedDB は端末のブラウザの中にしか残らないため、この出し入れで移せるようにします。
- 読込に失敗した時は、既存のデータを消さず、標準パレットで動きます（デスクトップ版と同じ）。

### 3.3 永続化の要求

IndexedDB のデータは、ブラウザが容量を足りなくした時に消えることがあります。永続化を要求する API（`navigator.storage.persist()`）を使えるかは、ブラウザごとに異なるため、実機で確認します（W-5）。

## 4 サイズ上限（ブラウザでの注意）

| 項目 | デスクトップ版（設計案） | Web版 |
| --- | --- | --- |
| 辺・総画素数 | 辺8192以下、総画素数33,177,600以下（固定） | 同じ固定値（Coreを共有するため） |
| メモリの合計上限（設定） | 既定4160 MiB、下限128 MiB、上限16 GiB | **既定は未決（推奨: 実測まで1024 MiB）**、上限は推奨2048 MiB |

**注意点（事実）:**

1. wasm32 の線形メモリは最大4 GiB（4096 MiB）です。既定の4160 MiB（4,362,076,160 バイト）はこれを超えるため、Web版で既定値のまま使うと、確保できない作品が出ます。
2. 4 GiB に近い量を取ると、ブラウザのタブが落ちることがあります（ブラウザごとの実効上限は、実測が必要です。ここでは数値を書きません）。
3. 画素のデータは RGBA で、8K 1枚は約126.6 MiB です（[8K設計](canvas-size-8k.md)の3.1）。作品全体の上限を超えないように、Web版の上限は、デスクトップ版より低く設定します。
4. 作品JSON の読込は、文字列を作り、解析し、画素を作るため、同じ作品の量の数倍を一時的に使います。この分も上限の見積もりに含めます。

**推奨:** Web版の既定は、実測までは1024 MiB とします。設定の上限は、wasm32 の4 GiB に余裕を残すため2048 MiB とします。どちらも、子Issue W-6 のブラウザごとの計測で決め直します。設定の値は、デスクトップ版と同じ設定の仕組みを使いますが、Web版だけ別の既定値を持ちます。

## 5 ファイルの書き出し

| 形式 | 初版 | 方法 |
| --- | --- | --- |
| PNG（dtEd付き・完成絵形式） | 対象 | `to_png_with_dot_art` のバイト列をダウンロード（`art.png`） |
| PNG（dtEdなし） | 対象外（色数が上限を超える時の既定の挙動はCoreが決める） | 同上 |
| BMP・JPEG・GIF・WebP | 対象外（後の段階） | Coreの符号化を使えば可能。ブラウザ上の見た目の確認と合わせて別Issue |

- 書き出し時の色数が65,536を超えると、Coreは dtEd なしのPNGを書きます（[画像形式の対応](image-formats.md)）。Web版でもこの規則に従います。
- 書き出しは、作品の画素を変えません。

## 6 初版の範囲

**入る:**

- 新規作成（解像度の指定。Web版の上限の内）
- 描画（左ボタン）・消去（右ボタン）・取り消し・やり直し
- 色（任意の色）とパレット（標準の14色、保存済みパレットの保存・読込・削除）
- 作品JSON v2 の読込と保存（ダウンロード・アップロード）
- PNG書き出し（dtEd付き）

**入らない（後の段階）:**

- レイヤー操作（デスクトップ版の第2段階と同じ順）
- PNG・BMP・JPEG・GIF・WebP の取込（#148の完了後）
- 塗りつぶしと、画素数の増減（[GUI操作性](gui-usability.md)の3。Web版で入れるかは、デスクトップ版の完了後に決める）
- オフライン動作（PWA化）、自動退避、ブラウザの共有機能
- スマホ・タブレットの操作（[モバイル版](mobile-version.md)）

## 7 実装の分割案（子Issue）

| 子Issue | 内容 | 完了の条件 |
| --- | --- | --- |
| W-1 | Coreのwasm32ビルド検査（CIの追加）。`palette_store.rs` のファイル入出力を、Core の外へ出すか、wasmでは使わない形にする | `cargo build --target wasm32-unknown-unknown` が通り、既存のテストが変わらず通る |
| W-2 | 作品とパレットの入出力を、画面から差し替えられる形にする（デスクトップは従来の挙動のまま） | 既存のデスクトップのテストが通り、入出力の差し替えを単体テストで確認できる |
| W-3 | Web版の骨組み（eframe の Web 向けビルド、ローカルでの起動、静的ファイルとしての配布） | 対応4ブラウザで画面が出て、キャンバスに描ける（手動確認の記録） |
| W-4 | 作品の読込・保存（JSON v2 のアップロード・ダウンロード）とPNG書き出し（dtEd） | 保存したJSONを `pixel-cli` で読め、PNGが開ける |
| W-5 | パレットの保存（IndexedDB）、パレットのダウンロード・アップロード、永続化の要求 | デスクトップ版と同じ `palettes.json` を両方向に読める |
| W-6 | ブラウザごとのメモリ計測と、Web版の既定・上限の決定 | 計測結果の表を[8K設計](canvas-size-8k.md)に追記し、既定値を決める |
| W-7 | デスクトップ版との互換テスト（Web版で保存したJSONをCLIで読む。CLIで保存したJSONをWeb版で開く） | 互換テストがCIで通る |
| W-8 | ブラウザの自動試験（ヘッドレスで描画→保存→読込）と、Web版の手動確認の手順 | 自動試験が通り、手順の記録がある |

依存: W-1 → W-2 → W-3 → W-4 の順。W-5 は W-2 の後。W-6 は W-3 の後。W-7 と W-8 は W-4 の後。

## 8 未決事項（推奨付き）

1. **自動退避（作品をブラウザに残す）を初版に入れるか。** 推奨: 入れない。上書きとブラウザの容量の扱いを決めてから、後の段階で足す。
2. **File System Access API（上書き保存）を使うか。** 推奨: 初版では使わない。対応していないブラウザでは、ダウンロードの保存と同じ動きにする。
3. **Web版の既定のメモリ上限。** 推奨: 実測（W-6）まで1024 MiB、設定の上限2048 MiB。
4. **パレットの保存先。** 推奨: IndexedDB。`palettes.json` の出し入れを併用する。
5. **配布先（静的ホスティング）。** 推奨: 静的ファイルとして配布できる形にし、公開先は所有者が決める。公開には、利用者の情報や認証情報を含めない。
6. **PNG取込を初版に入れるか。** 推奨: 入れない（#148の完了後に追加）。
7. **Coreのwasm化で、`palette_store.rs` を分けるか、wasmの時だけ別の実装にするか。** 推奨: Coreからファイル入出力を外し、入出力は画面側の層で行う（デスクトップでの挙動は変えない）。

## 参照

- 機能の対応表と第1段階の範囲: [機能対等とRust版GUI](gui-parity.md)
- 上限の値と計算: [作品サイズを8Kまで広げる設計](canvas-size-8k.md)
- パレット保存の形式: [GUI操作性](gui-usability.md)（2 パレットの保存）
- 作品の保存形式: [CLI契約](../CLI契約.md)（保存形式と保存の安全性）

## W-3 の実装（ブラウザでのGUI）

`hyper-dot-gui` は `wasm32-unknown-unknown` でもビルドできます。入口は `src/web.rs`（wasm32 のときだけ）で、eframe の `WebRunner` が `web/index.html` の `canvas#hyper_dot_canvas` に画面を載せます。ファイル入出力の差し替え（W-2 の trait）は次のとおりです。

| 操作 | Web版の動き |
| --- | --- |
| 作品の保存 | JSON v2 をメモリ上の仮想ファイル（`MemoryStore`）へ書き、同じ内容をダウンロードする |
| 作品の読込 | ブラウザへJSONファイルをドラッグ＆ドロップ。内容を仮想ファイルに置いて読み込む |
| パレット | 仮想ファイルに保存し、localStorage（鍵 `hyper-dot-palettes`）へ写す。起動時に戻す。同名・件数の規則はCoreの `upsert_palette` と `remove_palette` を共有する |

- 範囲外（残り）: PNG書き出しのダウンロード（W-4）、IndexedDB、`palettes.json` の出し入れ、メモリ上限の Web 向け既定（W-6）。
- ビルド確認: `cargo build -p hyper-dot-gui --target wasm32-unknown-unknown`（`rustup target add wasm32-unknown-unknown` が必要）。
- ブラウザ用の成果物は、[Trunk](https://trunkrs.dev/) を使う場合 `rust/crates/hyper-dot-gui/web` で `trunk serve`（またはwasm-bindgen-cliで接着コードを作り、`index.html` から読む）。Trunk は未導入の環境では未確認です。

## 組み込みライブラリ（hyper-dot-wasm）の範囲

Rust版GUIのWeb配布とは別の成果物として、`rust/crates/hyper-dot-wasm` を作りました。他のWebアプリやNode.jsが、WebAssemblyモジュールとして編集機能を呼べます。safe Rustのままで、`#![forbid(unsafe_code)]` を保ちます。

- 公開する操作（JavaScriptの名前）: 作成（`new Project(w, h)`）、`fromJson`・`toJson`、`width`・`height`、`paint`・`erase`・`fill`、`undo`・`redo`、`addLayer`・`selectLayer`・`removeLayer`・`setLayerVisible`・`layerNames`、`setResolution`、`renderRgba`、`toPng`。
- 公開しないもの（Coreが持つが、この版では対象外）: レイヤーの名前変更・並べ替え、細部（子セル）の編集、画像の取込、PNG以外の書き出し、dtEd付きPNG。
- 構成: 処理本体は JS に依存しない `session.rs`（ネイティブで単体試験できる）、wasm-bindgenの包みは `lib.rs`。エラーは JS の例外になります。
- 確認: `rust/crates/hyper-dot-wasm/examples/build_node.sh` が wasm をビルドし、wasm-bindgen-cli（`Cargo.lock` と同じ版）でNode用の接着コードと `.d.ts` を作り、`node_test.mjs` で操作と型定義を確かめます。ブラウザでの実行は未確認です。
- サイズ上限はCoreと同じです。上の「4 サイズ上限」の注意（wasm32の4 GiB）がそのまま当てはまります。

## 後続の版（#200・#201）

最初の版は WebAssembly（この文書の方式）で作ります。JavaScript だけで動く版（#200）は[JavaScript版の設計](js-version.md)に従い、初版を実装済みです。JVM 版（#201）は後から用意します。Issue の段階で、設計は未作成です。JavaScript 版は、この文書の動作の基準（保存形式 JSON v2 と見本ファイル）に合わせます。
