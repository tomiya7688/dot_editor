# @dot-editor/core（JavaScript 組み込みライブラリ）

> 目的: Dot Editor の作品データ（JSON v2）の読み書き、画素の描画、取り消し・やり直しを、JavaScript だけで行う部品。ブラウザと Node.js で動きます。
> 状態: 実装済み（初版）。未公開（`private` 指定）。格子の変更・分割・細部の破棄・レイヤーの追加と削除・PNG 書き出しを含みます。

## 要約

- 依存はありません（実行時）。開発時のみ TypeScript と vitest を使います。
- 作品の保存形式は JSON v2（レイヤー付き）です。Python版・Rust版と同じ形式です（Rust/Python が書いたフィクスチャを読めることを、テストで確認しています）。
- 範囲: 作品の新規作成、JSON v2 の読込・書出し、画素の描画・消去・取得、分割と細部の破棄、格子（解像度）の変更、レイヤーの追加と削除、取り消し・やり直し（上限50件）、表示中レイヤーの合成（RGBA）、PNG 書き出し。未実装の操作は [設計](../docs/design/js-version.md) の「未実装」を参照。
- 保持細部（非破壊の解像度）も、Rust Core と同じ規則で読み書き・編集します。正解は Rust CLI で、遷移の照合テストで確かめています。
- ファイルの入出力は含みません（呼び出し側が行います）。

## 使い方

```ts
import { Document } from "@dot-editor/core";

const doc = Document.create(16, 16);
doc.paint(3, 4, "#FF8800");
doc.undo();
const json = doc.toJson();          // JSON v2 の文字列
const rgba = doc.renderRgba();      // 表示の寸法の RGBA（nativeResolution() で寸法を得る）
const png = doc.toPng();            // PNG（完成絵の dtEd 付き）
doc.addLayer("補助");                // 最上層に追加して選択
doc.setResolution(32, 32);          // 全レイヤーの格子を変える
```

エラーは `DotEditorError` で、`code` は CLI契約と同じ種別名（`usage`・`out_of_bounds`・`invalid_project`・`invalid_color`・`resource_limit`）です。

## 開発

```bash
npm install
npm test          # vitest（遷移の照合を含む）
npm run typecheck # tsc --noEmit
npm run build     # dist/ を生成
```

遷移の照合の生成（`test/fixtures/oracle/transitions.json`）は、`pixel-cli` を実行ファイルの場所で指定して行います: `python3 test/oracle/generate.py <pixel-cli> test/fixtures/oracle/transitions.json`

## 参照

- 保存形式: [CLI契約](../docs/CLI契約.md)「保存形式と保存の安全性」、フィクスチャ `test/fixtures/`（`tests/fixtures/project_json/` の複製）
- 設計: [JavaScript版の設計](../docs/design/js-version.md)
- 組み込みライブラリの全体方針: [組み込みライブラリの設計](../docs/design/library-embedding.md)
