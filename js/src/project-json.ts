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

/** 1辺の上限（CLI契約「資源上限」と同じ値） */
export const MAX_DIMENSION = 8192;
/** 1枚のキャンバスの総画素数の上限（CLI契約「資源上限」と同じ値） */
export const MAX_PIXELS = 33_177_600;
/** レイヤー数の上限（Rust Core と同じ値） */
export const MAX_LAYERS = 256;
/** 分割記録の数の上限（Rust Core の読込と同じ値） */
const MAX_SPLITS = 4096;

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
 *   "責務": "作品文字列を JSON v2 として検査し、作品の記録にする",
 *   "処理": [
 *     "1: JSONとして解析し、ルートがオブジェクトで version が 2 かを確認する",
 *     "2: 解像度、canvas_size の整合を確認する",
 *     "3: レイヤー数（1〜256）、名前の重複、選択中の名前を確認する",
 *     "4: 各レイヤーを検査して状態にする"
 *   ],
 *   "引数": {
 *     "text": "作品JSONの文字列"
 *   },
 *   "戻り値": "検査済みの作品の記録",
 *   "エラー": "JSONでない・不正な作品は invalid_project"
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
  if (root.version !== 2) {
    throw invalid("対応しているのは version 2 だけです");
  }
  const { width, height } = readShape(root.resolution);
  if (root.canvas_size !== undefined && root.canvas_size !== null && root.canvas_size !== width) {
    throw invalid("canvas_size が解像度の幅と一致しません");
  }
  const rawLayers = root.layers;
  if (!Array.isArray(rawLayers) || rawLayers.length < 1 || rawLayers.length > MAX_LAYERS) {
    throw invalid(`レイヤーは1〜${MAX_LAYERS}枚にしてください`);
  }
  const layers: LayerRecord[] = [];
  for (const entry of rawLayers) {
    const layer = readLayer(entry, width, height);
    if (layers.some((existing) => existing.name === layer.name)) {
      throw invalid("レイヤー名が重複しています");
    }
    layers.push(layer);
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
 *     "2: source の解像度が作品の解像度と一致するかを確認する",
 *     "3: source を readCanvas で状態にする"
 *   ],
 *   "引数": {
 *     "value": "レイヤーのJSON値", "width": "作品の横幅", "height": "作品の縦幅"
 *   },
 *   "戻り値": "レイヤーの記録（名前の重複は呼び出し側で確認する）",
 *   "エラー": "不正なら invalid_project"
 * }
 */
function readLayer(value: unknown, width: number, height: number): LayerRecord {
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
  const shape = readShape(source.resolution);
  if (shape.width !== width || shape.height !== height) {
    throw invalid("レイヤーの resolution が作品の解像度と一致しません");
  }
  return {
    name,
    visible,
    canvas: readCanvas(source, width, height),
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
function refinedCells(canvas: CanvasState): unknown[] {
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

