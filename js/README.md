# @dot-editor/core（JavaScript 組み込みライブラリ）

> 目的: Dot Editor の作品データ（JSON v2）の読み書き、画素の描画、取り消し・やり直しを、JavaScript だけで行う部品。ブラウザと Node.js で動きます。
> 状態: 初版（未公開。`private` 指定）。

## 要約

- 依存はありません（実行時）。開発時のみ TypeScript と vitest を使います。
- 作品の保存形式は JSON v2（レイヤー付き）です。Python版・Rust版と同じ形式です（Rust/Python が書いたフィクスチャを読めることを、テストで確認しています）。
- 初版の範囲: 作品の新規作成、JSON v2 の読込・書出し、画素の描画・消去・取得、取り消し・やり直し（上限50件）、表示中レイヤーの合成（RGBA）。
- 保持細部（`retained_field`・`retained_splits`）を持つレイヤーは、読み書きはできますが、画素の編集は拒否します（`retained_detail_unsupported`）。Rust/Python 版と同じ規則で編集する仕組みは、この版にはありません。
- PNG の書き出し、ファイルの入出力、レイヤーの追加・削除は含みません（呼び出し側が行います）。

## 使い方

```ts
import { Document } from "@dot-editor/core";

const doc = Document.create(16, 16);
doc.paint(3, 4, "#FF8800");
doc.undo();
const json = doc.toJson();          // JSON v2 の文字列
const rgba = doc.renderRgba();      // 幅×高さ×4 バイトの RGBA
```

エラーは `DotEditorError` で、`code` は CLI契約と同じ種別名（`usage`・`out_of_bounds`・`invalid_project`・`invalid_color`・`retained_detail_unsupported`）です。

## 開発

```bash
npm install
npm test          # vitest
npm run typecheck # tsc --noEmit
npm run build     # dist/ を生成
```

## 参照

- 保存形式: [CLI契約](../docs/CLI契約.md)「保存形式と保存の安全性」、フィクスチャ `test/fixtures/`（`tests/fixtures/project_json/` の複製）
- 組み込みライブラリの全体方針: [組み込みライブラリの設計](../docs/design/library-embedding.md)
