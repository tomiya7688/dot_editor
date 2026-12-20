# 組み込みライブラリ（C ABI・Python・Unity・Godot）の設計

> 目的: Dot Editor の Rust Core を、他のソフトウェアから呼べる共有ライブラリ（C ABI）として公開し、その上に Python・Unity（C#）・Godot の部品を置く方式を決める。対象Issueは #197。
> 状態: C ABI の核は実装済み（`rust/crates/hyper-dot-ffi`）。Unity の部品は実装済み（`unity/`。C# だけで動き、C ABI は使わない。#199）。Python（C ABI 版）・Godot の部品は設計案
> 最終確認日: 2026-12-20
> 関連: [CLI契約](../CLI契約.md)、[機能対等とRust版GUI](gui-parity.md)、[画像形式の対応](image-formats.md)、[リリース配布](release-distribution.md)、[ブラウザ版](web-version.md)、[モバイル版](mobile-version.md)

対象: [Issue #197](https://github.com/tomiya7688/dot_editor/issues/197)（C ABI と Python・Godot の部品）、[Issue #199](https://github.com/tomiya7688/dot_editor/issues/199)（Unity の部品）。C ABI の核は `rust/crates/hyper-dot-ffi` に実装済みです（下の「実装済みの範囲」）。Unity の部品は `unity/` に実装済みです（8.2）。Python（C ABI 版）・Godot の部品と計測は未実装です。

## 要約

Rust Core（`hyper-dot-core`）を、**C ABI の共有ライブラリ**として公開します。その上に、各環境向けの薄い部品を置きます。

- 共通の層: C ABI（同じ Core を呼ぶ層。ここが正本の入口）。
- 組み込み先の第1候補は **Godot（アドオン）** と **Unity（パッケージ）** です。どちらも「自分のゲームや制作ツールに組み込んで使う部品」として作ります。単独のアプリではありません。
- Python のラッパーは、C ABI を ctypes で呼ぶ薄い層にします。既存の Python 版（参照実装）とは別の配布物にします。
- CLI（`pixel-cli`）と C ABI の組み込みライブラリは、同じ Core を使います。処理の二重実装はしません。ただし Unity 版（#199）は例外で、C ABI を使わず、作品の規則を C# で実装しています（8.2）。
- 初版の範囲は「作品の作成・読込・保存（JSON v2 のバイト列）、画素の描画・消去・取得、PNG書き出し（dtEd付き）」です。

**Godot 4 の取得の現状（事実）:** Godot 4 の取得先（`downloads.godotengine.org`）への通信がプロキシで止まっているため、Godot 4 のエンジン本体を使った検証は、まだ行っていません。Godot向けの部品は、この取得が許可されてから作ります（子Issue L-6の前提）。

## 1 現状（リポジトリで確認した事実）

| 項目 | 現状 | 場所 |
| --- | --- | --- |
| Coreの安全性 | `#![forbid(unsafe_code)]`。C ABI の公開には、FFI層（別のクレート）で `unsafe` が要る | `rust/crates/hyper-dot-core/src/lib.rs` |
| CLIの安全性 | `hyper-dot-cli` も `#![forbid(unsafe_code)]` | `rust/crates/hyper-dot-cli/src/lib.rs` |
| ワークスペース | `hyper-dot-core`・`hyper-dot-cli`・`hyper-dot-gui` の3クレート | `rust/Cargo.toml` |
| 作品の入出力 | 作品JSONは文字列で読み書きできる（`LayeredCanvas::from_json` と `to_json`） | `rust/crates/hyper-dot-core/src/` |
| PNG書き出し | `to_png` と `to_png_with_dot_art` がメモリ上でバイト列を作る | [画像形式の対応](image-formats.md) |
| エラーの種別名 | CLIは `error` に `usage`・`out_of_bounds`・`file_not_found`・`invalid_project`・`file_exists`・`invalid_resolution` などを返す（変えない契約） | [CLI契約](../CLI契約.md)「出力と終了値」 |
| 終了値 | 0（成功）・1（実行時の失敗）・2（使い方の誤り） | 同上 |
| 上限 | 辺8192・総画素数33,177,600（`raster.rs` の `MAX_DIMENSION`・`MAX_PIXELS`）。Unity 版も同じ値（`Project.MaxDimension`・`Project.MaxPixels`） | [8K設計](canvas-size-8k.md) |
| Unity | 実装済み（`unity/`、パッケージ `jp.dot-editor.core` 0.1.0。C# のみ。ネイティブライブラリは無い） | 8.2 |
| Python版 | 参照実装として維持（製品の正本はRust） | [開発予定](../開発予定.md)「実装の正本」 |
| 配布 | CLIはWindows・macOS・Linuxの単体実行ファイルで配布（#38） | [リリース配布](release-distribution.md) |
| Godot | 組み込み部品として作る方針。Godot 4 の取得が止まっている | 本文の「要約」 |

要点: Core は安全なRustだけで書かれています。C ABI は別のクレートに分け、そこだけ `unsafe` を許す形にすると、Core の安全性の宣言を保てます。

## 実装済みの範囲（hyper-dot-ffi）

安全な Rust 本体とは別の成果物（共有・静的ライブラリ）です。`unsafe` を許すのはこの crate だけで、他の crate は `#![forbid(unsafe_code)]` のままです。ヘッダは手書きの `include/hyper_dot.h`、C の利用例は `examples/use_from_c.c` です。

- 作品: 作成・解放・幅と高さ、JSON（UTF-8）の読込と書出、PNG書出、RGBA8の描画結果の取得
- 画素: 描画・消去・塗りつぶし
- 履歴: 取り消し・やり直し（呼び出し側の履歴に依らず、作品が持つ履歴を使う）
- レイヤー: 追加・削除（NULL名は選択中）・選択・表示切替・数の取得
- 解像度: 論理解像度の変更（2倍・半分は未公開）
- エラー: 戻り値は 1=変更あり、0=変更なし、負=エラー（-1 NULL、-2 引数、-3 操作の失敗）。文は `hd_last_error`（スレッドごと）
- 所有: 書出のバッファは `hd_buffer_free` で解放する
- 自動試験: Rust側の結合試験に加え、`tests/abi.rs` が C コンパイラ（`cc`）でヘッダを `-Werror` で検査し、型サイズと定数を Rust と照合します（`cc` が無い環境では飛ばします）

dtEd付きPNG、レイヤーの並び替え、画像の取込は未公開です。

## 2 公開する操作の範囲

### 2.1 初版（入るもの）

| 区分 | 操作 | CLIの対応 |
| --- | --- | --- |
| 作品 | 新規作成（解像度を指定。上限の内） | `project new` |
| 作品 | 作品JSON v2 の読込（バイト列から） | `project` の読込 |
| 作品 | 作品JSON v2 の保存（バイト列を返す） | 保存 |
| 画素 | 1画素の描画・消去・色の取得 | `pixel paint`・`pixel` |
| 情報 | 解像度・レイヤー数などの状態の取得 | `status` |
| 書き出し | PNG（dtEd付き。色数が上限を超えるとdtEdなし） | `export render` |

- 操作の結果は、CLIと同じ意味にします（例: 範囲外は `out_of_bounds`）。
- 一度に多くの画素を変える操作（バッチ）は初版に入れません（[バッチAPI](cli-batch.md)の後で決める）。

### 2.2 初版に入れないもの

- レイヤーの並び替え（第2段階。追加・削除・表示切替は実装済み）
- 画像の取込（PNG読込）。Rust CLI の `import image` は #148 で実装済みだが、C ABI への公開は未定
- 解像度の増減（2倍・半分）。Undo・Redo は C ABI に実装済み（「実装済みの範囲」の履歴）だが、呼び出し側の履歴との扱いは未決（未決事項 4）
- ファイルを直接開く・保存する関数（呼び出し側がバイト列を持つ。ファイルの扱いは各環境の部品が行う）

## 3 エラーの返し方

**方式:** 各関数は、結果の戻り値（整数の状態コード）を返します。状態コードは、列挙型として固定の番号を持ちます。詳しい文字列は、別の関数で取り出します。

| 項目 | 決定 |
| --- | --- |
| 状態コード | 0 = 成功。1以上は失敗。番号は一度決めたら変えない |
| エラーの種別名 | CLIの `error` と同じ文字列（`out_of_bounds`、`invalid_project` など）を使う。CLIと組み込みで、利用者が同じ語で原因を知れるようにする |
| 説明の文字列 | `hd_last_error_message()` が、スレッドごとの直前のエラーの説明（UTF-8）を返す。ヌル終端の文字列で、解放の規則は3節の所有規則に従う |
| パニック | Rust側の `panic` を境界で捕まえ、「内部エラー」の状態コードに変換する。パニックをC側へ伝えない |
| 不正な入力 | ヌルポインタ・不正な長さ・不正なUTF-8は、「使い方の誤り」の状態コードにする（CLIの終了値2に対応） |

## 4 メモリの所有（確保と解放の規則）

| 対象 | 確保する側 | 解放する方法 | 規則 |
| --- | --- | --- | --- |
| 作品（不透明なハンドル） | ライブラリ（`hd_canvas_new` または `hd_canvas_open`） | `hd_canvas_free` | 1つのハンドルは、1回だけ解放する。解放後に使わない |
| 文字列（ライブラリが返すもの） | ライブラリ | `hd_string_free` | 呼び出し側は中身を書き換えない |
| バイト列（保存・PNG） | ライブラリ（`hd_buffer` 構造体: ポインタと長さ） | `hd_buffer_free` | 呼び出し側は長さを超えて読まない |
| 入力のバイト列（JSON・色など） | 呼び出し側 | 呼び出し側 | ライブラリは呼び出しの間だけ借りる。保持しない |
| エラーの説明 | ライブラリ（スレッドごとに保持） | 次のエラーで上書きされる。解放は不要 | 呼び出し側は、次の呼び出しまでにコピーする |

**スレッド:** 1つのハンドルは、同時に複数のスレッドから使えません（呼び出し側が排他にします）。ライブラリの中に、ハンドルをまたぐ共有の状態は持ちません。エラーの説明だけは、スレッドごとに分けます。

## 5 バージョンと互換の方針

| 項目 | 方針（推奨） |
| --- | --- |
| ライブラリの版 | 作品の保存形式（JSON v2）とCLIの契約と、同じ版の番号を使う（同じリリースに含める） |
| C ABI の版 | `hd_abi_version()` が、主版・副版の番号を返す。主版が違えば読み込まない |
| 互換の規則 | 同じ主版の中では、関数を足すことはできるが、既存の関数の引数・戻り値・状態コードの番号は変えない |
| 破壊的変更 | 主版を上げる。移行の手順を[リリース配布](release-distribution.md)に書く |
| 作品の形式 | JSON v2 のまま。新しい形式は作らない（[CLI契約](../CLI契約.md)） |
| 状態コードの追加 | 番号を末尾に足す。既存の番号は変えない |

## 6 CLI（pixel-cli）との関係

- CLIと C ABI の組み込みライブラリは、**同じ `hyper-dot-core` を呼びます**。処理の正本は Core です。Unity 版は C ABI を使わず、C# で同じ規則を実装しています（8.2。例外として扱う）。
- CLIは、ライブラリの入口（C ABI）を使わず、従来どおり Core を直接呼びます（CLIの契約を変えない）。
- 作品の読込・保存・PNG書き出しの結果は、CLIとライブラリで同じバイト列になることを確認します（子Issue L-2）。
- 処理の差が出た時は、Core の不具合として直します。CLIかライブラリのどちらかに別の処理を書きません。

## 7 配布方法

| 配布物 | 中身 | 方法（推奨） |
| --- | --- | --- |
| ネイティブライブラリ | Windows（DLL）・macOS（dylib）・Linux（so）の各OS・CPU | 既存のリリース（#38）と同じ仕組み（ビルド・アーカイブ・検査値・署名の方針 #55）に載せる |
| C ヘッダ | 関数・構造体・状態コードの宣言 | ヘッダを自動生成する（生成の手順はCIで検査する） |
| Python | ctypes で C ABI を呼ぶ薄い層と、同梱のネイティブライブラリ | OSごとのwheelとして配る。既存の Python 版（参照実装）とは別の名前にする（未決事項 2） |
| Unity（C#） | C# だけの UPM 形式のパッケージ（`unity/`、`jp.dot-editor.core`）。ネイティブライブラリは含まない | 実装済み（0.1.0）。公開先の決定は未決（未決事項 1） |
| Godot（アドオン） | GDExtension（Godotの拡張の仕組み）で、同じ C ABI を呼ぶ部品 | Godot 4 の取得が止まっているため、Godot向けの配布は未決（未決事項 3） |

## 8 Godot と Unity の部品

**組み込み先の考え方:** Godot版と Unity版は、どちらも「自分のゲームや制作ツールに組み込んで使う部品」です。単独のアプリではありません。Godot版は、共通の C ABI の上に薄い部品を置きます（部品の中で画素の計算や保存の規則を持ちません）。Unity版は C ABI を使わず、C# だけで作品の規則を持ちます（8.2）。

### 8.1 Godot（アドオン）

- 位置づけ: Godot製のゲームや制作ツールに組み込むアドオンです。単独の画面アプリは作りません。
- 作り方（案）: C ABI を呼ぶ GDExtension（Godotの拡張の仕組み）を作り、その上に、GDScriptから使える操作の名前を置きます。
- 前提: Godot 4 の取得先が止まっているため、エンジン本体で動かす検証は、まだできません。取得が許可されるまで、この部品は実装しません（子Issue L-6）。
- 既存の文書との関係: [機能対等とRust版GUI](gui-parity.md)の「Godot版」の記述は、この文書の方針に合わせて見直す必要があります（未決事項 3）。

### 8.2 Unity（パッケージ）

- 位置づけ（実装済み・#199）: Unity に組み込むパッケージです。`unity/` にあり、パッケージ名は `jp.dot-editor.core`、版は 0.1.0、宣言上の対応版は Unity 2021.3 です（`unity/package.json`）。Unity の作品（ゲームや制作ツール）から、C# のクラスで作品を操作します。
- 作り方（実装済み）: C# だけで書かれ、ネイティブライブラリを使いません（`HyperDot.Runtime.asmdef` は `noEngineReferences: true`）。C ABI（P/Invoke）は呼びません。作品の規則（画素・細部・塗りつぶし・解像度・レイヤー・履歴・JSON v2・PNG）を C# の `PixelCanvas`・`Project`・`DotArtPng` が持ちます。この方式は、Rust Core を共有する方針（2・6節）の例外です。Python 版の出力（JSON v2）との一致を、テストで確かめています。
- 実装済みの範囲（`unity/Runtime/`）:
  - 作品: 新規作成（辺と総画素数の上限は `Project.MaxDimension` 8192・`Project.MaxPixels` 33,177,600）、JSON v2 の読込（`Project.FromJson`）と書出（`ToJson`）。v1 からの移行を含む
  - 画素: 描画（`Paint`）・消去（`Erase`）・取得（`Sample`）・塗りつぶし（`Fill`。4近傍の同色領域）
  - 細部: 分割（`SplitCell`・`SplitRegion`）、子画素の描画（`PaintChild`）、畳む（`CollapseCell`）、細部の破棄（`DiscardDetail`）。保持・破棄は `DetailPolicy` で選ぶ
  - 解像度: 論理解像度の変更（`SetResolution`。全レイヤーに適用し、保持・破棄を選ぶ）
  - レイヤー: 追加・削除・名前変更・移動・表示切替（`AddLayer`・`RemoveLayer`・`RenameLayer`・`MoveLayer`・`SetLayerVisible`）
  - 履歴: 取り消し・やり直し（`Undo`・`Redo`）
  - 書き出し: PNG（`ExportPng`。等倍と指定解像度）、完成絵形式（`ExportDotArtPng`。dtEd付き）。完成絵の読込（`DotArtPng.Read`）は dtEd の情報だけを読み、画素は復号しません
- 画像の取込: `PngReader.Decode`（PNGの全色型・ビット深度・インターレース）、`ImageFit`（縮小・中央配置、Rust版と同じ規則）、`Project.ImportImage`/`ImportPng`（最上位に「画像」レイヤーを追加。取り消せる）。BMP・JPEG・GIF・WebP はライブラリでは復号せず、Unity標準の `ImageConversion.LoadImage` で得た画素を `ImportImage` へ渡す想定です（Editor未確認）
- 未実装: GUI。
- 確認（事実）: `unity/Tests~/`（xunit、net8.0）の 70 件が通ることを、2026-12-20 に `dotnet test` で確認しました。Unity Editor での動作（対応版の確認を含む）は未確認です。
- 前提（未確認・未決）: Unity 2021.3 での実際の読込、公開先（UPM のレジストリや Git URL など）と配布方法は未確認です。決定は所有者が行います（未決事項 1）。

## 9 初版の範囲

- C ABI の初版（2.1 の操作、3節のエラー、4節の所有規則）
- Python の薄い層（ctypes、wheel）
- 自動試験: C 言語から呼ぶ試験、CLIとの出力の一致の試験、メモリ検査（ASan等）の実行
- Godot の部品は、C ABI の初版の後に作る（依存の順）。Unity の部品は C ABI に依存せず、#199 で先に実装済み（8.2）

## 10 子Issueへの分割案

| 子Issue | 内容 | 完了の条件 |
| --- | --- | --- |
| L-1 | C ABI の初版（FFIクレート、ヘッダ生成、状態コード、所有規則の実装） | ヘッダが生成でき、2.1の操作が呼べる。`unsafe` はFFIクレートだけにある |
| L-2 | CLIとの一致試験（作品の保存・PNG書き出しのバイト列）とメモリ検査 | CLIとライブラリの結果が一致し、メモリ検査で漏れと二重解放がない |
| L-3 | Python の薄い層（ctypes・wheel） | 同じ作品を Python から開いて保存でき、CLIで読める |
| L-4 | Unity（C#）パッケージ（C# だけで実装。C ABI は使わない。#199 で実装済み） | 作品の描画・保存・読込がテストで通る（70件、2026-12-20確認）。Unity Editor での確認は未確認（版は未決事項 1） |
| L-5 | 配布（OSごとのネイティブライブラリ、ヘッダ、検査値、署名の方針との接続） | リリースの成果物に、ライブラリとヘッダが検査値つきで入る |
| L-6 | Godot（アドオン、GDExtension）。Godot 4 の取得が許可された後 | Godot 4 で組み込んで、サンプルが動く（取得が止まっている間は着手しない） |

依存: L-1 → L-2 → L-3・L-5。L-4 は C ABI に依存しません（C# で独立に実装済み）。L-6 は、Godot 4 の取得が許可された後に、L-1 の後で着手します。

## 11 未決事項（推奨付き）

1. **Unity の対応バージョンと配布方法。** 現状: `unity/package.json` に、Unity 2021.3 と UPM 形式（`jp.dot-editor.core`）を宣言済み。Unity Editor での動作確認と公開先は未確認。推奨: 対応版の確認を行い、UPM の公開先を決める。版と配布の決定は所有者が行う。
2. **Python の配布名。** 推奨: 既存の Python 版（参照実装）と名前を分けた、別のパッケージにする（例: 名前の衝突を避ける）。既存の Python 版を置き換えない。
3. **Godot の部品の扱い（既存の文書との整合）。** 推奨: 「Godot版は組み込み部品（アドオン）」とし、[機能対等とRust版GUI](gui-parity.md)の「Godot版」の記述を、この方針に合わせて見直す（所有者の確認が必要）。Godot 4 の取得が許可されるまで、Godot の部品は実装しない。
4. **Undo・Redo の公開。** 推奨: 初版では公開しない。作品の履歴は呼び出し側が持つか、ライブラリが持つかを、実際の利用例で決めてから足す。
5. **状態コードの番号の管理。** 推奨: ヘッダの定義を正本にし、番号を文書とテストで照合する。
6. **ネイティブライブラリの静的リンクと動的リンク。** 推奨: 動的ライブラリ（DLL・dylib・so）を第1候補にする。各エンジンの制約（とくにiOS）は、実装時に確認する。

## 参照

- CLIの契約（エラーの種別名・終了値）: [CLI契約](../CLI契約.md)
- 画像形式と dtEd: [画像形式の対応](image-formats.md)
- 配布の仕組み: [リリース配布](release-distribution.md)
- 上限の値: [作品サイズを8Kまで広げる設計](canvas-size-8k.md)
