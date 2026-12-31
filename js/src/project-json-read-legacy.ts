import { CanvasState } from "./canvas-state.js";
import { DotEditorError } from "./errors.js";
import { ResolutionField } from "./resolution-field.js";
import { MAX_SPLIT_CELLS } from "./limits.js";
import { array, invalid, isRecord, readRaster, readShape, uint } from "./project-json-read-base.js";

const MAX_SPLITS = MAX_SPLIT_CELLS;

/**
 * {
 *   "責務": "version 欄を読み、対応する版番号（1 か 2）にする",
 *   "処理": ["1: 欄の省略は 1 とみなし、1 と 2 以外を拒否する"],
 *   "引数": {"record": "作品のルートか、レイヤーの source"},
 *   "戻り値": "版番号",
 *   "エラー": "対応外の版（null を含む）は invalid_project"
 * }
 */
export function readVersion(record: Record<string, unknown>): 1 | 2 {
  const version = "version" in record ? record.version : 1;
  if (version !== 1 && version !== 2) {
    throw invalid("対応しているのは version 1 と 2 だけです");
  }
  return version;
}

/**
 * {
 *   "責務": "version 1 の単一作品を、保持細部と分割記録の状態へ移行する（Rust の legacy_canvas と同じ規則）",
 *   "処理": [
 *     "1: canvas_size を一辺とする正方形の pixels と、refined_cells（4096件以下）を確かめる",
 *     "2: 子の色を、倍の格子の局所パッチにする（細部は捨てる方針）",
 *     "3: 親の色と展開状態（省略は展開）を分割記録にする"
 *   ],
 *   "引数": {"source": "version 1 の作品か source のオブジェクト"},
 *   "戻り値": "状態",
 *   "エラー": "不正、範囲外・重複の座標、保持細部の上限超えは invalid_project"
 * }
 */
export function readLegacyCanvas(source: Record<string, unknown>): CanvasState {
  const size = uint(source.canvas_size);
  const resolution = readShape([size, size]);
  const image = readRaster(source.pixels, resolution);
  const entries = array("refined_cells" in source ? source.refined_cells : []);
  if (entries.length > MAX_SPLITS) {
    throw invalid("分割記録が多すぎます");
  }
  let field = ResolutionField.fromRaster(image);
  const childGrid = { width: size * 2, height: size * 2 };
  const keys = new Set<string>();
  const splits = entries.map((entry) => {
    if (!isRecord(entry)) {
      throw invalid("分割記録はオブジェクトにしてください");
    }
    const x = uint(entry.x);
    const y = uint(entry.y);
    if (x >= size || y >= size || keys.has(`${x},${y}`)) {
      throw invalid("分割記録の座標が範囲外か重複しています");
    }
    keys.add(`${x},${y}`);
    const expanded = "expanded" in entry ? entry.expanded : true;
    if (typeof expanded !== "boolean") {
      throw invalid("expanded は真偽値にしてください");
    }
    if (expanded) {
      readShape([childGrid.width, childGrid.height]);
    }
    const children = readRaster(entry.children, { width: 2, height: 2 });
    try {
      for (let cy = 0; cy < 2; cy++) {
        for (let cx = 0; cx < 2; cx++) {
          field = field.paint(childGrid, x * 2 + cx, y * 2 + cy, children.sample(cx, cy), "discard") ?? field;
        }
      }
    } catch (error) {
      if (!(error instanceof DotEditorError)) throw error;
      throw invalid("旧形式の細部が保持細部の上限を超えます");
    }
    return { resolution, x, y, base: image.sample(x, y), expanded };
  });
  return new CanvasState(resolution, field, splits);
}
