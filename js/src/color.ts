import { DotEditorError } from "./errors.js";

/**
 * 画素の値。null は透明（RGBA 0,0,0,0）、文字列は大文字の #RRGGBB または #RRGGBBAA。
 */
export type Pixel = string | null;

/**
 * {
 *   "責務": "色の文字列を、作品JSONに書く正規の形（大文字の #RRGGBB / #RRGGBBAA）にする",
 *   "処理": [
 *     "1: 先頭が#で、長さが7か9で、残りが16進数字だけかを確認する",
 *     "2: 小文字を大文字にして返す"
 *   ],
 *   "引数": {
 *     "value": "色の文字列"
 *   },
 *   "戻り値": "正規化した色の文字列",
 *   "エラー": "形式が違う場合は invalid_color"
 * }
 */
export function normalizeColor(value: string): string {
  if (!/^#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$/.test(value)) {
    throw new DotEditorError("invalid_color", "色は #RRGGBB または #RRGGBBAA で指定してください");
  }
  return value.toUpperCase();
}

/**
 * {
 *   "責務": "画素の値を、RGBAの4つの数（0〜255）に変換する",
 *   "処理": [
 *     "1: nullなら透明黒（0,0,0,0）を返す",
 *     "2: #RRGGBB なら、アルファを255として各成分を読む",
 *     "3: #RRGGBBAA なら、末尾の2桁をアルファとして読む"
 *   ],
 *   "引数": {
 *     "pixel": "画素の値（null または正規化済みの色文字列）"
 *   },
 *   "戻り値": "[赤, 緑, 青, アルファ] の配列（各0〜255の整数）",
 *   "エラー": "なし（正規化済みの値を前提とする）"
 * }
 */
export function toRgba(pixel: Pixel): [number, number, number, number] {
  if (pixel === null) {
    return [0, 0, 0, 0];
  }
  const r = Number.parseInt(pixel.slice(1, 3), 16);
  const g = Number.parseInt(pixel.slice(3, 5), 16);
  const b = Number.parseInt(pixel.slice(5, 7), 16);
  const a = pixel.length === 9 ? Number.parseInt(pixel.slice(7, 9), 16) : 255;
  return [r, g, b, a];
}
