# Unity版（C# 組み込みパッケージ）の設計

> 目的: Unity 製のゲームや開発ツールに組み込むドット絵エディタ部品について、Rust版と同じ仕様（作品形式・PNG・上限・パレット）を C# で実装する方式と残りの作業を定める。
> 状態: 一部実装（`unity/Runtime/`。Unity Editor での動作は未確認。パレット・配布の整備は未実装）
> 最終確認日: 2026-12-25
> 関連: [組み込みライブラリ](library-embedding.md)、[CLI契約](../CLI契約.md)、[画像形式の対応](image-formats.md)、[GUI操作性](gui-usability.md)、[PNG読込](cli-import-image.md)、[8K設計](canvas-size-8k.md)
> 対象: [Issue #199](https://github.com/tomiya7688/dot_editor/issues/199)

## 要約

- Unity版は、Rust版とは別の成果物です。C ABI を呼ばず、同じ仕様を C# で実装します。
- Issue #199 のとおり、単独のアプリではなく組み込み用の部品（UPM パッケージ `jp.dot-editor.core`）です。
- 作成・描画・取り消し・JSON v2 の読み書き・PNG の書き出しと取込は実装済みです。
- 残りは、Unity Editor での確認、配布の整備、パレット、Rust版との一致確認です。
- 仕様の正本は Rust Core です。違いが見つかった場合は Unity 版を直します。

## 1 目的・範囲

| 区分 | 内容 |
| --- | --- |
| 対象 | 組み込み先の C# コードから呼ぶ編集機能（描画・保存・読込・書き出し）と、Unity パッケージとしての配布 |
| 対象外（初版） | 画面部品（GUI）、単独のアプリ、ネイティブライブラリの同梱 |

Issue #199 の本文は、共通の C ABI（#197）を呼ぶ C# ラッパーを想定し、#197 に依存すると書いています。現在の実装は C# だけで動くため、この設計では C ABI に依存しない方式を採ります。理由: 実装とテストが既にあり、OS・CPU ごとのネイティブライブラリを配らずに済むためです。代わりに、仕様の一致をテストで守ります（5節）。

## 2 対象の Unity と配布方法

| 項目 | 決定 | 理由 |
| --- | --- | --- |
| 対応版 | Unity 2021.3 以降 | `unity/package.json` の宣言と同じで、長期サポート版を下限にできるためです |
| 配布 | UPM の Git URL（`?path=/unity` とタグの指定） | レジストリの運営やアカウントなしで版を固定して配れるためです |
| 版の番号 | `package.json` の `version`。初版は 0.1.0 | C ABI に依存せず、独立して直せるためです |
| 依存 | なし。`noEngineReferences: true` | Unity なしでも `dotnet test` で検証できるためです |

Git URL で入れたパッケージは書き換えできないため、Unity の `.meta` ファイルがないファイルは読み込まれません。現在の `unity/` には `.meta` がなく、この状態では配布できません。

## 3 現状（`unity/` で確認した事実）

| ファイル | 役割 |
| --- | --- |
| `Project.cs` | レイヤー付きの作品、取り消し・やり直し、合成、JSON の読み書き、PNG の書き出し |
| `PixelCanvas.cs`・`ResolutionField.cs`・`Frac.cs` | 1レイヤーの画素、分割、保持細部 |
| `Rgba.cs`・`MiniJson.cs` | 色と JSON |
| `PngWriter.cs`・`DotArtPng.cs` | PNG と完成絵形式（dtEd） |
| `PngReader.cs`・`ImageFit.cs` | PNG の復号、縮小と中央配置 |
| `CanvasRatioPreset.cs` | 作品の比率の定型 |
| `PixelBudgetExceededException.cs` | 保持画素数の上限超過 |

`unity/Tests~/`（xunit、net8.0）は、2026-12-25 の `dotnet test` で 89 件すべて成功しました。Unity Editor では確認していません。

## 4 仕様

### 4.1 作品形式

- 保存形式は JSON v2 です。`Project.ToJson` が書き、`Project.FromJson` が v1 と v2 を読みます。Unity 版独自の形式は作りません。
- レイヤー、保持細部、分割記録、派生値の `pixels` と `refined_cells` の規則は Rust Core と同じにします。読込では不整合を拒否します。
- 編集の履歴は保存しません。
- ファイルの読み書きは呼び出し側が行います。安全な置き換え（一時ファイルから移動）は、呼び出し側の責任として利用例に書きます。理由: 保存先の制約がプラットフォームごとに違うためです。

### 4.2 PNG

- 書き出しは `ExportPng`（表示の寸法、または指定の解像度）と `ExportDotArtPng`（dtEd 付き）です。色数が 65,536 を超える場合は dtEd なしの PNG にします。
- 取込は `PngReader` が PNG を復号し、作品より大きい画像は縮小して中央に置き、拡大はしません。
- BMP・JPEG・GIF・WebP はパッケージ内で復号しません。Unity の `ImageConversion.LoadImage` などで得た画素を `ImportImage` に渡します（`LoadImage` の対応形式は PNG と JPEG が中心のため、他の形式は初版の対象外です）。
- Rust版とのバイト列の一致は求めず、復号した画素と dtEd の内容の一致を求めます。理由: 圧縮の実装が違うとバイト列は変わるためです。

### 4.3 上限

| 項目 | 値 | Unity 版の現状 |
| --- | --- | --- |
| 辺 | 8192 | `Project.MaxDimension` |
| 総画素数 | 33,177,600 | `Project.MaxPixels` |
| レイヤー数 | 256 | `Project.MaxLayers` |
| 保持画素数の合計 | 1,090,519,040 | `Project.DefaultMaxPixels`（指定で変更可） |
| PNG 取込の入力と展開後 | 各 256 MiB | 未対応（追加します） |
| 取り消しの段数 | 50（Rust Core） | 1000。50 に合わせます |

取り消しの段数を合わせる理由は、大きい作品で履歴がメモリを使い切るのを防ぎ、挙動を Rust版とそろえるためです。8K の作品を Unity で扱えるメモリと時間は、未計測です。

### 4.4 パレット

- 既定のパレットは `shared/default_palette.json` の14色（基本の8色と灰色の6段）を、同じ順で持ちます。Unity 版には未実装です。
- 保存形式は、他の版と同じ `palettes.json`（`format` は `dot-editor-palettes`、`version` は 1）です。名前は1〜40文字で重複不可、色は `#rrggbb` を1〜64色、パレットは50件まで、ファイルは 1 MiB 以下です。
- パッケージは文字列との相互変換と検査だけを持ち、保存先とロックは呼び出し側が決めます。理由: 部品が利用者の設定フォルダへ勝手に書くと、組み込み先の方針と衝突するためです。デスクトップ版とファイルを共有して同時に書く場合は、[GUI操作性](gui-usability.md)のロック規則が必要です。
- パレットは作品の JSON v2 に入れません。

## 5 一致の確認

- 正解は Rust CLI（`pixel-cli`）です。同じ操作列を CLI と C# で実行し、JSON の内容と PNG の画素を照合します。
- 既定パレットは `shared/default_palette.json` と照合します。
- CI で `dotnet test` を実行します。Unity Editor の確認はライセンスが必要なため、CI には入れず手動の手順にします。

## 6 実装単位（子 Issue 候補）

Issue はまだ作りません。

1. 配布の整備: `.meta` の追加、README と利用例（`Samples~`）、タグ付けの手順。Git URL で導入できることを条件にします。
2. Unity 2021.3 での確認: 読込、コンパイル（`System.Numerics`・圧縮を含む）、描画から書き出しまでの確認。IL2CPP のビルドも1回確認します。
3. Rust CLI との照合テストと CI への組み込み。
4. 上限の一致: 取り消しの段数を 50 にし、PNG 取込の 256 MiB 上限を足します。
5. パレット: 既定の14色と `palettes.json` の相互変換・検査。
6. 8K の作品のメモリと時間の計測。

順序は 1 → 2 です。3〜5 は独立して進められ、6 は 2 の後に行います。

## 7 未決事項

1. Unity の下限版。推奨: 2021.3 のまま。手元で確認できる版がそれより新しい場合は、確認した版を下限にします。
2. 公開先。推奨: Git URL のみ。公開レジストリへの登録は所有者が決めます。
3. 画面部品（GUI）の提供。推奨: 初版の後に、利用の要望があれば別の Issue にします。
4. Unity の `Texture2D` との変換を同梱するか。推奨: `Samples~` に置き、本体は `UnityEngine` に依存させません。

## 8 完了の条件との対応

| Issue #199 の条件 | この設計 |
| --- | --- |
| 対象の Unity 版と配布方法が決まっている | 2節（実機確認と公開レジストリは7節） |
| 実装の単位に分けられている | 6節 |
