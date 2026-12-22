# 3実装の機能対等とRust版GUIの詳細設計（設計案）

> 目的: 3実装の機能対等とRust版GUIの要件・対応表・第1段階の範囲を定める。
> 最終確認日: 2026-12-20。

対象: 利用者からの要件（2026-12-12）。正本の契約は[CLI契約](../CLI契約.md)、保存形式は[Rust Core](../開発予定.md)の既存JSON v2。状態: 設計案。確認日: 2026-12-20、`origin/main` c1002c6 のソースで確認。

## 要約

作品編集の機能は、**Python版・Rust版・Godot版で同じにします**。どの版でも、CLI利用者とGUI利用者の両方が使えるようにします。Rust版にはGUIを作ります。GUIの技術は **egui（eframe）** に決めました（純Rust、単一のexeで3 OS に出せる、画面が描画だけで済むので Rust Core を直接呼べる）。Godot版は GDScript で画面を作り、Godot版は現状、編集処理（`godot/addons/dot_editor/core/`）と画面（`dot_art_view.gd`）を GDScript で持ち、`pixel-cli` は呼んでいません（設計案の subprocess 呼び出しは未採用）。

## 要件

| 番号 | 要件 |
| --- | --- |
| R1 | Python・Rust・Godot の機能は同じ。機能の一覧（下の対応表）で差が無いことを確認する |
| R2 | Rust版はGUIとCLIの両方から操作できる |
| R3 | CLI利用者もGUI利用者も使いやすい（CLIは既存の契約、GUIは見て分かる操作） |
| R4 | 保存形式は既存のJSON v2。3実装で同じファイルを読み書きできる |

## 機能の対応表（2026-12-20時点）

| 機能 | Rust Core | Rust CLI | Rust GUI | Python | Godot |
| --- | --- | --- | --- | --- | --- |
| 新規作成・解像度 | ✔ | ✔ | ✔（新規作品・増やす・減らす・変更） | ✔ | 部品のみ（`new_document`・`resize`。画面なし） |
| 描画・消去・塗りつぶし | ✔ | ✔ | ✔（描画・消去・塗りつぶし。ブラシ／塗りつぶしの切り替えボタン、Alt＋B／Alt＋I） | ✔ | ✔（描画・消去・塗りつぶしの画面あり） |
| 取り消し・やり直し | ✔ | 未（CLIに命令なし） | ✔ | ✔ | 部品のみ（`undo`・`redo`。画面なし） |
| レイヤー操作 | ✔ | ✔ | 未（レイヤーの欄は空） | ✔ | 部品のみ（`add_layer` など。画面なし） |
| 保存・読込（JSON v2） | ✔ | ✔ | ✔ | ✔ | 部品のみ（`save_file`・`load_file`。画面なし） |
| PNG書き出し | ✔ | ✔ | ✔ | ✔ | 部品のみ（`export_png_file`。dtEd付き。画面なし。未実行） |
| PNG読込 | ✔ | ✔ | ✔（PNG・WebP・BMP・JPEG・GIF） | ✔ | 部品のみ（`import_image_file`。PNG・JPEG・BMP・WebP。GIFは対象外。未実行） |

✔＝実装済み、一部＝一部の操作だけ実装済み、部品のみ＝コードにあるが画面から使えない、未＝実装が見つからない。Rust GUIの未実装の残りは第2段階で作る（レイヤー操作・表示の欄。塗りつぶしは実装済み）。Rust CLIの「未」は、CLIが1回ごとの命令で動くため取り消しの命令を持たないことによる。

## Rust版GUIの構成

- 場所: `rust/crates/hyper-dot-gui/`（Rustワークスペースの一員。`#![forbid(unsafe_code)]`を付け、自前のコードは安全なRustだけで書く。依存のeframeの内部のunsafeは、この属性の対象外）。
- 依存: `eframe`（egui）と `hyper-dot-core`（パス指定）。`hyper-dot-core` の処理を画面から直接呼ぶ。
- 画面: 上部に取り消し・やり直し・色・保存・読込。中央にキャンバス（左ドラッグで描画、右ドラッグで消去）。
- 作品: `LayeredCanvas` を保持し、編集は `paint` / `erase` を通す（GUIが画素を直接書かない）。

## 第1段階の範囲

第1段階は実装済みです（`hyper-dot-gui`）。編集処理は画面に依存しない `session.rs` にあり、自動テストで保存・読込・描画・消去・塗りつぶし・取り消し・やり直し・解像度変更・画像の読込を確認しています。実機での操作確認と、保存JSONの `pixel-cli` での読込確認は未実施です。

描画・消去・塗りつぶし・取り消し・やり直し・JSON v2の保存と読込・PNG書き出しと読込・解像度の変更は実装済みです。残りは第2段階で、機能の対応表の順に進めます（レイヤー操作、表示の欄）。

## 失敗時の扱い

- 読込に失敗したら、作品を変えずにエラーを表示する。
- 保存に失敗したら、作品は変えず、保存先の状態を変えない（既存の原子的保存の規則に従う）。

## 検証

| 種別 | 内容 |
| --- | --- |
| 自動 | `cargo build --workspace --locked`（Windows・macOS・Linuxのリリース） |
| 自動 | 既存の `hyper-dot-core` のテストが変わらず通る |
| 人の確認 | 実際にウィンドウで描画し、保存したJSONを `pixel-cli` で読めること |

## 未決

1. Godot版の範囲と、Godot 4 の取得許可（`downloads.godotengine.org` の許可が要る）。
2. Rust版GUIのmusl（Linux配布）ビルドの扱い。配布の成果物はCLIだけで、GUIはWindows・macOS・Linux（glibc）のビルドで確認する。
3. Python版との機能差の解消順。
