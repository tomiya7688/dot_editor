import { DotEditorError } from "./errors.js";
import type { Color } from "./raster.js";

/**
 * 画素の値（作品JSONに書く形）。null は透明（RGBA 0,0,0,0）、文字列は大文字の #RRGGBB または #RRGGBBAA。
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
 *   "責務": "作品JSONの画素の値を、RGBA の色に変換する",
 *   "処理": [
 *     "1: null なら透明黒（0,0,0,0）を返す",
 *     "2: #RRGGBB なら、アルファを255として各成分を読む",
 *     "3: #RRGGBBAA なら、末尾の2桁をアルファとして読む"
 *   ],
 *   "引数": {
 *     "pixel": "画素の値（null または色の文字列）"
 *   },
 *   "戻り値": "RGBA の色",
 *   "エラー": "なし（検査済みの値を前提とする）"
 * }
 */
export function decodeColor(pixel: Pixel): Color {
  if (pixel === null) {
    return [0, 0, 0, 0];
  }
  const r = Number.parseInt(pixel.slice(1, 3), 16);
  const g = Number.parseInt(pixel.slice(3, 5), 16);
  const b = Number.parseInt(pixel.slice(5, 7), 16);
  const a = pixel.length === 9 ? Number.parseInt(pixel.slice(7, 9), 16) : 255;
  return [r, g, b, a];
}

/**
 * {
 *   "責務": "RGBA の色を、作品JSONの画素の値（書き出しの形）にする",
 *   "処理": [
 *     "1: 全成分が0なら null（透明）にする",
 *     "2: アルファが255なら #RRGGBB、それ以外は #RRGGBBAA を大文字で作る"
 *   ],
 *   "引数": {
 *     "color": "RGBA の色"
 *   },
 *   "戻り値": "画素の値（null または大文字の色の文字列）",
 *   "エラー": "なし",
 *   "補足": "Rust Core の encoded_color と同じ規則"
 * }
 */
export function encodeColor(color: Color): Pixel {
  const [r, g, b, a] = color;
  if (r === 0 && g === 0 && b === 0 && a === 0) {
    return null;
  }
  const hex = (v: number) => v.toString(16).toUpperCase().padStart(2, "0");
  const base = `#${hex(r)}${hex(g)}${hex(b)}`;
  return a === 255 ? base : `${base}${hex(a)}`;
}

/**
 * {
 *   "責務": "画素の値を、RGBAの4つの数（0〜255）に変換する（decodeColor の別名）",
 *   "処理": ["1: decodeColor に委譲する"],
 *   "引数": {
 *     "pixel": "画素の値"
 *   },
 *   "戻り値": "[赤, 緑, 青, アルファ]",
 *   "エラー": "なし"
 * }
 */
export function toRgba(pixel: Pixel): Color {
  return decodeColor(pixel);
}
