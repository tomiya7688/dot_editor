import { normalizeColor, type Pixel } from "./color.js";
import { DotEditorError } from "./errors.js";

/** 1辺の上限（CLI契約「資源上限」と同じ値） */
export const MAX_DIMENSION = 8192;
/** 1枚のキャンバスの総画素数の上限（CLI契約「資源上限」と同じ値） */
export const MAX_PIXELS = 33_177_600;
/** レイヤー数の上限（Rust Core と同じ値） */
export const MAX_LAYERS = 256;

/**
 * {
 *   "責務": "1枚のレイヤーの内容を保持する",
 *   "フィールド": {
 *     "name": "レイヤー名（空でなく、作品内で重複しない）",
 *     "visible": "表示するかどうか",
 *     "pixels": "画素の格子。pixels[y][x] の形（null は透明）",
 *     "retainedField": "保持細部（retained_field）。JSの中では解釈せず、そのまま書き戻す",
 *     "retainedSplits": "保持分割（retained_splits）。解釈せず、そのまま書き戻す",
 *     "extraSource": "source の中の未知のキー。損失を防ぐため、そのまま書き戻す",
 *     "extraLayer": "レイヤーの中の未知のキー。損失を防ぐため、そのまま書き戻す"
 *   },
 *   "補足": "retained が空でないレイヤーの画素編集は、JSでは行わない（Document 側で拒否する）"
 * }
 */
export interface LayerRecord {
  name: string;
  visible: boolean;
  pixels: Pixel[][];
  retainedField: unknown[];
  retainedSplits: unknown[];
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
const SOURCE_KEYS = new Set(["version", "canvas_size", "resolution", "pixels", "retained_field", "retained_splits"]);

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
 *   "責務": "JSONの値を、作品の不正を示す invalid_project の例外にする",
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
 *   "責務": "未知のキーだけを取り出して、書き戻し用に残す",
 *   "処理": ["1: 既知のキー集合に無いキーを、順序を保って集める"],
 *   "引数": {
 *     "record": "元のオブジェクト",
 *     "known": "既知のキーの集合"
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
 *   "責務": "解像度の欄 [幅, 高さ] を読み、正の整数の組にする",
 *   "処理": [
 *     "1: 配列で要素が2つかを確認する",
 *     "2: 各要素が整数であることを確認する",
 *     "3: 上限の検査をする"
 *   ],
 *   "引数": {
 *     "value": "resolution の値"
 *   },
 *   "戻り値": "[幅, 高さ]",
 *   "エラー": "形式が違う場合は invalid_project"
 * }
 */
function readResolution(value: unknown): [number, number] {
  if (!Array.isArray(value) || value.length !== 2 || !value.every((v) => Number.isInteger(v))) {
    throw invalid("resolution は [幅, 高さ] の整数2つにしてください");
  }
  const [width, height] = value as [number, number];
  try {
    checkResolution(width, height);
  } catch {
    throw invalid("resolution が範囲外です");
  }
  return [width, height];
}

/**
 * {
 *   "責務": "画素の格子を読み、形と色を検査する",
 *   "処理": [
 *     "1: 行数が高さと一致するかを確認する",
 *     "2: 各行が幅と同じ長さの配列かを確認する",
 *     "3: 各画素が null か色の文字列かを確認し、正規化する"
 *   ],
 *   "引数": {
 *     "value": "pixels の値",
 *     "width": "横幅",
 *     "height": "縦幅"
 *   },
 *   "戻り値": "正規化した画素の格子 pixels[y][x]",
 *   "エラー": "形や色が不正なら invalid_project"
 * }
 */
function readPixels(value: unknown, width: number, height: number): Pixel[][] {
  if (!Array.isArray(value) || value.length !== height) {
    throw invalid("pixels の行数が解像度と一致しません");
  }
  return value.map((row) => {
    if (!Array.isArray(row) || row.length !== width) {
      throw invalid("pixels の列数が解像度と一致しません");
    }
    return row.map((cell): Pixel => {
      if (cell === null) {
        return null;
      }
      if (typeof cell !== "string") {
        throw invalid("画素は null か色の文字列にしてください");
      }
      try {
        return normalizeColor(cell);
      } catch {
        throw invalid("画素の色の形式が不正です");
      }
    });
  });
}

/**
 * {
 *   "責務": "保持細部・保持分割の欄を読み、配列として扱う（中身は解釈しない）",
 *   "処理": [
 *     "1: 省略または null なら空配列にする",
 *     "2: 配列でなければ invalid_project にする"
 *   ],
 *   "引数": {
 *     "value": "retained_field または retained_splits の値",
 *     "name": "エラーに示す欄の名前"
 *   },
 *   "戻り値": "配列",
 *   "エラー": "配列でない場合は invalid_project"
 * }
 */
function readRetained(value: unknown, name: string): unknown[] {
  if (value === undefined || value === null) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw invalid(`${name} は配列にしてください`);
  }
  return value;
}

/**
 * {
 *   "責務": "1枚のレイヤーのJSONを検査して、レイヤーの記録にする",
 *   "処理": [
 *     "1: オブジェクトで、名前が空でなく、表示が真偽値（省略は真）かを確認する",
 *     "2: source の解像度と幅・高さの整合を確認する",
 *     "3: 画素と保持欄を読む"
 *   ],
 *   "引数": {
 *     "value": "レイヤーのJSON値",
 *     "width": "作品の横幅",
 *     "height": "作品の縦幅"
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
  const source = value.source;
  if (!isRecord(source)) {
    throw invalid("レイヤーの source はオブジェクトにしてください");
  }
  if (source.canvas_size !== undefined && source.canvas_size !== null && source.canvas_size !== width) {
    throw invalid("レイヤーの canvas_size が作品の幅と一致しません");
  }
  const [sw, sh] = readResolution(source.resolution);
  if (sw !== width || sh !== height) {
    throw invalid("レイヤーの resolution が作品の解像度と一致しません");
  }
  return {
    name,
    visible,
    pixels: readPixels(source.pixels, width, height),
    retainedField: readRetained(source.retained_field, "retained_field"),
    retainedSplits: readRetained(source.retained_splits, "retained_splits"),
    extraSource: unknownKeys(source, SOURCE_KEYS),
    extraLayer: unknownKeys(value, LAYER_KEYS),
  };
}

/**
 * {
 *   "責務": "JSON v2 の作品文字列を検査し、作品の記録にする",
 *   "処理": [
 *     "1: JSONとして解析し、ルートがオブジェクトで version が 2 かを確認する",
 *     "2: 解像度、canvas_size の整合を確認する",
 *     "3: レイヤー数（1〜256）、名前の重複、選択中の名前を確認する",
 *     "4: 各レイヤーを readLayer で検査する"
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
  const [width, height] = readResolution(root.resolution);
  if (root.canvas_size !== undefined && root.canvas_size !== null && root.canvas_size !== width) {
    throw invalid("canvas_size が解像度の幅と一致しません");
  }
  if (!Array.isArray(root.layers) || root.layers.length < 1 || root.layers.length > MAX_LAYERS) {
    throw invalid(`レイヤーは1〜${MAX_LAYERS}枚にしてください`);
  }
  const layers: LayerRecord[] = [];
  for (const entry of root.layers) {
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
  return {
    width,
    height,
    activeLayer,
    layers,
    extraRoot: unknownKeys(root, ROOT_KEYS),
  };
}

/**
 * {
 *   "責務": "作品の記録を、JSON v2 の文字列にする",
 *   "処理": [
 *     "1: ルートの既知の欄（version・canvas_size・resolution・active_layer・layers）を並べる",
 *     "2: 各レイヤーを name・visible・source の順にし、未知のキーを残す",
 *     "3: 保持欄が無ければ空配列として書く"
 *   ],
 *   "引数": {
 *     "data": "作品の記録"
 *   },
 *   "戻り値": "JSON v2 の文字列（履歴は含まない）",
 *   "エラー": "なし"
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
      pixels: layer.pixels,
      retained_field: layer.retainedField,
      retained_splits: layer.retainedSplits,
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
