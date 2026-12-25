# 組み込みライブラリ（C ABI・Python・Unity・Godot）の設計

> 目的: Dot Editor の作品操作を、ゲームや業務ソフトに組み込めるライブラリとして提供する方式を決める。C ABI の共有ライブラリは追加の成果物として作り、各ランタイムの部品は、その C ABI に依存せず各言語のネイティブ実装で作る。対象Issueは #197。
> 状態: C ABI の核は実装済み（`rust/crates/hyper-dot-ffi`）。Unity（C#）・Python（`dot_editor_api`、純Python）は実装済み。Godot（GDScript）の部品はリポジトリに実装があるが、Godot 4 エンジンでの確認は未確認。本文の未実装項目は、各節に明記する
> 最終確認日: 2026-12-25
> 関連: [CLI契約](../CLI契約.md)、[機能対等とRust版GUI](gui-parity.md)、[画像形式の対応](image-formats.md)、[リリース配布](release-distribution.md)、[ブラウザ版](web-version.md)、[モバイル版](mobile-version.md)、[Python組み込みライブラリ](python-library.md)、[JavaScript版](js-version.md)、[JVM版](jvm-version.md)

対象: [Issue #197](https://github.com/tomiya7688/dot_editor/issues/197)（組み込みライブラリ全体）、[Issue #199](https://github.com/tomiya7688/dot_editor/issues/199)（Unity の部品）。

## 要約

ゲームや業務ソフトに Dot Editor の作品操作を組み込むため、次の4つを決めています。

1. **C ABI は追加の成果物です。** exe 版（CLI の単体実行ファイル）とは別のアーカイブで配ります。exe には含めません。C ABI を直接呼べる言語（C・C++ など）の利用者が対象です。
2. **各ランタイムの部品は、C ABI に依存しません。** Unity は C#、Godot は GDScript、Python は純Python（`dot_editor_api`）、JVM は Kotlin、JS は JavaScript、Web は WASM で、それぞれ自分の言語のネイティブ実装として作ります。C ABI を P/Invoke や ctypes で呼ぶ部品は作りません。
3. **`unsafe` は `hyper-dot-ffi` の FFI 境界だけに限ります。** Core・CLI・GUI・WASM は `#![forbid(unsafe_code)]` のままです。
4. **同じ作品の規則を複数の実装が持つため、共通の試験データ（作品の操作列と期待する JSON v2・PNG のバイト列）で、実装間の差を検出します。** 差が出たら、正本（Rust Core）に合わせて直します。

Godot 4 の取得先（`downloads.godotengine.org`）への通信がプロキシで止まっているため、Godot のエンジン本体での検証は、まだ行っていません（未確認）。

## 1 現状（リポジトリで確認した事実）

確認日: 2026-12-25（リポジトリのソースと `unity/`・`godot/`・`python` 配下の一覧で確認）。

| 項目 | 現状 | 場所 |
| --- | --- | --- |
| Coreの安全性 | `#![forbid(unsafe_code)]`。FFI は別のクレートに分けている | `rust/crates/hyper-dot-core/src/lib.rs` |
| 安全性の宣言（他のクレート） | CLI・GUI・WASM も `#![forbid(unsafe_code)]` | `rust/crates/hyper-dot-cli/src/lib.rs` ほか |
| FFI の unsafe | `hyper-dot-ffi` だけが `unsafe` を使う（ポインタの検査と変換が中心） | `rust/crates/hyper-dot-ffi/src/` |
| ヘッダ | 手書きの `hyper_dot.h`。関数名は `hd_doc_*`（作品）、`hd_ratio_*`（比率）、`hd_buffer_free`、`hd_last_error` | `rust/crates/hyper-dot-ffi/include/hyper_dot.h` |
| ヘッダと実装の照合 | `tests/abi.rs` が `cc` で `-Werror` の検査と型サイズの照合を行う（`cc` が無ければ飛ばす） | `rust/crates/hyper-dot-ffi/tests/abi.rs` |
| 作品の入出力 | 作品JSON（UTF-8）の読込（`hd_doc_from_json`）と書出（`hd_doc_to_json`） | `rust/crates/hyper-dot-ffi/src/lib.rs` |
| PNG書き出し | `hd_doc_to_png`・`hd_doc_to_png_dot_art`（dtEd付き） | 同上 |
| 上限 | 辺8192・総画素33,177,600（`MAX_DIMENSION`・`MAX_PIXELS`）。Unity 版も同じ値 | [8K設計](canvas-size-8k.md) |
| パニックの捕捉 | **未実装。** `catch_unwind` が FFI の crate に無い（4節の決定は未達） | `rust/crates/hyper-dot-ffi/src/` |
| ABI の版の関数 | **未実装。** `hd_abi_version` はヘッダに無い（5節の決定は未達） | 同上 |
| 文字列の解放関数 | **未実装。** 文字列は `hd_last_error`（ライブラリ所有・解放不要）だけ。`hd_string_free` は無い | 同上 |
| Unity | 実装済み（`unity/`、パッケージ `jp.dot-editor.core` 0.1.0。C# のみ。ネイティブライブラリは無い） | 8.2 |
| Python | 実装済み（`dot_editor_api`。Python 版の実装そのものを import する。C ABI は使わない） | [Python組み込みライブラリ](python-library.md) |
| Godot | GDScript の部品が `godot/addons/dot_editor/core/` にある。試験は `godot/tests/`。エンジン本体での実行は未確認 | 8.1 |
| JS・JVM・Web | 別の設計書で管理（JS は実装済み、JVM は一部実装、Web は WASM） | [JavaScript版](js-version.md)、[JVM版](jvm-version.md)、[ブラウザ版](web-version.md) |
| 配布 | CLI は Windows・macOS・Linux の単体実行ファイルで配布（#38） | [リリース配布](release-distribution.md) |

要点: 本文の旧案（ctypes の Python 部品、GDExtension の Godot 部品）は、前提（各ランタイムは C ABI に依存しない）と、既に実装済みの部品と食い違っていたため、8節と11節で取り下げ・決定しました。

## 2 公開する操作の範囲

### 2.1 初版（入るもの）

| 区分 | 操作 | CLIの対応 | C ABI の関数（実装名） |
| --- | --- | --- | --- |
| 作品 | 新規作成（解像度を指定。上限の内） | `project new` | `hd_doc_new`・`hd_doc_new_ratio` |
| 作品 | 作品JSON v2 の読込（UTF-8 のバイト列から） | 作品の読込 | `hd_doc_from_json` |
| 作品 | 作品JSON v2 の保存（バイト列を返す） | 保存 | `hd_doc_to_json` |
| 画素 | 1画素の描画・消去・塗りつぶし | `pixel paint`・`pixel` | `hd_doc_paint`・`hd_doc_erase`・`hd_doc_fill` |
| 情報 | 解像度・レイヤー数などの取得 | `status` | `hd_doc_width`・`hd_doc_height`・`hd_doc_layer_count` |
| 書き出し | PNG（dtEd付きは色数が上限内の時） | `export render` | `hd_doc_to_png`・`hd_doc_to_png_dot_art`・`hd_doc_render_rgba` |

- 操作の結果は、CLIと同じ意味にします（例: 範囲外は `out_of_bounds`）。
- 一度に多くの画素を変える操作（バッチ）は初版に入れません（[バッチAPI](cli-batch.md)の後で決める）。

### 2.2 初版に入れないもの（判断の記録）

| 操作 | 判断 | 理由 |
| --- | --- | --- |
| レイヤーの並び替え | 第2段階 | 利用例が無く、順序の規則を各ランタイムで揃える作業が増える |
| 画像の取込（`hd_doc_import_image`） | ヘッダにあるが、初版の対象は保留。公開の可否は所有者が決める（未決事項 7） | 画像の復号の規則を C ABI と各ランタイムで二重に持つため |
| 解像度の増減（`hd_doc_resize`・`hd_doc_upscale`・`hd_doc_halve`） | 同上（未決事項 7） | 本文の旧版は「未公開」としていたが、ヘッダには既にある |
| 履歴（`hd_doc_undo`・`hd_doc_redo`） | 公開する。履歴は作品ハンドルが持つ（未決事項 4） | 呼び出し側と二重に履歴を持たないため |
| ファイルを直接開く・保存する関数 | 入れない | 呼び出し側がバイト列を持つ。ファイルの扱いは各環境が行う |

## 3 エラーの返し方

**方式:** 関数の戻り値は整数の状態コードです。番号は一度決めたら変えません（ヘッダの定義が正本です）。

| 項目 | 決定 |
| --- | --- |
| 成功・変更なし | `HD_OK` = 0 |
| 成功・変更あり | 1（編集系の関数の戻り値。ヘッダの注釈どおり） |
| 失敗 | 負の値。`HD_ERR_NULL` = -1（NULLポインタ）、`HD_ERR_ARG` = -2（引数の不正。不正な長さ・不正なUTF-8・範囲外の座標を含む）、`HD_ERR_OP` = -3（操作の失敗。上限超え・存在しないレイヤー名など） |
| 内部エラー（パニック） | 番号は `HD_ERR_INTERNAL` = -4 を末尾に追加する。パニックを境界で捕まえ、この番号に変換する（**未実装**。L-1 で行う） |
| エラーの種別名 | 文字列の種別名（CLIの `error` と同じ語）は、`hd_last_error` が返す文の先頭に入れる。CLIと組み込みで、利用者が同じ語で原因を知れるようにする |
| 説明の文字列 | `hd_last_error()` が、スレッドごとの直前のエラーの説明（UTF-8、ヌル終端）を返す。解放は不要（4節） |

**注記:** 旧案の「1以上は失敗」は、実装（負の値が失敗）と食い違っていたため、この表で訂正しました。

## 4 メモリの所有（確保と解放の規則）

| 対象 | 確保する側 | 解放する方法 | 規則 |
| --- | --- | --- | --- |
| 作品（不透明なハンドル `HdDoc`） | ライブラリ（`hd_doc_new`・`hd_doc_new_ratio`・`hd_doc_from_json`） | `hd_doc_free` | 1つのハンドルは、1回だけ解放する。解放後に使わない。NULL の解放は何もしない |
| バイト列（保存・PNG。`HdBuffer` のポインタと長さ） | ライブラリ（`hd_doc_to_json`・`hd_doc_to_png`・`hd_doc_to_png_dot_art`） | `hd_buffer_free` | 呼び出し側は長さを超えて読まない。同じバッファを2回解放しない |
| 画素の結果（RGBA） | 呼び出し側（`hd_doc_render_rgba` の出力先）。必要な長さを `hd_doc_width`・`hd_doc_height` から求める | 呼び出し側 | 容量（`cap`）を超えて書かない |
| 入力のバイト列・文字列（JSON・色・レイヤー名） | 呼び出し側 | 呼び出し側 | ライブラリは呼び出しの間だけ借りる。保持しない |
| エラーの説明（`hd_last_error`） | ライブラリ（スレッドごとに保持） | 解放は不要。次のエラーで上書きされる | 呼び出し側は、次の呼び出しまでにコピーする |
| 比率の名前（`hd_ratio_preset_name`） | ライブラリ（静的な文字列） | 解放は不要 | 書き換えない |

**スレッド:** 1つのハンドルは、同時に複数のスレッドから使えません（呼び出し側が排他にします）。ライブラリの中に、ハンドルをまたぐ共有の状態は持ちません。エラーの説明だけは、スレッドごとに分けます。

## 5 バージョンと互換の方針

| 項目 | 方針（決定） |
| --- | --- |
| C ABI の版 | `hd_abi_version()` を追加し、主版・副版を返す（**未実装**。L-1 で行う）。主版が違えば、呼び出し側は読み込まない |
| 互換の規則 | 同じ主版の中では、関数を足すことはできる。既存の関数の引数・戻り値・状態コードの番号は変えない |
| 破壊的変更 | 主版を上げる。移行の手順を[リリース配布](release-distribution.md)に書く |
| 作品の形式 | JSON v2 のまま。新しい形式は作らない（[CLI契約](../CLI契約.md)） |
| 状態コードの追加 | 番号を末尾に足す（`HD_ERR_INTERNAL` = -4 のように）。既存の番号は変えない |
| 作品の版と C ABI の版 | 同じリリースに含める。C ABI の版は作品の形式の版とは別に数える |

## 6 CLI（pixel-cli）と各ランタイムの関係

- **Core が正本です。** CLI と C ABI は、同じ `hyper-dot-core` を呼びます。
- 各ランタイムの部品（Unity・Godot・Python・JVM・JS）は、それぞれ自分の言語で作品の規則を持ちます。これは #199 などで決めた方針です。Core を共有しないため、規則の差が出やすくなります。
- その差は、**共通の試験データ**（8節の「共通試験ベクトル」）で検出します。差が出たら、Rust Core の挙動を正本として、その部品を直します。部品ごとに独自の規則を作りません。
- CLI は従来どおり Core を直接呼びます（CLI の契約を変えません）。

## 7 配布方法

| 配布物 | 中身 | 方法（決定） |
| --- | --- | --- |
| C ABI のネイティブライブラリ | 共有ライブラリ（Windows は DLL、macOS は dylib、Linux は so）、ヘッダ、ライセンス | **exe 版とは別のアーカイブ**（例: `dot-editor-cabi-<os>-<cpu>`）。CLI の単体実行ファイルには含めない。検査値と署名の方針は [リリース配布](release-distribution.md)（#55）に従う |
| C ヘッダ | `hyper_dot.h`（手書き。正本）。`tests/abi.rs` が Rust の定義と照合する | アーカイブに同梱する |
| Python | 純Python の `dot_editor_api`。C ABI を含まない | 既存の Python 版の配布に含める（別名の wheel にはしない） |
| Unity（C#） | C# だけの UPM 形式のパッケージ（`unity/`、`jp.dot-editor.core`）。ネイティブライブラリは含まない | 実装済み（0.1.0）。公開先は未決（未決事項 1） |
| Godot（GDScript） | `godot/addons/dot_editor/`。ネイティブのバイナリは含まない | アドオンとして配る。公開先は未決（未決事項 3） |
| JS・JVM・Web | 各設計書に従う | [JavaScript版](js-version.md)、[JVM版](jvm-version.md)、[ブラウザ版](web-version.md) |

## 8 各ランタイムの部品

**共通の原則:** 部品は、C ABI を呼ばず、自分の言語で作品の規則を持ちます。作品の規則は、共通試験ベクトルで Rust Core と照合します。

### 8.1 Godot（GDScript）

- 位置づけ: Godot 製のゲームや制作ツールに組み込むアドオンです。単独の画面アプリは作りません。
- 作り方（実装あり）: `godot/addons/dot_editor/core/` の GDScript（作品・履歴・描画・JSON・PNG・比率）と、`dot_art_view.gd` の表示部品で構成します。GDExtension（C ABI を呼ぶ拡張）は作りません。
- 決定の理由: 前提（Godot は C ABI に依存しない）に従うためです。GDExtension はプラットフォームごとのバイナリが要り、Godot 4 でのビルドと検証が、取得が止まっている今は確認できません。GDScript は追加のバイナリが要らず、Godot が動く環境で動きます。
- 未確認: Godot 4 エンジン本体での試験（`godot/tests/`）の実行。取得が許可されるまで、「実行した」とは書きません（子Issue L-6）。
- 既存の文書との関係: [機能対等とRust版GUI](gui-parity.md)の「Godot版」の記述は、この方針に合わせて見直す必要があります（未決事項 3）。

### 8.2 Unity（パッケージ）

- 位置づけ（実装済み・#199）: Unity に組み込むパッケージです。`unity/` にあり、パッケージ名は `jp.dot-editor.core`、版は 0.1.0、宣言上の対応版は Unity 2021.3 です（`unity/package.json`）。
- 作り方（実装済み）: C# だけで書かれ、ネイティブライブラリを使いません（`HyperDot.Runtime.asmdef` は `noEngineReferences: true`）。C ABI（P/Invoke）は呼びません。作品の規則を `PixelCanvas`・`Project`・`DotArtPng` が持ちます。
- 実装済みの範囲（`unity/Runtime/`）:
  - 作品: 新規作成（辺と総画素数の上限は `Project.MaxDimension` 8192・`Project.MaxPixels` 33,177,600）、JSON v2 の読込（`Project.FromJson`）と書出（`ToJson`）。v1 からの移行を含む
  - 画素: 描画（`Paint`）・消去（`Erase`）・取得（`Sample`）・塗りつぶし（`Fill`。4近傍の同色領域）
  - 細部: 分割（`SplitCell`・`SplitRegion`）、子画素の描画（`PaintChild`）、畳む（`CollapseCell`）、細部の破棄（`DiscardDetail`）。保持・破棄は `DetailPolicy` で選ぶ
  - 解像度: 論理解像度の変更（`SetResolution`）
  - レイヤー: 追加・削除・名前変更・移動・表示切替
  - 履歴: 取り消し・やり直し（`Undo`・`Redo`）
  - 書き出し: PNG（`ExportPng`）、完成絵形式（`ExportDotArtPng`。dtEd付き）。完成絵の読込（`DotArtPng.Read`）は dtEd の情報だけを読みます
  - 画像の取込: `PngReader.Decode`、`ImageFit`、`Project.ImportImage`/`ImportPng`（最上位に「画像」レイヤーを追加。取り消せる）
- 未実装: GUI。
- 確認（事実）: `unity/Tests~/`（xunit、net8.0）の 70 件が通ることを、2026-12-20 に `dotnet test` で確認しました。Unity Editor での動作は未確認です。
- 前提（未確認）: Unity 2021.3 での実際の読込、公開先と配布方法は未確認です（未決事項 1）。

### 8.3 Python（純Python）

- 位置づけ（実装済み）: `dot_editor_api` です。Python 版の実装そのものを `import` して使います。C ABI は使いません。
- 決定: ctypes で C ABI を呼ぶ Python 部品は作りません（旧案の L-3 を取り下げます）。
- 決定の理由: (1) 前提（Python は Python で実装し、C ABI に依存しない）。(2) 既に純Python の部品が実装済みで、二つ目の Python 部品は利用者に選択の迷いを生むだけです。(3) ctypes の部品はプラットフォームごとの共有ライブラリの同梱が要り、配布が増えます。
- 将来、C ABI の利用例として Python から呼ぶ必要が出た場合は、検証用の試験（配布物には含めない）として扱います。

### 8.4 JVM・JavaScript・Web

- JVM（Kotlin）、JavaScript（npm）、Web（WASM）は、それぞれの設計書に従います（[JVM版](jvm-version.md)、[JavaScript版](js-version.md)、[ブラウザ版](web-version.md)）。C ABI を使いません。
- Web は `hyper-dot-wasm` を使います（`#![forbid(unsafe_code)]`）。C ABI と WASM の境界は別に扱います。

### 8.5 共通試験ベクトル（新規の決定）

- 目的: 各実装の作品の規則が、Rust Core と同じであることを確かめます。
- 形式（案）: 操作列（描画・消去・塗りつぶし・レイヤー操作・解像度）と、期待する結果（作品JSON v2 の正規化した内容、PNG のバイト列の検査値）を、1つのデータ（JSON）にまとめます。
- 置き場所（案）: Rust 側のテストデータとして1か所に置き、Unity・Godot・Python・JVM・JS の試験が読みます。
- 決定の理由: 実装が5つ以上あり、規則の差が出やすいためです。個々の実装に期待値を書くと、差の見落としが起きます。
- 未決: 期待値の PNG の比較方法（バイト列の完全一致にするか、画素の一致にするか）。CLI との一致（L-2）はバイト列の完全一致とします。

## 9 初版の範囲と実装の順序

- C ABI の初版（2.1 の操作、3節のエラー、4節の所有規則、5節の版）
- 自動試験: C 言語から呼ぶ試験（`examples/use_from_c.c`）、CLI との出力の一致の試験、メモリ検査（ASan 等）の実行
- 各ランタイムの部品: 既存のものを、共通試験ベクトルで照合する

## 10 子Issueへの分割

| 実装単位 | 対応Issue番号 | 依存Issue | 対象コード/テスト | 完了条件 |
| --- | --- | --- | --- | --- |
| L-1a 名前と版の整理（`hd_abi_version`・`HD_ERR_INTERNAL`・パニック捕捉・ヘッダの照合） | #197（子Issue未起票） | なし | `rust/crates/hyper-dot-ffi/src/`・`include/hyper_dot.h`・`tests/abi.rs` | ヘッダの関数が本文の名前と一致し、パニックが -4 になる試験があり、版の関数が読める |
| L-1b C ABI の残り（レイヤーの並び替えを除く公開範囲の確定。未決事項 7 の結果） | #197（子Issue未起票） | L-1a | `rust/crates/hyper-dot-ffi/` | 公開する関数が2.1・2.2の表と一致する |
| L-2 CLI との一致試験とメモリ検査 | #197（子Issue未起票） | L-1a | `tests/ffi.rs`・`tests/parity.rs`、ASan の実行 | CLIとライブラリの保存・PNG のバイト列が一致し、メモリ検査で漏れと二重解放がない |
| L-5 配布（C ABI のアーカイブ、ヘッダ、検査値、署名） | #197（子Issue未起票） | L-2 | `scripts/`・リリースのワークフロー | リリースの成果物に、ライブラリとヘッダが検査値つきで入り、exe には入らない |
| L-7 共通試験ベクトル（8.5） | #197（子Issue未起票） | L-2 | 新規のテストデータ・各ランタイムの試験 | 5つの実装（Rust・Unity・Godot・Python・JS）が同じ期待値で通る |
| L-6 Godot（GDScript）の実行確認 | #197（子Issue未起票） | Godot 4 の取得 | `godot/tests/` | Godot 4 で試験が通り、サンプルが動く（取得が止まっている間は着手しない） |
| L-4 Unity（C#）パッケージ | #199（実装済み） | なし | `unity/` | 70件が通る（2026-12-20確認）。Unity Editor での確認は未確認 |

依存: L-1a → L-1b・L-2 → L-5・L-7。L-4 と L-6 は C ABI に依存しません。旧案の L-3（Python の ctypes 部品）は取り下げました（8.3）。

**注記:** 上の子Issueは、まだ起票していません（対応Issue番号は「#197（子Issue未起票）」）。[設計書の書き方](../../doc/ワークフロー/設計書.md)の規則に従い、この設計PRを完了する前に起票して、ここの番号を書き換えます。

## 11 未決事項と決定

| 番号 | 事項 | 決定（推奨） | 状態 |
| --- | --- | --- | --- |
| 1 | Unity の対応バージョンと公開先 | 対応版（2021.3）の実機確認を行い、UPM の公開先を決める | 所有者の決定が必要 |
| 2 | Python の配布名と C ABI 版 | 決定: 純Python の `dot_editor_api` のみとする。ctypes 版は作らない（8.3） | 決定済み |
| 3 | Godot の部品と既存の文書 | 決定: GDScript の部品とする（8.1）。[機能対等とRust版GUI](gui-parity.md)の「Godot版」の記述は、所有者の確認の後に直す | 一部は所有者の確認が必要 |
| 4 | 履歴（Undo・Redo）の持ち方 | 決定: 作品ハンドルが履歴を持つ（現在の実装どおり）。呼び出し側は履歴を持たない。二重管理を避けるため | 決定済み |
| 5 | 状態コードの番号の管理 | 決定: ヘッダを正本にし、`tests/abi.rs` が Rust の定義と照合する（現在の実装どおり） | 決定済み |
| 6 | 静的リンクと動的リンク | 動的ライブラリ（DLL・dylib・so）を第1候補にする。iOS での制約は、モバイル版の設計（[モバイル版](mobile-version.md)）と合わせて実装時に確認する（未確認） | 推奨を採用、iOS は未確認 |
| 7 | ヘッダにある未公開の関数（取込・解像度の増減） | 公開するか決める。推奨: 試験が揃うまでは「実験的」と注釈し、版の互換の対象から外す | 所有者の決定が必要 |
| 8 | C ABI の利用者と配布の優先度 | 利用者（どの言語・どの環境が C ABI を必要とするか）を決めてから、L-5 の優先度を決める | 所有者の決定が必要 |

## 12 テスト観点

| 観点 | 確かめ方 | 種別 |
| --- | --- | --- |
| 状態コードの番号 | ヘッダの定義と Rust の定数の照合（`tests/abi.rs`）。`cc -Werror` で検査 | 自動 |
| NULL・不正な長さ・不正な UTF-8 | 各関数に NULL を渡し、`HD_ERR_NULL`・`HD_ERR_ARG` が返る | 自動（L-1a） |
| 範囲外・上限超え | 範囲外の座標（`HD_ERR_OP`）、辺8192超・総画素超え（上限の値を照合） | 自動 |
| パニックの捕捉 | テスト用の経路でパニックを起こし、`HD_ERR_INTERNAL` が返り、プロセスが落ちない | 自動（L-1a） |
| エラーの説明のスレッドごとの分離 | 2つのスレッドで別のエラーを起こし、説明が混ざらない | 自動 |
| 所有（二重解放・解放後の使用） | ASan・valgrind で実行。`hd_buffer_free` の二重呼び出しを試験の対象外にし、呼び出し規則に書く | 自動（L-2）。ツールが無い環境は未確認と書く |
| CLI との一致 | 同じ操作列を CLI と C ABI で行い、JSON v2 と PNG のバイト列が完全に一致する | 自動（L-2） |
| 共通試験ベクトル | 5つの実装が同じ期待値で通る | 自動（L-7） |
| unsafe の境界 | `unsafe` が `hyper-dot-ffi` 以外の crate に無いことを検査する（grep ではなく、crate ごとの `forbid` の有無で確かめる） | 自動（L-1a に追加） |
| 配布物の中身 | exe のアーカイブに C ABI のライブラリが入らず、C ABI のアーカイブにヘッダと検査値が入る | 自動（L-5） |
| Unity・Godot の実行 | Unity Editor・Godot 4 エンジンで試験と表示を確かめる | 人が行う確認（未確認） |

## 参照

- CLIの契約（エラーの種別名・終了値）: [CLI契約](../CLI契約.md)
- 画像形式と dtEd: [画像形式の対応](image-formats.md)
- 配布の仕組み: [リリース配布](release-distribution.md)
- 上限の値: [作品サイズを8Kまで広げる設計](canvas-size-8k.md)
- Python の部品: [Python組み込みライブラリ](python-library.md)
