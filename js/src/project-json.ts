import { CanvasState, type SplitCell } from "./canvas-state.js";
import { decodeColor, encodeColor } from "./color.js";
import { DotEditorError } from "./errors.js";
import { FieldBounds } from "./field-bounds.js";
import { Rational } from "./rational.js";
import { Raster, type Color, type RawColor, type Size } from "./raster.js";
import {
  FieldPatch,
  MAX_COORDINATE,
  MAX_PATCHES,
  MAX_STORED_PIXELS,
  MAX_OFFSET,
  ResolutionField,
} from "./resolution-field.js";

import { DEFAULT_MAX_PIXELS, MAX_DIMENSION, MAX_LAYERS, MAX_PIXELS, MAX_SPLIT_CELLS } from "./limits.js";
export { MAX_DIMENSION, MAX_LAYERS, MAX_PIXELS };
const MAX_SPLITS = MAX_SPLIT_CELLS;

/**
 * {
 *   "責務": "1枚のレイヤーの内容を保持する",
 *   "フィールド": {
 *     "name": "レイヤー名（空でなく、作品内で重複しない）",
 *     "visible": "表示するかどうか",
 *     "canvas": "格子・保持細部・分割記録の状態（画素はこの状態から求める）",
 *     "extraSource": "source の中の未知のキー。損失を防ぐため、そのまま書き戻す",
 *     "extraLayer": "レイヤーの中の未知のキー。損失を防ぐため、そのまま書き戻す"
 *   }
 * }
 */
export interface LayerRecord {
  name: string;
  visible: boolean;
  canvas: CanvasState;
  extraSource: Record<string, unknown>;
  extraLayer: Record<string, unknown>;
}

/**
 * {
 *   "責務": "JSON v2 の作品全体を、解析済みの形で保持する",
 *   "フィールド": {
 *     "width": "横幅（画素数）。canvas_size と resolution[0] に当たる",
 *     "height": "縦幅（画素数）。resolution[1] に当たる",
 *     "activeLayer": "選択中のレイヤー名",
 *     "layers": "下から上の順のレイヤー配列（先頭が一番下）",
 *     "extraRoot": "作品のルートの未知のキー。損失を防ぐため、そのまま書き戻す"
 *   }
 * }
 */
export interface ProjectData {
  width: number;
  height: number;
  activeLayer: string;
  layers: LayerRecord[];
  extraRoot: Record<string, unknown>;
}

const ROOT_KEYS = new Set(["version", "canvas_size", "resolution", "active_layer", "layers"]);
const LAYER_KEYS = new Set(["name", "visible", "source"]);
const SOURCE_KEYS = new Set([
  "version",
  "canvas_size",
  "resolution",
  "pixels",
  "retained_field",
  "retained_splits",
  "refined_cells",
]);

/**
 * {
 *   "責務": "キャンバスの解像度が、上限の内で正の整数か確かめる",
 *   "処理": [
 *     "1: 幅と高さが正の整数か確かめる",
 *     "2: 辺の上限と総画素数の上限を超えないか確かめる"
 *   ],
 *   "引数": {
 *     "width": "横幅",
 *     "height": "縦幅"
 *   },
 *   "戻り値": "なし（条件を満たさなければ例外）",
 *   "エラー": "範囲外や整数でない場合は usage"
 * }
 */
export function checkResolution(width: number, height: number): void {
  const ok = (v: number) => Number.isInteger(v) && v >= 1;
  if (!ok(width) || !ok(height)) {
    throw new DotEditorError("usage", "解像度は1以上の整数で指定してください");
  }
  if (width > MAX_DIMENSION || height > MAX_DIMENSION) {
    throw new DotEditorError("usage", `辺は${MAX_DIMENSION}以下にしてください`);
  }
  if (width * height > MAX_PIXELS) {
    throw new DotEditorError("usage", "総画素数が上限を超えています");
  }
}

/**
 * {
 *   "責務": "作品の不正を示す invalid_project の例外を作る",
 *   "処理": ["1: 理由を付けて DotEditorError を作る"],
 *   "引数": {
 *     "reason": "不正の理由（日本語）"
 *   },
 *   "戻り値": "DotEditorError のインスタンス",
 *   "エラー": "なし"
 * }
 */
function invalid(reason: string): DotEditorError {
  return new DotEditorError("invalid_project", `作品が不正です: ${reason}`);
}

/**
 * {
 *   "責務": "値がプレーンなオブジェクトか確かめ、型を絞り込む",
 *   "処理": ["1: null でない object で、配列でないかを確認する"],
 *   "引数": {
 *     "value": "検査する値"
 *   },
 *   "戻り値": "オブジェクトなら true",
 *   "エラー": "なし"
 * }
 */
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * {
 *   "責務": "非負の整数（JSON の uint）を読む",
 *   "処理": ["1: 安全な整数で0以上かを確かめる"],
 *   "引数": {
 *     "value": "検査する値"
 *   },
 *   "戻り値": "非負の整数",
 *   "エラー": "形式が違う場合は invalid_project"
 * }
 */
function uint(value: unknown): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw invalid("整数（0以上）にしてください");
  }
  return value;
}

/**
 * {
 *   "責務": "配列を読む（配列でなければ不正）",
 *   "処理": ["1: 配列か確かめて返す"],
 *   "引数": {
 *     "value": "検査する値"
 *   },
 *   "戻り値": "配列",
 *   "エラー": "配列でなければ invalid_project"
 * }
 */
function array(value: unknown): unknown[] {
  if (!Array.isArray(value)) {
    throw invalid("配列にしてください");
  }
  return value;
}

/**
 * {
 *   "責務": "寸法 [幅, 高さ] を読み、正の整数の組で上限の内かを確かめる",
 *   "処理": [
 *     "1: 要素が2つの非負整数かを確かめる",
 *     "2: 1以上、辺の上限、総画素数の上限を確かめる"
 *   ],
 *   "引数": {
 *     "value": "寸法の値"
 *   },
 *   "戻り値": "寸法",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readShape(value: unknown): Size {
  const values = array(value);
  if (values.length !== 2) {
    throw invalid("寸法は [幅, 高さ] の2つにしてください");
  }
  const width = uint(values[0]);
  const height = uint(values[1]);
  if (width < 1 || height < 1 || width > MAX_DIMENSION || height > MAX_DIMENSION || width * height > MAX_PIXELS) {
    throw invalid("寸法が範囲外です");
  }
  return { width, height };
}

/**
 * {
 *   "責務": "分数の座標 [[分子, 分母] × 4] の矩形を読む",
 *   "処理": [
 *     "1: 4組の分数を読み、分母は1以上・分子は分母以下・分母は上限以下か確かめる",
 *     "2: 左<右、上<下（面積が正）かを確かめる"
 *   ],
 *   "引数": {
 *     "value": "矩形の値（左・上・右・下の順）"
 *   },
 *   "戻り値": "矩形",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readBounds(value: unknown): FieldBounds {
  const values = array(value);
  if (values.length !== 4) {
    throw invalid("矩形は4つの分数にしてください");
  }
  const coords = values.map((pair) => {
    const p = array(pair);
    if (p.length !== 2) {
      throw invalid("分数は [分子, 分母] にしてください");
    }
    const n = uint(p[0]);
    const d = uint(p[1]);
    if (d === 0 || n > d || d > MAX_COORDINATE) {
      throw invalid("分数の座標が不正です");
    }
    return Rational.of(n, d);
  });
  const [left, top, right, bottom] = coords as [Rational, Rational, Rational, Rational];
  if (left.cmp(right) >= 0 || top.cmp(bottom) >= 0) {
    throw invalid("矩形の面積が正ではありません");
  }
  return new FieldBounds(left, top, right, bottom);
}

/**
 * {
 *   "責務": "色の値（null または #RRGGBB / #RRGGBBAA）を読む",
 *   "処理": [
 *     "1: null は透明黒にする",
 *     "2: 文字列なら形式を確かめて、RGBA にする"
 *   ],
 *   "引数": {
 *     "value": "色の値"
 *   },
 *   "戻り値": "RGBA の色",
 *   "エラー": "形式が違う場合は invalid_project"
 * }
 */
function readColor(value: unknown): Color {
  if (value === null || value === undefined) {
    return [0, 0, 0, 0];
  }
  if (typeof value !== "string" || !/^#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$/.test(value)) {
    throw invalid("画素は null か #RRGGBB / #RRGGBBAA にしてください");
  }
  return decodeColor(value.toUpperCase());
}

/**
 * {
 *   "責務": "画素の格子（行の配列）を読み、寸法と色を検査して画像にする",
 *   "処理": [
 *     "1: 行数と各行の長さが寸法と一致するかを確かめる",
 *     "2: 各色を読んで画像に書く"
 *   ],
 *   "引数": {
 *     "value": "pixels の値", "size": "期待する寸法"
 *   },
 *   "戻り値": "画像",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readRaster(value: unknown, size: Size): Raster {
  const rows = array(value);
  if (rows.length !== size.height) {
    throw invalid("pixels の行数が解像度と一致しません");
  }
  const raster = new Raster(size.width, size.height);
  rows.forEach((row, y) => {
    const cells = array(row);
    if (cells.length !== size.width) {
      throw invalid("pixels の列数が解像度と一致しません");
    }
    cells.forEach((cell, x) => raster.paint(x, y, readColor(cell)));
  });
  return raster;
}

/**
 * {
 *   "責務": "保持細部のパッチの並びを読み、検査して保持細部にする",
 *   "処理": [
 *     "1: 1〜4096件か確かめる",
 *     "2: 各パッチの範囲（clip ⊆ extent）、寸法、画素数の合計、差分の範囲を確かめる",
 *     "3: 全域を重なりなく覆うかを validatePartition で確かめる"
 *   ],
 *   "引数": {
 *     "value": "retained_field の値"
 *   },
 *   "戻り値": "保持細部",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readField(value: unknown): ResolutionField {
  const entries = array(value);
  if (entries.length === 0 || entries.length > MAX_PATCHES) {
    throw invalid("保持細部のパッチ数が不正です");
  }
  let pixelCount = 0;
  const patches: FieldPatch[] = [];
  for (const entry of entries) {
    if (!isRecord(entry)) {
      throw invalid("パッチはオブジェクトにしてください");
    }
    const clip = readBounds(entry.clip);
    const extent = readBounds(entry.extent);
    const inside = clip.intersection(extent);
    if (!inside || !inside.equals(clip)) {
      throw invalid("パッチの clip は extent の内側にしてください");
    }
    const size = readShape(entry.resolution);
    pixelCount += size.width * size.height;
    if (pixelCount > MAX_STORED_PIXELS) {
      throw invalid("保持細部の画素数が上限を超えています");
    }
    const offsets = array(entry.offset);
    if (offsets.length !== 4) {
      throw invalid("offset は4つの整数にしてください");
    }
    const offset = offsets.map((v) => {
      if (typeof v !== "number" || !Number.isSafeInteger(v) || Math.abs(v) > MAX_OFFSET) {
        throw invalid("offset の値が範囲外です");
      }
      return v;
    }) as RawColor;
    patches.push(FieldPatch.fromSource(clip, extent, readRaster(entry.pixels, size), offset));
  }
  validatePartition(patches);
  return new ResolutionField(patches);
}

/**
 * {
 *   "責務": "パッチの矩形が、全域を重なりなく覆うかを確かめる（掃引線で検査する）",
 *   "処理": [
 *     "1: 各矩形の左右の辺を事象にし、x・開始/終了・上・下の順に並べる",
 *     "2: x が変わるたびに、有効な縦の区間が0から1まで隙間・重なりなく続くかを確かめる",
 *     "3: 最後に右端まで到達し、有効な区間が残っていないことを確かめる"
 *   ],
 *   "引数": {
 *     "patches": "パッチの配列"
 *   },
 *   "戻り値": "なし（不正なら例外）",
 *   "エラー": "覆い方が不正なら invalid_project"
 * }
 */
function validatePartition(patches: readonly FieldPatch[]): void {
  type Event = { x: Rational; start: boolean; top: Rational; bottom: Rational };
  const events: Event[] = [];
  for (const patch of patches) {
    const b = patch.bounds;
    events.push({ x: b.left, start: true, top: b.top, bottom: b.bottom });
    events.push({ x: b.right, start: false, top: b.top, bottom: b.bottom });
  }
  events.sort((p, q) => {
    const byX = p.x.cmp(q.x);
    if (byX !== 0) return byX;
    if (p.start !== q.start) return p.start ? 1 : -1;
    const byTop = p.top.cmp(q.top);
    if (byTop !== 0) return byTop;
    return p.bottom.cmp(q.bottom);
  });
  let active: Array<{ top: Rational; bottom: Rational }> = [];
  let previous = Rational.of(0, 1);
  for (const ev of events) {
    if (!ev.x.equals(previous)) {
      active.sort((p, q) => p.top.cmp(q.top) || p.bottom.cmp(q.bottom));
      let covered = Rational.of(0, 1);
      for (const seg of active) {
        if (!seg.top.equals(covered)) {
          throw invalid("パッチが重なるか、隙間があります");
        }
        covered = seg.bottom;
      }
      if (!covered.equals(Rational.of(1, 1))) {
        throw invalid("保持細部が全域を覆っていません");
      }
      previous = ev.x;
    }
    const same = (s: { top: Rational; bottom: Rational }) => s.top.equals(ev.top) && s.bottom.equals(ev.bottom);
    if (ev.start) {
      if (active.some(same)) {
        throw invalid("保持細部のパッチが重なっています");
      }
      active.push({ top: ev.top, bottom: ev.bottom });
    } else {
      const index = active.findIndex(same);
      if (index < 0) {
        throw invalid("保持細部の覆い方が不正です");
      }
      active = active.filter((_, i) => i !== index);
    }
  }
  if (!previous.equals(Rational.of(1, 1)) || active.length > 0) {
    throw invalid("保持細部が全域を覆っていません");
  }
}

/**
 * {
 *   "責務": "分割記録の並びを読み、検査する",
 *   "処理": [
 *     "1: 4096件以下か、各記録の寸法・座標（格子の内）・expanded・base を確かめる",
 *     "2: 同じ（寸法・座標）の記録が無いかを確かめる"
 *   ],
 *   "引数": {
 *     "value": "retained_splits の値"
 *   },
 *   "戻り値": "分割記録の配列",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readSplits(value: unknown): SplitCell[] {
  const entries = array(value);
  if (entries.length > MAX_SPLITS) {
    throw invalid("分割記録が多すぎます");
  }
  const keys = new Set<string>();
  return entries.map((entry) => {
    if (!isRecord(entry)) {
      throw invalid("分割記録はオブジェクトにしてください");
    }
    const grid = readShape(entry.resolution);
    const x = uint(entry.x);
    const y = uint(entry.y);
    if (typeof entry.expanded !== "boolean") {
      throw invalid("expanded は真偽値にしてください");
    }
    if (x >= grid.width || y >= grid.height) {
      throw invalid("分割記録の座標が格子の外です");
    }
    if (entry.expanded) {
      readShape([2 * grid.width, 2 * grid.height]);
    }
    const key = `${grid.width}x${grid.height}@${x},${y}`;
    if (keys.has(key)) {
      throw invalid("分割記録が重複しています");
    }
    keys.add(key);
    return { resolution: grid, x, y, base: readColor(entry.base), expanded: entry.expanded };
  });
}

/**
 * {
 *   "責務": "1レイヤーの source を検査し、状態にする",
 *   "処理": [
 *     "1: canvas_size が幅と一致し、保持細部・分割記録を読む",
 *     "2: 状態の描画結果が pixels と一致するかを確かめる",
 *     "3: refined_cells が状態から求めた正規の値と一致するかを確かめる"
 *   ],
 *   "引数": {
 *     "source": "source のオブジェクト", "width": "作品の横幅", "height": "作品の縦幅"
 *   },
 *   "戻り値": "状態",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readCanvas(source: Record<string, unknown>, width: number, height: number): CanvasState {
  if (uint(source.canvas_size) !== width) {
    throw invalid("canvas_size が解像度と一致しません");
  }
  const field = readField(source.retained_field);
  const splits = readSplits(source.retained_splits);
  const canvas = new CanvasState({ width, height }, field, splits);
  const expected = readRaster(source.pixels, { width, height });
  const actual = canvas.render();
  if (!sameBytes(expected.data, actual.data)) {
    throw invalid("pixels が保持細部と一致しません");
  }
  const refined = source.refined_cells ?? [];
  if (!deepEqual(refined, refinedCells(canvas))) {
    throw invalid("refined_cells が保持細部と一致しません");
  }
  return canvas;
}

/**
 * {
 *   "責務": "version 欄を読み、対応する版番号（1 か 2）にする",
 *   "処理": ["1: 欄の省略は 1 とみなし、1 と 2 以外を拒否する"],
 *   "引数": {"record": "作品のルートか、レイヤーの source"},
 *   "戻り値": "版番号",
 *   "エラー": "対応外の版（null を含む）は invalid_project"
 * }
 */
function readVersion(record: Record<string, unknown>): 1 | 2 {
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
function readLegacyCanvas(source: Record<string, unknown>): CanvasState {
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

/**
 * {
 *   "責務": "バイト列が同じかを判定する",
 *   "処理": ["1: 長さと各バイトを比べる"],
 *   "引数": {
 *     "a": "バイト列", "b": "バイト列"
 *   },
 *   "戻り値": "同じなら true",
 *   "エラー": "なし"
 * }
 */
function sameBytes(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

/**
 * {
 *   "責務": "2つの JSON 値が、キーの順を問わず同じ内容かを判定する",
 *   "処理": [
 *     "1: 配列は要素ごとに、オブジェクトはキーの集合と値ごとに比べる",
 *     "2: それ以外は厳密に比べる"
 *   ],
 *   "引数": {
 *     "a": "値", "b": "値"
 *   },
 *   "戻り値": "同じなら true",
 *   "エラー": "なし"
 * }
 */
function deepEqual(a: unknown, b: unknown): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((v, i) => deepEqual(v, b[i]));
  }
  if (isRecord(a) && isRecord(b)) {
    const ka = Object.keys(a);
    const kb = Object.keys(b);
    return ka.length === kb.length && ka.every((k) => k in b && deepEqual(a[k], b[k]));
  }
  return a === b;
}

/**
 * {
 *   "責務": "1枚のレイヤーが宣言する保持画素数（保持細部のパッチの寸法の積の和）を、画像を作らずに数える",
 *   "処理": [
 *     "1: version 1 は canvas_size の2乗、version 2 は source.retained_field の各パッチの幅×高さの和にする",
 *     "2: 形が合わないもの（オブジェクトでない・寸法が整数でない等）は数えず、後段の readLayer の検査に任せる"
 *   ],
 *   "引数": {
 *     "entry": "レイヤーのJSON値"
 *   },
 *   "戻り値": "宣言された保持画素数（不正な形は0）",
 *   "エラー": "なし（不正は後段で invalid_project にする）"
 * }
 */
function declaredStoredPixels(entry: unknown): number {
  if (!isRecord(entry) || !isRecord(entry.source)) {
    return 0;
  }
  const { version = 1, canvas_size: size } = entry.source;
  if (version === 1) {
    return typeof size === "number" && Number.isSafeInteger(size) && size > 0 && size * size <= MAX_PIXELS ? size * size : 0;
  }
  if (!Array.isArray(entry.source.retained_field)) {
    return 0;
  }
  let pixels = 0;
  for (const patch of entry.source.retained_field) {
    if (!isRecord(patch) || !Array.isArray(patch.resolution) || patch.resolution.length !== 2) {
      continue;
    }
    const [width, height] = patch.resolution as unknown[];
    if (Number.isSafeInteger(width) && Number.isSafeInteger(height) && (width as number) > 0 && (height as number) > 0) {
      pixels += (width as number) * (height as number);
    }
  }
  return pixels;
}

/**
 * {
 *   "責務": "全レイヤーの宣言された保持画素数の合計が既定の上限を超えないかを、画像を作る前に確かめる",
 *   "処理": [
 *     "1: 各レイヤーの declaredStoredPixels を順に足す",
 *     "2: 合計が DEFAULT_MAX_PIXELS を超えた時点で resource_limit で拒否する（レイヤーの画像はまだ作らない）"
 *   ],
 *   "引数": {
 *     "rawLayers": "作品の layers のJSON値の配列"
 *   },
 *   "戻り値": "なし（超えれば例外）",
 *   "エラー": "合計が上限を超えれば resource_limit（CLI・Rust と同じ種別）"
 * }
 */
function checkDeclaredPixelBudget(rawLayers: unknown[]): void {
  let total = 0;
  for (const entry of rawLayers) {
    total += declaredStoredPixels(entry);
    if (total > DEFAULT_MAX_PIXELS) {
      throw new DotEditorError("resource_limit", "合計画素数が上限を超えます");
    }
  }
}

/**
 * {
 *   "責務": "作品文字列（JSON の version 1 か 2）を検査し、作品の記録にする",
 *   "処理": [
 *     "1: JSONとして解析し、ルートがオブジェクトで version が 1（省略を含む）か 2 かを確認する。layers の無い version 1 は背景1層にする",
 *     "2: 寸法（version 2 は resolution、version 1 は先頭レイヤー）と canvas_size の整合を確認する",
 *     "3: レイヤー数（1〜256）を確認し、全レイヤーの宣言された保持画素数の合計が既定の上限以内かを、画像を作る前に確かめる",
 *     "4: 名前の重複、選択中の名前を確認する",
 *     "5: 各レイヤーを検査して状態にし、寸法の一致と保持画素数の合計の上限を確認する"
 *   ],
 *   "引数": {
 *     "text": "作品JSONの文字列"
 *   },
 *   "戻り値": "検査済みの作品の記録",
 *   "エラー": "JSONでない・不正な作品は invalid_project、合計画素数の上限超えは resource_limit"
 * }
 */
export function parseProject(text: string): ProjectData {
  let root: unknown;
  try {
    root = JSON.parse(text);
  } catch {
    throw invalid("JSONとして読めません");
  }
  if (!isRecord(root)) {
    throw invalid("ルートはオブジェクトにしてください");
  }
  const version = readVersion(root);
  if (version === 1 && !("layers" in root)) {
    const canvas = readLegacyCanvas(root);
    const layer = { name: "背景", visible: true, canvas, extraSource: {}, extraLayer: {} };
    const extraRoot = unknownKeys(root, new Set([...ROOT_KEYS, ...SOURCE_KEYS]));
    return { width: canvas.width, height: canvas.height, activeLayer: layer.name, layers: [layer], extraRoot };
  }
  let shape = version === 2 ? readShape(root.resolution) : undefined;
  const rawLayers = root.layers;
  if (!Array.isArray(rawLayers) || rawLayers.length < 1 || rawLayers.length > MAX_LAYERS) {
    throw invalid(`レイヤーは1〜${MAX_LAYERS}枚にしてください`);
  }
  checkDeclaredPixelBudget(rawLayers);
  const layers: LayerRecord[] = [];
  let stored = 0;
  for (const entry of rawLayers) {
    const layer = readLayer(entry);
    shape ??= layer.canvas.resolution;
    if (layer.canvas.width !== shape.width || layer.canvas.height !== shape.height) {
      throw invalid("レイヤーの resolution が作品の解像度と一致しません");
    }
    if (layers.some((existing) => existing.name === layer.name)) {
      throw invalid("レイヤー名が重複しています");
    }
    stored += layer.canvas.field.storedPixels();
    if (stored > DEFAULT_MAX_PIXELS) {
      throw new DotEditorError("resource_limit", "合計画素数が上限を超えます");
    }
    layers.push(layer);
  }
  const { width, height } = shape!;
  if (root.canvas_size !== undefined && root.canvas_size !== null && root.canvas_size !== width) {
    throw invalid("canvas_size が解像度の幅と一致しません");
  }
  let activeLayer = layers[0]!.name;
  if (root.active_layer !== undefined && root.active_layer !== null) {
    if (typeof root.active_layer !== "string" || !layers.some((l) => l.name === root.active_layer)) {
      throw invalid("active_layer が、どのレイヤーとも一致しません");
    }
    activeLayer = root.active_layer;
  }
  return { width, height, activeLayer, layers, extraRoot: unknownKeys(root, ROOT_KEYS) };
}

/**
 * {
 *   "責務": "1枚のレイヤーのJSONを検査して、レイヤーの記録にする",
 *   "処理": [
 *     "1: オブジェクトで、名前が空でなく、表示が真偽値（省略は真）かを確認する",
 *     "2: source の version が 1 なら移行し、2 なら resolution を読んで readCanvas で状態にする"
 *   ],
 *   "引数": {
 *     "value": "レイヤーのJSON値"
 *   },
 *   "戻り値": "レイヤーの記録（名前の重複と寸法の一致は呼び出し側で確認する）",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readLayer(value: unknown): LayerRecord {
  if (!isRecord(value)) {
    throw invalid("レイヤーはオブジェクトにしてください");
  }
  const name = value.name;
  if (typeof name !== "string" || name.trim() === "") {
    throw invalid("レイヤー名は空でない文字列にしてください");
  }
  const visible = value.visible ?? true;
  if (typeof visible !== "boolean") {
    throw invalid("visible は真偽値にしてください");
  }
  if (!isRecord(value.source)) {
    throw invalid("レイヤーの source はオブジェクトにしてください");
  }
  const source = value.source;
  let canvas: CanvasState;
  if (readVersion(source) === 1) {
    canvas = readLegacyCanvas(source);
  } else {
    const { width, height } = readShape(source.resolution);
    canvas = readCanvas(source, width, height);
  }
  return {
    name,
    visible,
    canvas,
    extraSource: unknownKeys(source, SOURCE_KEYS),
    extraLayer: unknownKeys(value, LAYER_KEYS),
  };
}

/**
 * {
 *   "責務": "未知のキーだけを取り出して、書き戻し用に残す",
 *   "処理": ["1: 既知のキー集合に無いキーを、順序を保って集める"],
 *   "引数": {
 *     "record": "元のオブジェクト", "known": "既知のキーの集合"
 *   },
 *   "戻り値": "未知のキーと値のオブジェクト",
 *   "エラー": "なし"
 * }
 */
function unknownKeys(record: Record<string, unknown>, known: Set<string>): Record<string, unknown> {
  const extra: Record<string, unknown> = {};
  for (const key of Object.keys(record)) {
    if (!known.has(key)) {
      extra[key] = record[key];
    }
  }
  return extra;
}

import { refinedCells } from "./project-json-write.js";
export { serializeProject } from "./project-json-write.js";
