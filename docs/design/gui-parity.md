# 3実装の機能対等とRust版GUIの詳細設計（設計案）

> 目的: 3実装の機能対等とRust版GUIの要件・対応表・第1段階の範囲を定める。
> 最終確認日: 2027-01-01。

対象: 利用者からの要件（2026-12-12）。正本の契約は[CLI契約](../CLI契約.md)、保存形式は[Rust Core](../開発予定.md)の既存JSON v2。状態: 設計案。確認日: 2027-01-01、`origin/main` 14f4a8e のソースで確認。

## 要約

作品編集の機能は、**Python版・Rust版・Godot版で同じにします**。どの版でも、CLI利用者とGUI利用者の両方が使えるようにします。Rust版にはGUIを作ります。GUIの技術は **egui（eframe）** に決めました（純Rust、単一のexeで3 OS に出せる、画面が描画だけで済むので Rust Core を直接呼べる）。Godot版は、Godot 製の作品に組み込む部品として GDScript で作ります（C ABI は別の成果物です）。Godot版は現状、編集処理（`godot/addons/dot_editor/core/`）と画面（`dot_art_view.gd`）を GDScript で持ち、`pixel-cli` を外部プロセスとして呼ぶ方式（subprocess）は採りません。編集処理は部品として直接呼ぶ形にします。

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
| レイヤー操作 | ✔ | ✔ | ✔（一覧・選択・表示切替・追加・削除・名称変更・上下移動。画面での手動確認は未実施） | ✔ | 部品のみ（`add_layer` など。画面なし） |
| 保存・読込（JSON v2） | ✔ | ✔ | ✔ | ✔ | 部品のみ（`save_file`・`load_file`。画面なし） |
| PNG書き出し | ✔ | ✔ | ✔ | ✔ | 部品のみ（`export_png_file`。dtEd付き。画面なし。未実行） |
| PNG読込 | ✔ | ✔ | ✔（PNG・WebP・BMP・JPEG・GIF） | ✔ | 部品のみ（`import_image_file`。PNG・JPEG・BMP・WebP。GIFは対象外。未実行） |

✔＝実装済み、一部＝一部の操作だけ実装済み、部品のみ＝コードにあるが画面から使えない、未＝実装が見つからない。Rust GUIの未実装の残りは第2段階で作る（塗りつぶし・レイヤー操作・右側の「表示」グループは実装済み）。Rust CLIの「未」は、CLIが1回ごとの命令で動くため取り消しの命令を持たないことによる。

## Rust版GUIの構成

- 場所: `rust/crates/hyper-dot-gui/`（Rustワークスペースの一員。`#![forbid(unsafe_code)]`を付け、自前のコードは安全なRustだけで書く。依存のeframeの内部のunsafeは、この属性の対象外）。
- 依存: `eframe`（egui）と `hyper-dot-core`（パス指定）。`hyper-dot-core` の処理を画面から直接呼ぶ。
- 画面: 上部に取り消し・やり直し・色・保存・読込。中央にキャンバス（左ドラッグで描画、右ドラッグで消去）。
- 作品: `LayeredCanvas` を保持し、編集は `paint` / `erase` を通す（GUIが画素を直接書かない）。

## 第1段階の範囲

第1段階は実装済みです（`hyper-dot-gui`）。編集処理は画面に依存しない `session.rs` にあり、自動テストで保存・読込・描画・消去・塗りつぶし・取り消し・やり直し・解像度変更・画像の読込を確認しています。実機での操作確認と、保存JSONの `pixel-cli` での読込確認は未実施です。

描画・消去・塗りつぶし・取り消し・やり直し・JSON v2の保存と読込・PNG書き出しと読込・解像度の変更は実装済みです。レイヤー操作も実装済みです（次の節）。右側の「表示」グループも実装済みです。

## レイヤー操作

右側の「レイヤー」グループに、上層を上にした名前の一覧（選択中は強調）と、名前の入力欄、操作ボタンを置きます。表示のチェックは置きません（「表示」グループの役目）。操作はすべて `session.rs` を通します。

- 追加と名称変更は、名前の入力欄の値を使います。空や重複は Core の規則で拒否します。
- 追加・削除・名称変更・上下移動は、1回の操作が取り消し1回分です。表示切替も取り消し1回分ですが、置く場所は「表示」グループだけです。
- 選択は取り消しの履歴に積みません（Python版と同じ）。選択は保存内容に含まれるため、未保存の変更として扱います。
- キー操作は、表示切替が1段（Alt＋Y。「表示」グループの行の下のボタン）、追加（A）・削除（R）・上へ移動（U）・下へ移動（D）・名称変更（N）がレイヤー (L) メニューの2段です。文字はPython版のメニューと同じです。選択は一覧のクリックで行い、Rust版のキー操作はまだありません。

右側の「表示」グループには、レイヤーごとに表示のチェックと名前（選択中は強調）を1行ずつ置き、その下に表示切替のボタン（Alt＋Y）を置きます。順序は「レイヤー」グループと同じで、上層が上です（`layer_names()` を逆順にして表示します）。チェックは `set_layer_visibility` を通し、取り消しできます。名前のクリックは選択で、履歴に積みません。

## 失敗時の扱い

- 読込に失敗したら、作品を変えずにエラーを表示する。
- 保存に失敗したら、作品は変えず、保存先の状態を変えない（既存の原子的保存の規則に従う）。

## 検証

| 種別 | 内容 |
| --- | --- |
| 自動 | `cargo build --workspace --locked`（Windows・macOS・Linuxのリリース） |
| 自動 | 既存の `hyper-dot-core` のテストが変わらず通る |
| 自動 | `cargo test -p hyper-dot-gui`（レイヤー操作の取り消し・やり直し、保存と再読込） |
| 人の確認 | 実際にウィンドウで描画し、保存したJSONを `pixel-cli` で読めること |
| 人の確認 | レイヤー操作の画面での手動確認は未実施 |
| 人の確認 | 右側の表示グループを追加。画面での手動確認は未実施 |

**Godot版の決定**: Godot版は、Godot 製の作品に組み込む部品として GDScript で作ります。`pixel-cli` を subprocess で呼ばず、部品として直接呼ぶ形にします。C ABI は別の成果物です。

## 未決

1. Godot 4 の取得許可（`downloads.godotengine.org` の許可が要る）。Godot版で画面を部品と別に作るかどうかは未決。
2. **Rust版GUIのビルド確認と配布（決定）**: 配布する成果物は CLI（`pixel-cli`・`cli-anything-dot-editor`）だけで、GUI は入れません。GUI は CI が3 OSでビルドとテストを確認します。
   - 確認する場所: `Rust Core` ジョブ（Linux glibc）と `Rust release` ジョブ（Windows `x86_64-pc-windows-msvc`・Linux `x86_64-unknown-linux-musl`・macOS `aarch64-apple-darwin`）が、`cargo test --workspace --locked` と `cargo build --workspace --locked` を実行します。`rust/Cargo.toml` の workspace に `hyper-dot-gui` が入っているため、GUI も3 OSの各 target でビルド・テストされます。`scripts/package_rust_cli.py` の `EXECUTABLES` は CLI の2つだけです。
   - musl の扱い: 追加の配布物は作りません。musl 向けの GUI ビルドも上の `cargo test --workspace --target x86_64-unknown-linux-musl` で確認します。
   - 理由: 配布物はゲームエンジンや自動化ツールが同梱する CLI であり、GUI は署名（[供給網の設計](supply-chain-security.md)・#55）と画面での実機確認（#315）が終わるまで配布の対象にしません。CI への追加は要りません（既存の2ジョブで足りています）。
3. Python版との機能差の解消順。
4. **新規作品（N）**: 決定: 必要です。全ての版で実装します。理由: Python版のファイル (F) メニューにあり、基本の操作です。
   - 根拠: `src/editor_definitions.py` の「ファイル (F)」（122行）に `("command", "新規作品", "N", "new_project")` があります。`src/editor_files.py` の `new_project`（171行）は、未保存の変更の確認、大きさの入力、作品の作成の順に進みます。
   - Rust版: 実装済みです。`menu_model.rs` の `FILE_ITEMS` に「新規作品 (N)」があり、`NewProject` が未保存の確認のうえで空の作品にします（`file_group_has_new_and_import` のテスト）。
   - Rust版の残り: なし（画面での確認は #315）。
   - Issue化する内容（Godot版）: 画面から新規作品を作れるようにする（未決1の範囲の確認と合わせる）。
5. **画像を読み込む（I）**: 決定: 必要です。全ての版で実装します。理由: Python版のファイル (F) メニューにあり、Rust版はPNG読込を実装済みです。
   - 根拠: `src/editor_definitions.py` の「ファイル (F)」（123行）に `("command", "画像を読み込む", "I", "import_image")` があります。`src/editor_files.py` の `import_image`（25行）は、画像ファイルを選ぶダイアログを開き、対応する拡張子は png・jpg・jpeg・bmp・gif・webp です。
   - Rust版: 実装済みです。`FILE_ITEMS` に「画像を読み込む (I)」があり、`ImportImage` が対応する画像（PNG・WebP・BMP・JPEG・GIF）を通常のレイヤーとして最上位へ追加します。
   - Rust版の残り: なし（画面での確認は #315）。
   - Issue化する内容（Godot版）: 表の差を解消する。Godot版の `import_image_file` は GIF が対象外です（表の行）。Python版とRust版にあるため、GIFの読込を対象に入れます。画面からの読込も作ります。
6. **最近使った作品（E）**: 決定: 不要です。どの版にも実装せず、削ります。理由: Python版は#255で既に削除しており、Python版にない機能を他の版に残すと版ごとに差が出ます。
   - 根拠: `src/editor_definitions.py` の「ファイル (F)」（120〜131行）に、最近使った作品の項目がありません。作業ツリーに `src/recent_files.py` はなく、コミット `b64d7fa`・`947d5c0`（#255「Python版から最近使った作品を外す」）で削除されています。`docs/design/lightweight-gui.md` の6行目も「作品の入口は『開く』で足りるため削除した」と記録しています。
   - Rust版: 未実装の項目の記録（「G-6の追加」の段落）から「最近使った作品」を外します。Issueは作りません。
   - Godot版: 対応する機能はありません。
