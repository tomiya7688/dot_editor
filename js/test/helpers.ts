import { Document } from "../src/index.js";

/** レイヤー1枚分の指定（名前・表示・画素の格子 pixels[y][x]） */
export interface LayerSpec {
  name: string;
  visible?: boolean;
  pixels: Array<Array<string | null>>;
}

/**
 * {
 *   "責務": "テスト用に、指定の画素を持つレイヤーを複数持つ作品を作る（作品JSONは本体の書出しで作る）",
 *   "処理": [
 *     "1: 各レイヤーを、空の作品に画素を描いて作る",
 *     "2: それらのレイヤーを1つの作品JSONに並べ、読み直す"
 *   ],
 *   "引数": {
 *     "width": "横幅", "height": "縦幅", "specs": "レイヤーの指定（下から上）", "active": "選択中のレイヤー名（省略時は先頭）"
 *   },
 *   "戻り値": "作品",
 *   "エラー": "なし"
 * }
 */
export function docWithLayers(width: number, height: number, specs: LayerSpec[], active?: string): Document {
  const layers = specs.map((spec) => {
    const d = Document.create(width, height);
    spec.pixels.forEach((row, y) =>
      row.forEach((pixel, x) => {
        if (pixel !== null) {
          d.paint(x, y, pixel);
        }
      }),
    );
    const layer = JSON.parse(d.toJson()).layers[0];
    layer.name = spec.name;
    layer.visible = spec.visible ?? true;
    return layer;
  });
  const base = JSON.parse(Document.create(width, height).toJson());
  base.layers = layers;
  base.active_layer = active ?? specs[0]!.name;
  return Document.fromJson(JSON.stringify(base));
}
