import { DotEditorError } from "./errors.js";
import { decodeColor } from "./color.js";
import { Raster, type Color, type Size } from "./raster.js";
import { MAX_DIMENSION, MAX_PIXELS } from "./limits.js";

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
export function invalid(reason: string): DotEditorError {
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
export function isRecord(value: unknown): value is Record<string, unknown> {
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
export function uint(value: unknown): number {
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
export function array(value: unknown): unknown[] {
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
export function readShape(value: unknown): Size {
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
export function readColor(value: unknown): Color {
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
export function readRaster(value: unknown, size: Size): Raster {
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
