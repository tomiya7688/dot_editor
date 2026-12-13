# Rust版CLIのPNG読込の詳細設計（IM1実装済み・IM2未実装）

対象: [Issue #148](https://github.com/tomiya7688/dot_editor/issues/148)（親）と、子の[#152](https://github.com/tomiya7688/dot_editor/issues/152)（復号器）。正本の契約は[CLI契約](../CLI契約.md)です。状態: IM1（復号器、#152）は実装済み、IM2（`import image`コマンド、#148）は設計案です。最終確認日: 2026-12-13。

## 要約

Rust版 `pixel-cli` に、PNG画像を作品へ読み込むコマンド `import image` を足します。結果は参照実装（Python版 `edit --import-image`）と一致させます。PNGの復号は、書き出し側（`png_export.rs`）と同じ方針で、**外部のcrateを足さず自前で実装**します。

## 背景・目的・入口

ゲームなどの利用側には、すでにPNG素材があります。いまPNGを作品へ読めるのは、Python版（Pillowが必要）とGUIだけです。利用者が最初に行う操作は、次のとおりです。

```text
pixel-cli import image -i character.png --project art.json
pixel-cli export png --resolution 64 64 -o out.png --project art.json
```

コマンド名と引数は仮です。既存の `--json`、`--dry-run`、`--if-revision`、`batch apply`、コマンドカタログの規則に合わせて、IM2の実装時に[CLI契約](../CLI契約.md)へ確定します。

## 現状（2026-12-05、ソースで確認）

| 項目 | 現状 |
| --- | --- |
| Rust Core | `hyper-dot-core` の依存は `serde` と `serde_json` だけ。PNGは書き出し（`png_export.rs`、無圧縮deflate）のみで、復号はない |
| Rust CLI | 画像を読み込むコマンドがない |
| Python版 | `PixelBackend.import_image`: RGBAへ変換し、拡大せず、縦横比を保って最近傍で縮小し、中央へ置いて履歴付きで確定する |
| 取込先 | Python版は作品の全体フィールドを置き換える。「選択中のレイヤー」への取込は、Rustのレイヤー表現との対応を未確認（未決の1を参照） |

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
| 上限 | 幅・高さ 各4096以下、総画素数 4,194,304以下（どちらも作品の上限と同じ）、入力 64 MiB 以下、展開後（フィルタバイト込み）64 MiB 以下。IHDRの段階で検査し、展開は期待の大きさを上限に止める |
| 展開器 | 自前のDEFLATE。ストアド・固定・可変ハフマン。過剰割り当ての符号・窓より前の距離・出力過剰・入力の途中切れは全てエラーで、配列の参照は境界を検査する |
| エラー種別 | `Signature`・`Crc`・`ChunkLength`・`InvalidHeader`・`ChunkOrder`・`Inflate`・`InvalidFilter`・`InvalidPalette`・`DataTooShort`・`DataTooLong`・`LimitExceeded(Dimension/Pixels/DecodedBytes/FileBytes)`・`Unsupported`。CLIの`invalid_image`・`unsupported_image`への対応はIM2で決める |

既知の差: グレー2bit等で`tRNS`がある画像は、Pillowの`convert("RGBA")`が透過を落とすことがあります。本復号器は仕様どおり（標本値の一致で透明）に扱います。IM2のPython互換テストでは、この入力を対象外にするか、差として明記してください。

## 流れ／部品の責務

| 部品 | 責務 |
| --- | --- |
| `hyper-dot-core::png_import`（新規、IM1） | バイト列からRGBA画像（幅・高さ・画素）を作る。ファイルを読まない |
| `hyper-dot-core`（IM2） | 画像をキャンバスへ合わせる（上の5手順）。作品を変える入口は既存の編集APIに合わせる |
| `hyper-dot-cli::import_commands`（新規、IM2） | 引数の検証、ファイル読込（読込前に大きさを確認）、既存の保存経路（ロック・revision・原子的置換）での保存 |

## 失敗時の扱い

| 状況 | 結果 |
| --- | --- |
| ファイルがない・読めない | 既存の入出力エラー。作品は変わらない |
| PNGでない・壊れている・上限超え・非対応 | `invalid_image`または`unsupported_image`（種別名はIM2でCLI契約に確定）。作品は変わらず、一時ファイルを残さない |
| `--dry-run` | 復号と合わせまでを行い、保存しない |
| revision不一致・ロックタイムアウト | 既存の`revision_conflict`・`project_busy`。作品は変わらない |

## 検証

| 種別 | 内容 |
| --- | --- |
| 自動（IM1、実装済み。25件の参照PNG: 全15組合せ・tRNS 7件・圧縮方式3件。壊れた入力の表は40件超、切り詰めと全ビット反転は4万回超） | 色種別とビット深度の全組合せの参照PNG（Pillowで生成し、期待のRGBAを併置）で画素が一致。壊れた入力の表（署名・CRC・長さ・inflate・上限）が全てエラーでpanicしない |
| 自動（IM2） | 透明を含むPNG、大きいPNG、小さいPNG、壊れたPNGで実バイナリのテスト。Python版との互換テスト（同じ入力で不透明画素が一致）。失敗した読込で作品のバイト列が不変 |
| 人の確認 | なし（CLIのみ） |

## 実装の順序・受け入れ条件

| 実装単位 | 対応Issue番号 | 依存Issue | 対象コード/テスト | 完了条件 |
| --- | --- | --- | --- | --- |
| IM1 PNG復号器（実装済み） | #152 | なし | `hyper-dot-core/src/png_import*.rs`、`tests/png_import.rs`、`tests/fixtures/png_import/` | 全組合せの画素一致と、壊れた入力が全てエラー |
| IM2 `import image`コマンド | #148 | #152 | `hyper-dot-cli`、`docs/CLI契約.md`、SKILL、コマンドカタログ、Python互換テスト | #148の完了条件4件 |

## 未決・リスク・対象外

1. 取込先の「選択中のレイヤー」と、Python版の「作品全体の置換」の違い。Rust版のレイヤー編集APIを確認し、Python版と結果が一致する範囲をIM2の前に決める。
2. （決定済み、IM1）アニメーションPNG（acTL）は先頭のIDATだけを使う。
3. 自前の復号器は攻撃面になる。依存を足す案（`png` crate）は、供給網の方針（[供給網の設計](supply-chain-security.md)）の審査が要るため採らない。自前の実装は、上限とfuzz風の壊れ入力テストで守る。
4. 対象外: JPEG・BMP、インターレース、色管理（ICC、gAMA）。
