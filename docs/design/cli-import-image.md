# Rust版CLIのPNG読込の詳細設計（IM1・IM2実装済み）

対象: [Issue #148](https://github.com/tomiya7688/dot_editor/issues/148)（親）と、子の[#152](https://github.com/tomiya7688/dot_editor/issues/152)（復号器）。正本の契約は[CLI契約](../CLI契約.md)です。状態: IM1（復号器、#152）とIM2（`import image`コマンド、#148）は実装済みです。最終確認日: 2026-12-13。

## 要約

Rust版 `pixel-cli` に、PNG（と単位CからはWebP）の画像を作品へ読み込むコマンド `import image` を足します。結果は参照実装（Python版 `edit --import-image`）と一致させます。PNGの復号は、書き出し側（`png_export.rs`）と同じ方針で、**外部のcrateを足さず自前で実装**します。

## 背景・目的・入口

ゲームなどの利用側には、すでにPNG素材があります。いまPNGを作品へ読めるのは、Python版（Pillowが必要）とGUIだけです。利用者が最初に行う操作は、次のとおりです。

```text
pixel-cli import image -i character.png --project art.json
pixel-cli export png --resolution 64 64 -o out.png --project art.json
```

コマンド名と引数は[CLI契約](../CLI契約.md)の「PNGの取込（`import image`）」に確定しました（`-i`/`--input`、共通の`--dry-run`・`--if-revision`）。`batch apply`の操作にはしません（取込のファイル読込と復号が件数分に増えるため。`import.image`のopは未知のopとして拒否されます）。

## 現状（2026-12-05、ソースで確認）

| 項目 | 現状 |
| --- | --- |
| Rust Core | `hyper-dot-core` の依存は `serde` と `serde_json` だけ。PNGは書き出し（`png_export.rs`、無圧縮deflate）のみで、復号はない |
| Rust CLI（IM2で実装） | `import image -i PATH`。通常のレイヤーを1つ、最上位へ追加する（既存のレイヤー・解像度・選択は変えない） |
| Python版 | `LayeredPixelCanvas.import_image`（CLIの`edit --import-image`とGUIの「画像を読み込む」が使う）: RGBAへ変換し、拡大せず、縦横比を保って最近傍で縮小し、中央へ置いた通常レイヤーを最上位へ追加し、作品の履歴へ記録する。1枚の`PixelCanvas.import_image`は、その1枚の画素を置き換える部品として残る |
| 取込先 | 通常のレイヤーを1つ追加する（背景レイヤーではない）。名前は「画像」で、使われていれば「画像2」「画像3」…。表示状態は表示、選択は変えない。画像の透明な部分はそのレイヤーの透明で、下のレイヤーの絵を消さない（未決の1を参照） |

## 契約／仕様

### 画像の合わせ方（Python版と同一にする）

| 手順 | 規則 |
| --- | --- |
| 1 | 画像をRGBA 8bitへ変換する |
| 2 | `ratio = min(1, W/w, H/h)`（キャンバス W×H、画像 w×h）。拡大はしない |
| 3 | `target = (max(1, round(w*ratio)), max(1, round(h*ratio)))`。`round` はPythonの丸め（偶数丸め）と同じにする |
| 4 | 最近傍で `target` へ縮小する。出力の画素 `x` は入力の `floor((x + 0.5) * w / target_w)` を使う（Pillowの規則） |
| 5 | 透明のキャンバスの `((W - target_w) / 2, (H - target_h) / 2)`（切り捨て）へ置く |

### 復号器（IM1、実装済み）

実装は `hyper-dot-core/src/png_import.rs`（展開器は `png_import/inflate.rs`）です。公開APIは `decode_png(&[u8]) -> Result<Raster, PngImportError>` で、依存は標準ライブラリだけです。

| 項目 | 内容 |
| --- | --- |
| 対応 | 非インターレース。色種別0/2/3/4/6、ビット深度1/2/4/8/16（有効な15組合せ）。tRNS（パレット・グレー・RGBの透過色）。フィルタ0〜4。IDATは複数に分かれていてもよい。出力はRGBA 8bit。16bitは上位バイト、8bit未満のグレーは最大値が255になるよう拡大（Pillowと同じ） |
| 非対応 | インターレース（Adam7）は`Unsupported`。未知の必須チャンク（先頭が大文字）も`Unsupported`。色管理（gAMA・iCCP・sRGB・cHRM）は読み飛ばし、結果へ反映しない |
| アニメーションPNG（未決2の決定） | 先頭のIDATだけを使う。acTL・fcTL・fdATは補助チャンクとして読み飛ばす。エラーにはしない |
| 検証 | 署名、IHDR（長さ13・0でない寸法・色種別と深度の組合せ・圧縮方式0・フィルタ方式0）、全チャンクのCRC32、チャンク長と入力の長さ、zlibヘッダ、Adler-32、IDAT直後の余りの有無、フィルタ種別、展開後の長さの一致（不足・過剰を区別）、パレット索引・tRNSの長さ |
| 上限 | 幅・高さ 各4096以下、総画素数 4,194,304以下（どちらも作品の上限と同じ）、入力 256 MiB 以下、展開後（フィルタバイト込み）256 MiB 以下。IHDRの段階で検査し、展開は期待の大きさを上限に止める |
| 展開器 | 自前のDEFLATE。ストアド・固定・可変ハフマン。過剰割り当ての符号・窓より前の距離・出力過剰・入力の途中切れは全てエラーで、配列の参照は境界を検査する |
| エラー種別 | `Signature`・`Crc`・`ChunkLength`・`InvalidHeader`・`ChunkOrder`・`Inflate`・`InvalidFilter`・`InvalidPalette`・`DataTooShort`・`DataTooLong`・`LimitExceeded(Dimension/Pixels/DecodedBytes/FileBytes)`・`Unsupported`。CLIへの対応はIM2で確定（下の表） |

既知の差: グレー2bit等で`tRNS`がある画像は、Pillowの`convert("RGBA")`が透過を落とすことがあります。本復号器は仕様どおり（標本値の一致で透明）に扱います。IM2のPython互換テストはこの入力を含めません（対象外）。

## 流れ／部品の責務

| 部品 | 責務 |
| --- | --- |
| `hyper-dot-core::png_import`（新規、IM1） | バイト列からRGBA画像（幅・高さ・画素）を作る。ファイルを読まない |
| `hyper-dot-core::image_fit`（IM2） | `fit_image`が上の5手順でキャンバスへ合わせ、`add_image_layer`が合わせた結果を通常のレイヤーとして最上位へ追加する（`LayeredCanvas::add_raster_layer`。追加前の状態を作品の履歴へ記録し、失敗時は作品を変えない）。最近傍の位置はPillowと同じ倍精度の足し込み（掛け算や整数の式は、境界で1ずれるため使わない） |
| `hyper-dot-cli::import_commands`（IM2） | 引数の検証、ファイル読込（読込前に大きさを確認）、復号、レイヤーの追加。保存は既存の編集経路（ロック・revision・原子的置換）に任せる |

## 失敗時の扱い

| 状況 | 結果 |
| --- | --- |
| ファイルがない・読めない | 既存の入出力エラー。作品は変わらない |
| PNGの署名がない・非対応（インターレース等） | `unsupported_image`。作品は変わらず、一時ファイルを残さない |
| 壊れている（CRC・長さ・展開・フィルタ・パレット・データ量） | `invalid_image`。同上 |
| 上限超え（寸法・総画素数・展開後・入力の大きさ） | `resource_limit`。同上 |
| `--dry-run` | 復号と合わせまでを行い、保存しない |
| revision不一致・ロックタイムアウト | 既存の`revision_conflict`・`project_busy`。作品は変わらない |

## 検証

| 種別 | 内容 |
| --- | --- |
| 自動（IM1、実装済み。25件の参照PNG: 全15組合せ・tRNS 7件・圧縮方式3件。壊れた入力の表は40件超、切り詰めと全ビット反転は4万回超） | 色種別とビット深度の全組合せの参照PNG（Pillowで生成し、期待のRGBAを併置）で画素が一致。壊れた入力の表（署名・CRC・長さ・inflate・上限）が全てエラーでpanicしない |
| 自動（IM2、実装済み） | `hyper-dot-cli/tests/import_image.rs`（6件）: 透明を含むPNG（層が増え既存の画素と選択が残る）、2回の取込（名前が重ならない）、上限ちょうどの2048x2048、拡大しない小さいPNG、壊れたPNG（CRC・切り詰め・PNGでない・インターレース・寸法超え・欠落ファイル）で実バイナリを起動し、種別名と、失敗時に作品のバイト列が不変なことを確認。`--dry-run`と`--input`欠落も確認。`image_fit`の単体テスト6件（縮小・中央配置・拡大しない・偶数丸め・Pillowの境界・レイヤー追加で既存と選択が残りUndoで戻る・名前が重ならない）。Python互換は`scripts/test_rust_cli_compat.py`（CIで実行）: Pillow製のPNG52件（RGBA・RGB・パレット・グレー・乱数サイズ40件）を、背景に1画素を塗った作品へ取り込み、層が「背景」「画像」になり背景の画素が残ることと、画像レイヤーがPython版`LayeredPixelCanvas.import_image`と、透明度は全画素、色は透明でない画素で一致することを確認 |
| 人の確認 | なし（CLIのみ） |

## 実装の順序・受け入れ条件

| 実装単位 | 対応Issue番号 | 依存Issue | 対象コード/テスト | 完了条件 |
| --- | --- | --- | --- | --- |
| IM1 PNG復号器（実装済み） | #152 | なし | `hyper-dot-core/src/png_import*.rs`、`tests/png_import.rs`、`tests/fixtures/png_import/` | 全組合せの画素一致と、壊れた入力が全てエラー |
| IM2 `import image`コマンド（実装済み） | #148 | #152 | `hyper-dot-cli`、`hyper-dot-core/src/image_fit.rs`、`docs/CLI契約.md`、コマンドカタログ、Python互換テスト | #148の完了条件4件 |

## 未決・リスク・対象外

1. （決定済み、通常のレイヤーを追加。利用者の決定）取込先は「通常のレイヤーを1つ追加」する。作品の解像度は変えず、既存のレイヤーと選択は残し、追加するレイヤーは背景ではない通常のレイヤーとして最上位へ置く。透明な部分はそのレイヤーの透明として扱う。Rust版とPython版（`LayeredPixelCanvas.import_image`、CLIの`edit --import-image`、GUI）は同じ動きにする。以前の決定（作品全体の置き換え・背景1層）は取り消した。名前は「画像」「画像2」…で重ならないようにする。
2. （決定済み、IM1）アニメーションPNG（acTL）は先頭のIDATだけを使う。
3. 自前の復号器は攻撃面になる。依存を足す案（`png` crate）は、供給網の方針（[供給網の設計](supply-chain-security.md)）の審査が要るため採らない。自前の実装は、上限とfuzz風の壊れ入力テストで守る。
4. （決定済み、単位C）WebP（可逆・非可逆、アルファ付き。アニメーションは先頭フレームだけ）も`import image`で取り込みます。判定は先頭の署名（`RIFF`+`WEBP`）で、WebPは`hyper_dot_core::webp_codec::decode_webp`、それ以外はPNGの復号器です。上限は同じ（辺4096・総画素数4,194,304・入力256 MiB）で、寸法は復号前にヘッダーで検査します。壊れたWebPは`invalid_image`、上限超えは`resource_limit`です。WebPの依存（`image-webp`）の選定は[画像形式の対応](image-formats.md)にあります。Python版の対応は別の単位（未着手）です。
5. （決定済み）BMP・JPEG・GIFも`import image`で取り込みます。先頭の署名（`BM`、`FF D8 FF`、`GIF87a`/`GIF89a`）で判定し、`decode_raster`で復号します（WebP判定の後、PNGの前。署名は互いに衝突しません）。GIFはアニメーションの先頭1フレームだけです。上限は同じで、寸法は復号前に検査します。壊れた入力は`invalid_image`、上限超えは`resource_limit`です。
6. 対象外: アニメーションGIFの全フレーム、インターレース、色管理（ICC、gAMA）、既存のレイヤーへの取込（選択中の層へ上書きする形）、取込先のレイヤー名の指定、`batch apply`の操作としての取込。`image_import.rs`とPNG復号器の統合は将来の課題です。拡張子に関係なく内容で判定し、どの形式でもなければ`unsupported_image`にします。
