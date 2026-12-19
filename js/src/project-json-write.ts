import { CanvasState, type SplitCell } from "./canvas-state.js";
import { encodeColor } from "./color.js";
import { DotEditorError } from "./errors.js";
import { FieldBounds } from "./field-bounds.js";
import type { ProjectData } from "./project-json.js";
import { Raster, type Size } from "./raster.js";
import { FieldPatch, MAX_COORDINATE } from "./resolution-field.js";

/**
 * {
 *   "責務": "作品の記録を、保存形式（JSON v2）の文字列にする（読込の規則は project-json.ts にある）",
 *   "処理": ["1: 寸法・保持細部・分割記録・レイヤーを、保存形式の欄の並びに直して JSON にする"],
 *   "補足": "project-json.ts の上限の規模を保つため、書き出しの部分を分けた"
 * }
 */

/**
 * {
 *   "責務": "分数の矩形を、保存形式の [[分子, 分母] × 4] にする",
 *   "処理": [
 *     "1: 4つの分数を [分子, 分母] にする",
 *     "2: 分子・分母が上限を超えないかを確かめる"
 *   ],
 *   "引数": {
 *     "bounds": "矩形"
 *   },
 *   "戻り値": "保存形式の矩形",
 *   "エラー": "上限を超えると resource_limit"
 * }
 */
function boundsSource(bounds: FieldBounds): number[][] {
  const out = [bounds.left, bounds.top, bounds.right, bounds.bottom].map((c) => c.toFraction());
  if (out.some(([n, d]) => n > MAX_COORDINATE || d > MAX_COORDINATE)) {
    throw new DotEditorError("resource_limit", "分数の座標が上限を超えています");
  }
  return out;
}

/**
 * {
 *   "責務": "画像を、保存形式の画素の格子（行優先の配列）にする",
 *   "処理": ["1: 各画素を encodeColor で文字列か null にする"],
 *   "引数": {
 *     "raster": "画像"
 *   },
 *   "戻り値": "画素の格子 pixels[y][x]",
 *   "エラー": "なし"
 * }
 */
function rasterSource(raster: Raster): Array<Array<string | null>> {
  const rows: Array<Array<string | null>> = [];
  for (let y = 0; y < raster.height; y++) {
    const row: Array<string | null> = [];
    for (let x = 0; x < raster.width; x++) {
      row.push(encodeColor(raster.sample(x, y)));
    }
    rows.push(row);
  }
  return rows;
}

/**
 * {
 *   "責務": "保持細部のパッチ1つを、保存形式の retained_field の要素にする",
 *   "処理": [
 *     "1: 画像付きなら画像の寸法と画素、単色なら [1,1] と単色にする",
 *     "2: 表示範囲・元画像の範囲・差分を添える"
 *   ],
 *   "引数": {
 *     "patch": "パッチ"
 *   },
 *   "戻り値": "保存形式のパッチ",
 *   "エラー": "上限超過は resource_limit"
 * }
 */
function patchSource(patch: FieldPatch): Record<string, unknown> {
  const data = patch.sourceData();
  let resolution: number[];
  let pixels: Array<Array<string | null>>;
  if (data.raster) {
    resolution = [data.raster.width, data.raster.height];
    pixels = rasterSource(data.raster);
  } else {
    resolution = [1, 1];
    pixels = [[encodeColor(data.color)]];
  }
  return {
    clip: boundsSource(patch.bounds),
    extent: boundsSource(data.extent),
    resolution,
    pixels,
    offset: [...patch.offset],
  };
}

/**
 * {
 *   "責務": "分割記録を、保存形式の並び（寸法・座標の順）にする",
 *   "処理": [
 *     "1: 寸法（幅・高さ）、x、y の順で並べ替える",
 *     "2: 寸法・座標・基準色・expanded を書く"
 *   ],
 *   "引数": {
 *     "splits": "分割記録の並び"
 *   },
 *   "戻り値": "並べ替えた分割記録（保存形式）",
 *   "エラー": "なし"
 * }
 */
function sortedSplits(splits: readonly SplitCell[]): SplitCell[] {
  return [...splits].sort(
    (p, q) =>
      p.resolution.width - q.resolution.width ||
      p.resolution.height - q.resolution.height ||
      p.x - q.x ||
      p.y - q.y,
  );
}

/**
 * {
 *   "責務": "現在の格子で分割されたセルの、子セルの色（refined_cells）を求める",
 *   "処理": [
 *     "1: 並べ替えた分割記録のうち、現在の格子のものを選ぶ",
 *     "2: 各親セルについて、子の 2×2 の色を sampleChild で求める"
 *   ],
 *   "引数": {
 *     "canvas": "状態"
 *   },
 *   "戻り値": "refined_cells の配列（保存形式）",
 *   "エラー": "なし"
 * }
 */
export function refinedCells(canvas: CanvasState): unknown[] {
  const cells: unknown[] = [];
  for (const split of sortedSplits(canvas.splits)) {
    if (split.resolution.width !== canvas.width || split.resolution.height !== canvas.height) {
      continue;
    }
    const children: Array<Array<string | null>> = [];
    for (let cy = 0; cy < 2; cy++) {
      const row: Array<string | null> = [];
      for (let cx = 0; cx < 2; cx++) {
        row.push(encodeColor(canvas.sampleChild(split.x, split.y, cx, cy)));
      }
      children.push(row);
    }
    cells.push({ x: split.x, y: split.y, expanded: split.expanded, children });
  }
  return cells;
}

/**
 * {
 *   "責務": "1レイヤーの状態を、保存形式の source の欄（pixels・保持欄・refined_cells）にする",
 *   "処理": [
 *     "1: 描画結果を pixels にする",
 *     "2: 保持細部のパッチと分割記録を並べる",
 *     "3: 分割記録があれば refined_cells を添える"
 *   ],
 *   "引数": {
 *     "canvas": "状態"
 *   },
 *   "戻り値": "source の欄",
 *   "エラー": "上限超過は resource_limit"
 * }
 */
function canvasSource(canvas: CanvasState): Record<string, unknown> {
  const out: Record<string, unknown> = {
    pixels: rasterSource(canvas.render()),
    retained_field: canvas.field.patches.map(patchSource),
    retained_splits: sortedSplits(canvas.splits).map((s) => ({
      resolution: [s.resolution.width, s.resolution.height],
      x: s.x,
      y: s.y,
      base: encodeColor(s.base),
      expanded: s.expanded,
    })),
  };
  const cells = refinedCells(canvas);
  if (cells.length > 0) {
    out.refined_cells = cells;
  }
  return out;
}

/**
 * {
 *   "責務": "作品の記録を、JSON v2 の文字列にする",
 *   "処理": [
 *     "1: ルートの既知の欄（version・canvas_size・resolution・active_layer・layers）を並べる",
 *     "2: 各レイヤーの source を canvasSource で作り、未知のキーを残す"
 *   ],
 *   "引数": {
 *     "data": "作品の記録"
 *   },
 *   "戻り値": "JSON v2 の文字列（履歴は含まない）",
 *   "エラー": "上限超過は resource_limit"
 * }
 */
export function serializeProject(data: ProjectData): string {
  const layers = data.layers.map((layer) => ({
    name: layer.name,
    visible: layer.visible,
    source: {
      version: 2,
      canvas_size: data.width,
      resolution: [data.width, data.height],
      ...canvasSource(layer.canvas),
      ...layer.extraSource,
    },
    ...layer.extraLayer,
  }));
  const root = {
    version: 2,
    canvas_size: data.width,
    resolution: [data.width, data.height],
    active_layer: data.activeLayer,
    layers,
    ...data.extraRoot,
  };
  return JSON.stringify(root);
}

