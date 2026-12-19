/** 完成絵形式（dtEd チャンク）の形式の版（Rust の DOT_ART_FORMAT_VERSION と同じ 1） */
export const DOT_ART_FORMAT_VERSION = 1;

/** パレットの色数の上限（Rust の MAX_PALETTE_COLORS と同じ 65536） */
export const MAX_PALETTE_COLORS = 65_536;

/**
 * {
 *   "責務": "画素の使った色を、重複なし・昇順のパレットにする（Rust の palette_of と同じ並び）",
 *   "処理": [
 *     "1: 各画素の RGBA を1つの整数（R・G・B・A の順の8bit）にする",
 *     "2: 重複を除き、昇順に並べる",
 *     "3: 各色を [r,g,b,a] の配列にする"
 *   ],
 *   "引数": {
 *     "rgba": "幅×高さ×4 バイトの画素列"
 *   },
 *   "戻り値": "色の配列（昇順、重複なし）",
 *   "エラー": "なし"
 * }
 */
export function paletteOf(rgba: Uint8Array): number[][] {
  const keys = new Set<number>();
  for (let i = 0; i < rgba.length; i += 4) {
    keys.add(((rgba[i]! << 24) | (rgba[i + 1]! << 16) | (rgba[i + 2]! << 8) | rgba[i + 3]!) >>> 0);
  }
  return [...keys]
    .sort((a, b) => a - b)
    .map((key) => [(key >>> 24) & 0xff, (key >>> 16) & 0xff, (key >>> 8) & 0xff, key & 0xff]);
}

/**
 * {
 *   "責務": "完成絵形式（dtEd チャンク）のデータ（UTF-8 の JSON）を作る",
 *   "処理": [
 *     "1: 形式の版・幅・高さ・拡大率（1）・パレットを、キーの昇順の JSON にする（Rust の serde_json の並びと同じ）",
 *     "2: 色数が上限を超えるなら、チャンクを作らない（null）"
 *   ],
 *   "引数": {
 *     "width": "幅（画素）", "height": "高さ（画素）", "rgba": "幅×高さ×4 バイトの画素列"
 *   },
 *   "戻り値": "JSON の UTF-8 バイト列。色数が多すぎれば null",
 *   "エラー": "なし",
 *   "補足": "拡大率は1、作者表記は無し（CLI の既定と同じ）"
 * }
 */
export function dotArtData(width: number, height: number, rgba: Uint8Array): Uint8Array | null {
  const palette = paletteOf(rgba);
  if (palette.length > MAX_PALETTE_COLORS) {
    return null;
  }
  const json = JSON.stringify({
    format_version: DOT_ART_FORMAT_VERSION,
    height,
    palette,
    scale: 1,
    width,
  });
  return new TextEncoder().encode(json);
}
