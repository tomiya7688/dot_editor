# Hyper Dot Editor

Hyper Dot Editor は、GUI と CLI から同じバックエンドを使ってドット絵を編集できるピクセルアートエディタです。バックエンドは複数のゲーム向け開発者ツールから共通利用できることを前提にし、レイヤー、セル分割、任意解像度の非破壊切替、JSONプロジェクト保存、PNG書き出しを扱います。

## 必要環境

- Python 3.10〜3.14
- Pillow（パッケージ依存は `pyproject.toml` で管理）
- GUIとGUI関連テストにはTkinter。バックエンドとCLIだけの利用にはGUI起動は不要です。

## セットアップ

### Windows (PowerShell)

リポジトリ直下で次を実行します。

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup_environment.ps1
.venv\Scripts\Activate.ps1
```

`.venv` を作成し、安全なpip・certifiへ更新してから依存関係のインストールと評価を実行します。個人PC固有のPythonパスは不要です。更新と依存取得を省く場合は `-SkipInstall` を付けてください。この場合もtrust検査は行い、古い環境では停止します。

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python scripts/python_trust.py
python -m pip install -e .
```

Windowsで手動セットアップする場合は、仮想環境の有効化を `.venv\Scripts\Activate.ps1` に読み替えてください。

証明書インシデントへの対策として、bootstrapは[Python公式告知](https://discuss.python.org/t/109576)のSHA-256付きwheelで必要に応じてpipを更新します。新しい安定版pipは維持しますが、不明な版形式・開発版は固定wheelへの更新対象になります。単体certifiは更新後のpipでTLS検証を行い、公開PyPIから最低版以上を取得します。certifiの版・wheel hashは固定していません。

pip同梱・単体の実CA bundle、Python既定SSLContextの読込済みroot、OpenSSL既定capath内のhash名ファイルに対象rootが残る場合は停止します。未対応のPEMラベルや追加の `SSL_CERT_DIR` 指定も安全とみなさず停止します。確認だけ行う場合は `python scripts/python_trust.py --check` を実行してください。実行したPython、版、bundleの実パス・件数・hashと既定capathの検査件数がJSONで表示されます。

この検査は対象rootのfingerprintと最低版の確認であり、OS全体・独自CA設定・任意の代替チェーンの安全性を保証しません。失敗した場合は診断に従って環境を更新し、再実行してください。TLS検証を無効化して回避しないでください。CIはビルドとスモークテストを継続しますが、署名・attestation対策（Issue #55）の完了までは未署名成果物をアップロードしません。過去の配布物の再検証・再公開は別途対応します。

GitHub-hostedのUbuntu CIでは、runnerのOS設定で選択中の証明書を実DERで照合し、対象rootだけを無効化してCA bundleを再生成します。これは使い捨てrunner限定の処理です。ローカルPC・self-hosted runnerの証明書設定は自動変更しません。分離ビルドが別に作成するPython環境や、過去の成果物内の信頼設定の監査は、この検査とは別に必要です。

runnerのCA選択設定に欠落ファイル・不正PEM・余分な空白・範囲外パスがあれば、勝手に無視せずCIを停止します。対象rootの無効化後も、ローカル追加CAなどに対象rootが残れば後続の検査で停止します。

GitHub-hostedのWindows CIでは、LocalMachine・CurrentUserのRoot/CAストアを実DERのSHA-256で照合します。一致した証明書だけをDisallowedへ登録して信頼側から除去し、新しいPythonプロセスで再検査します。この修復も使い捨てrunner限定で、ローカルPCでは実行しません。

## 最短の動作確認（CLI）

配布物のSHA-256・署名付き出所情報の確認方法と、現在の公開停止条件は[成果物の検証](docs/成果物の検証.md)を参照してください。CIのattestationは、未実装のWindows Authenticode署名を代替しません。

上記のセットアップを済ませ、**リポジトリ直下で以下を上から順に実行**してください。新しいレイヤー付き作品を作り、描画・セル分割・色の確認・PNG書き出しまで行います。いずれも対話操作は不要です。

```bash
python -m pixel_cli new --size 16 --layered --output quickstart.json
python -m pixel_cli edit --project quickstart.json --paint 1 1 "#FF0000"
python -m pixel_cli edit --project quickstart.json --split 1 1
python -m pixel_cli edit --project quickstart.json --paint-child 1 1 1 0 "#0000FF"
python -m pixel_cli inspect --project quickstart.json --sample 1 1 --child 1 0
python -m pixel_cli export --project quickstart.json --output quickstart.png --size 256
```

`inspect` のJSONに `"rgba": [0, 0, 255, 255]` が含まれれば子セルの編集結果を確認できます。`quickstart.json` は後で編集を再開するためのレイヤー・細部情報付き作品、`quickstart.png` は256×256の合成画像です。

## GUIを起動する

```bash
python -m dot_editor
```

ブラシ、消しゴム、スポイト、塗りつぶし、レイヤー、セル分割、折りたたみ、細部破棄、任意の縦横解像度、表示サイズ、JSON保存/読込、PNG保存を利用できます。描画・解像度変更時の細部ポリシーは「保持」が既定です。ウィンドウを広げると描画面も広がり、表示画像は余白の中央へ移動します。表示倍率は解像度欄に表示され、Ctrl+マウスホイールでも変更できます。操作が画面に収まらない場合は右サイドバーをスクロールしてください。

「表示サイズを変更」は作品・レイヤー・Undo/Redo履歴を保持します。
「作品をリセット」は確認ダイアログで承認した場合だけ全レイヤーと履歴を消去します。
確認の初期選択は「いいえ」です。承認後のリセットはUndoできません。

### キーボードからメニューを操作する

Altを押すとメニューバーに入り、表示中の括弧付き英字を続けて押すとメニューを開けます（例: Alt→Tで描画）。
トップ階層は左右、項目は上下、Enterで実行、右/Enterでサブメニュー、左/Escで一段戻り、Alt/Escでメニューを閉じます。
メニュー項目に表示された英字や色パレットの番号でも選択できます。Ctrl+Z/Ctrl+YはUndo/Redoです。
レイヤー一覧は「レイヤー (L)」→「レイヤーを選択 (S)」で現在のレイヤー名から選べます。
キャンバスとサイドバーの切替はF6/Shift+F6です。Ctrl+ホイールで拡大・縮小します。サイドバー内の操作要素はTab/Shift+Tabで巡回し、フォーカスが表示範囲外に進むと自動スクロールします。
キーボードフォーカスは水色の枠で表示します。メニューバーへは従来どおりAltで入ります。
Ctrl+Z/Ctrl+Yはエディター本体にフォーカスがあるときだけ作品のUndo/Redoを実行します。入力欄やダイアログでは文字編集側のキー操作を優先します。
キャンバスにフォーカスがあるとき、矢印キーでセルカーソルを動かせます（端で止まります）。Spaceで現在のツールをカーソル位置に適用し、ブラシと消しゴムはSpaceを押したまま矢印を押すと動かした経路を描きます。1回のストロークは1回のUndoで戻せます。マウスのドラッグ（ブラシ・消しゴム）も、ボタンを押してから離すまでが1回のUndoです。Enterで分割済みセルの子セルのモードに入り、Escで抜けます。
画面下に、スクロールしても隠れない固定のボタン列（作品をリセット・開く・保存・PNG書き出し・元に戻す・やり直す）があり、メニューと同じ操作を呼びます。
ウィンドウの題名の先頭の「*」は、保存していない変更がある可能性を示します（編集の直後は、履歴が保存時と違うだけで付くため、変更がなくても付くことがあります。元に戻す・やり直すの直後は、保存時の作品と中身を比べて、同じなら外れます。「*」がないときは、必ず保存済みです）。
保存していない変更がある状態で別の作品を開く、またはウィンドウを閉じようとすると、保存・破棄・キャンセルを確認します（初期選択はキャンセル。保存に失敗したときは続行せず、作品はそのまま残ります）。
メニューの「ヘルプ (H)」から、基本操作・キーボード・CLIコマンド表・バージョン情報を、ネットワークなしで読めます。

## Python Command API

ゲーム開発者ツール、Automation、AIなどから直接利用する場合は `PixelCommandAPI` を使います。GUIとCLIも同じCommand APIを経由します。

```python
from pixel_commands import PixelCommandAPI

commands = PixelCommandAPI.new(16, layered=True)
commands.paint(4, 3, (255, 0, 0, 255))
commands.set_resolution(23, 17)
commands.save("project.json")
commands.export_png("exported.png", output_resolution=(256, 256))
```

文字列ベースの呼び出しには `commands.execute("paint", ...)` も利用できます。詳細は [共通Command API](docs/Command_API.md) を参照してください。

## CLIを使う

### 一度起動して続けて編集する

作成済みプロジェクトを対話パレットで開くと、Pythonを起動し直さずに編集できます。

```bash
python -m pixel_cli palette --project project.json
```

起動後は次のように入力します。

```text
help
edit --paint 1 1 #FF0000
edit --add-layer "人物"
edit --paint 2 2 #00AAFF
inspect --sample 2 2
export --output "pixel art.png" --size 256
quit
```

`edit`、`inspect`、`export` は通常のCLIと同じオプションを使いますが、`--project` は不要です。
編集先は起動時のプロジェクトに固定され、`edit --output` は使用できません。
`help edit` などで各操作のヘルプを表示できます。空白を含む名前・パスは引用符で囲んでください。
Windowsの `\` と色指定の `#` はそのまま入力できます。

編集は成功した行ごとに自動保存されます。同じ行の途中で入力・処理・保存に失敗した場合は、
その行の変更をメモリにもファイルにも反映せず、次の入力を受け付けます。
一行に複数の編集を指定した場合の順序は通常の `edit` と同じです。
`quit` / `exit` または入力終了で閉じます。Ctrl+Cは終了コード130で終了します。
標準入力からコマンド列を渡す自動処理にも対応し、一度でもエラーがあったセッションは終了コード2を返します。
成功済みの行はエラーや終了後も保存されています。

### 新規プロジェクトと基本編集

```bash
python -m pixel_cli new --size 16 --layered --output project.json
python -m pixel_cli edit --project project.json --paint 1 1 "#FF0000"
python -m pixel_cli edit --project project.json --add-layer "人物"
python -m pixel_cli edit --project project.json --select-layer "人物" --paint 2 2 "#00AAFF"
```

`--size` は任意の正の整数で正方形を作ります。`--layered` を省くと単一レイヤーのプロジェクトになります。非正方形は次のように指定します。

```bash
python -m pixel_cli new --resolution 23 17 --output rectangular.json
```

### 非破壊の解像度切替

```bash
python -m pixel_cli edit --project project.json --resolution 7 7
python -m pixel_cli edit --project project.json --resolution 23 17
python -m pixel_cli edit --project project.json --resolution 16 16
python -m pixel_cli inspect --project project.json
```

解像度を変えただけでは細部を破棄しません。無編集の往復では元の情報が復元します。`--detail-policy discard` を解像度変更と組み合わせた場合だけ、全体を新しい粗さへ統合します。

### セル分割と保持・破棄

```bash
python -m pixel_cli edit --project project.json --split 1 1
python -m pixel_cli edit --project project.json --paint-child 1 1 1 0 "#0000FF"
python -m pixel_cli edit --project project.json --collapse 1 1
python -m pixel_cli inspect --project project.json --sample 1 1 --child 1 0
python -m pixel_cli edit --project project.json --split 1 1
python -m pixel_cli edit --project project.json --erase-child 1 1 0 1
python -m pixel_cli edit --project project.json --paint 1 1 "#00FF00" --detail-policy preserve
python -m pixel_cli edit --project project.json --discard-detail 1 1
```

`preserve` での通常の粗い描画は、細部の元データを残して色の差分を重ねます。明示的な分割セルの親だけを編集する場合は、既存の親/子独立の挙動を維持します。置換して細部を削除する場合は `discard` を指定してください。詳しくは [CUI操作仕様](docs/CUI_detail_operations.md) と [非破壊解像度の仕様](docs/Non_destructive_resolution.md) を参照してください。

### PNGへ書き出す

現在の表示を拡大する従来の書き出し:

```bash
python -m pixel_cli export --project project.json --output exported.png --size 256
```

保持中の細部から、指定した出力解像度へ直接投影する書き出し:

```bash
python -m pixel_cli export --project project.json --output detail.png --resolution 23 17
```

後者はプロジェクトの現在解像度を変更しません。JSONはレイヤー・保持中の細部・局所分割状態を残して編集を続けるための形式、PNGは合成済み画像です。

### シェルから使う正式なCLI（Rust版 `pixel-cli`）

ゲームエンジンやスクリプトから使う正式なCLIは、Rustで作った `pixel-cli` です（別名 `cli-anything-dot-editor`、動作は同じです）。Rust版が正本で、Python版は参照実装です。Pythonは不要で、1回の起動で1つの操作を行い、標準入力を待ちません。

```bash
cargo build --release --manifest-path rust/Cargo.toml -p hyper-dot-cli
rust/target/release/pixel-cli --json -p art.json project new --size 16
rust/target/release/pixel-cli --json -p art.json pixel paint 3 4 "#FF8800"
rust/target/release/pixel-cli --json -p art.json export render -o art.png --size 64
```

`--json` を付けると、標準出力は次のような1つのJSONだけになります。説明やエラーは標準エラーに出ます。終了コードは、成功が0、実行時の失敗が1、使い方の誤りが2です。

```json
{"status": "ok", "operation": "pixel.paint", "project": "art.json", "result": {"x": 3, "y": 4, "color": "#FF8800FF", "changed": true}, "dry_run": false, "saved": true}
```

以降の例は、`pixel-cli` が PATH にある前提です。ビルドした実行ファイルのフォルダを PATH に加えるか（bash: `export PATH="$PWD/rust/target/release:$PATH"`、PowerShell: `$env:PATH = "$PWD\rust\target\release;$env:PATH"`。どちらも現在のシェルだけで有効です）、実行ファイルを使うフォルダへ置いてください。

```bash
pixel-cli --json -p art.json status | jq '.result.resolution'
pixel-cli --json --dry-run -p art.json pixel paint 0 0 "#000000"   # 保存せずに結果だけ確認
```

別のプログラムからは、実行ファイルを起動して、標準出力のJSONと終了コードを読むだけで使えます。

```python
import json, subprocess
run = subprocess.run(["pixel-cli", "--json", "-p", "art.json", "status"], capture_output=True, text=True)
resolution = json.loads(run.stdout)["result"]["resolution"] if run.returncode == 0 else None
```

コマンドの一覧と約束事は [CLI契約](docs/CLI契約.md)、エージェント向けの手引きは [SKILL.md](skills/cli-anything-dot-editor/SKILL.md) にあります。

## 保存形式と安全上限

JSONの重複キー、非標準数値（NaN・Infinity）、128階層を超えるオブジェクト・配列の入れ子は読込エラーとして拒否します。
読込失敗時は編集中の作品を置き換えません。

新規保存はversion 2で、現在解像度と保持データを別々に保存します。旧JSONは読み込めますが、新JSONを旧版エディタで編集し直すことはサポートしません。Undo/Redoの操作スタックはセッション内のみで、JSONへ保存しません。

解像度は1辺1〜8192、1ラスタ最大33,177,600画素（7680×4320）です。保持パッチ等にも安全上限があります。上限超過時は無断で情報を捨てずにエラーにします。詳細は[データモデル・制限](docs/Non_destructive_resolution.md)を参照してください。

## ワンクリックでビルドする

Windowsでは、リポジトリ直下の次のbatをダブルクリックします。成否は終了コード（0=成功）で判定し、最後に `pause` で止まります。

| ファイル | 内容 | 成果物 |
|---|---|---|
| `build_python.bat` | Python版。`.venv` が無ければ作成し、足りない依存だけ導入し（既にあれば `[skip]` と表示）、pipの信頼検査後に `scripts/build_windows.ps1 -SkipInstall` でビルドします | `dist/windows`、`dist/HyperDotEditor-windows-x64.zip` |
| `build_rust.bat` | Rust版。cargoを探し（PATH、無ければ `%USERPROFILE%\.cargo\bin`）、`cargo build --release --locked -p hyper-dot-cli` を実行します。cargoが無い場合は導入せず、[rustup](https://rustup.rs) の案内を出して失敗で終わります。Pythonの `.venv` には触れません | `dist/rust/pixel-cli.exe`、`dist/rust/cli-anything-dot-editor.exe` |
| `build_all.bat` | `build_python` を実行し、成功した時だけ `build_rust` を実行します。どちらかが失敗したらそこで止まり、非0で終わります | 上の両方 |

PowerShellから直接実行する場合は `powershell -ExecutionPolicy Bypass -File scripts/build_python.ps1`（`build_rust.ps1`、`build_all.ps1` も同様）です。

## Windows配布版を利用する

Windows x64向けの `HyperDotEditor-windows-x64.zip` を展開し、`DotEditor/DotEditor.exe` を起動してください。CLIは `DotEditorCLI/DotEditorCLI.exe` です。各フォルダ内の `_internal` は削除しないでください。

GitHub ActionsのWindowsジョブでもビルドして検査しますが、署名などの公開条件が整うまで、配布ファイルの公開は停止しています。

## 起動を確認する

GUIウィンドウを開かず起動状態を確認したい場合は `python -m dot_editor --smoke-test` を実行します。このコマンドではGUIの画面操作をテストしません。

窓が開くか、基本の操作ができるかを実際の画面で確認したいWindows利用者は、リポジトリ直下の `起動確認.bat` をダブルクリックしてください。確認する項目と結果の見方は[起動確認の手順](docs/起動確認の手順.md)にあります。

## 起動引数で画像を開いて書き出す

ゲームのエディタなど別のプログラムから、画像を開いて直し、決まった場所へPNGで戻せます。引数なしの起動は従来どおりです。

```bash
python -m dot_editor --open sprite.png --export sprite_out.png --result result.json
hyper-dot-gui --open sprite.png --export sprite_out.png --result result.json
```

| 引数 | 意味 |
| --- | --- |
| `--open PATH` | 開く作品JSON（`.json`）または画像（PNG・WebP・BMP・JPEG・GIF）。他の引数は `--open` と一緒に使います |
| `--canvas N` または `--canvas W H` | 画像を開くときの作品の大きさ。省略時は画像の大きさ |
| `--export PATH` | 「書き出して終了」の書き出し先（`.png`）。指定時だけ、ファイル メニューに「書き出して終了」が出ます |
| `--export-size N` または `--export-size W H` | 書き出しの解像度。省略時は作品の表示中の大きさ。`--export` と一緒に使います |
| `--overwrite` | 書き出し先に既存のファイルがあるとき、上書きを許します。省略時は既存のファイルを上書きしません。`--export` と一緒に使います |
| `--result PATH` | 終了時の結果を書くJSONファイル |

大きさの値は1以上8192以下の整数です（画素数は33,177,600以下）。誤りや読めない対象があると、理由を標準エラーに出して終了値2で終了します。

終了値で結果を判定します。

| 終了値 | 意味 | 結果ファイルの `status` |
| --- | --- | --- |
| 0 | 書き出して終了した | `exported` |
| 2 | 引数・読込・書き出し先の誤り | `error`（`message` に理由） |
| 3 | 書き出さずに閉じた（書き出し先は変わりません） | `cancelled` |

結果ファイル（UTF-8のJSON）の例:

```json
{"version": 1, "status": "exported", "output": "sprite_out.png", "width": 64, "height": 64}
```

未保存の変更があるまま閉じると、「保存せずに閉じますか」と確認します。「はい」で終了値3、「いいえ」で閉じません。詳細は[起動引数の設計](docs/design/gui-launch-args.md)にあります。

## 仕様・APIリファレンス

- [共通Command API](docs/Command_API.md)
- [非破壊解像度と保存形式](docs/Non_destructive_resolution.md)
- [CLI細部編集の仕様](docs/CUI_detail_operations.md)
- [GUI・Shell・ゲームエンジン・AI向けの操作仕様（今後の要件を含む）](docs/ユーザー操作インターフェース仕様.md)

## ライセンス

このプロジェクトは [MIT License](LICENSE) の下で公開します。依存ライブラリにはそれぞれのライセンスが適用されます。

このソフトウェアは、MIT License の条件を守れば、自由に使い、複製し、改変し、再配布できます。

**専用設計の依頼について**: 特定の利用者のために、専用の設計や機能を持つドット絵エディタを作る依頼（受注制作）は、事前に作者へ相談してください。内容や条件は、相談の上で決めます。
