import type { Color } from "./raster.js";

/** 合成の内部の精度（Rust の alpha_composite の PRECISION_BITS と同じ 7） */
const PRECISION_BITS = 7;

/**
 * {
 *   "責務": "255で割った値を、Rust の divide_by_255 と同じ整数の近似で求める",
 *   "処理": ["1: ((v >> 8) + v) >> 8 を計算する"],
 *   "引数": {
 *     "value": "非負の整数"
 *   },
 *   "戻り値": "近似した商",
 *   "エラー": "なし"
 * }
 */
function divideBy255(value: number): number {
  return ((value >>> 8) + value) >>> 8;
}

/**
 * {
 *   "責務": "1チャンネル分の重み付き和を、丸めて 0〜255 にする（Rust の blend_channel と同じ）",
 *   "処理": [
 *     "1: 上と下の重み付き和に丸め量を足す",
 *     "2: 255で割って精度ビットを戻す"
 *   ],
 *   "引数": {
 *     "source": "上の層の値", "destination": "下の層の値",
 *     "sourceWeight": "上の重み", "destinationWeight": "下の重み"
 *   },
 *   "戻り値": "0〜255 の整数",
 *   "エラー": "なし"
 * }
 */
function blendChannel(source: number, destination: number, sourceWeight: number, destinationWeight: number): number {
  const weighted = source * sourceWeight + destination * destinationWeight;
  const rounded = weighted + (0x80 << PRECISION_BITS);
  return divideBy255(rounded) >>> PRECISION_BITS;
}

/**
 * {
 *   "責務": "上の画素を下の画素の上に重ねた色を求める（Rust の alpha_composite::blend_over と同じ整数計算）",
 *   "処理": [
 *     "1: 上のアルファが0なら下の色をそのまま返す",
 *     "2: 出力のアルファ（255倍の値）と、色の重みを整数で求める",
 *     "3: 色の各チャンネルを重み付きで合成し、アルファを255で割って返す"
 *   ],
 *   "引数": {
 *     "source": "上の画素（RGBA、0〜255）", "destination": "下の画素（RGBA、0〜255）"
 *   },
 *   "戻り値": "合成後の RGBA（0〜255 の整数）",
 *   "エラー": "なし",
 *   "補足": "Rust と画素単位で一致させるため、浮動小数点を使わない"
 * }
 */
export function blendOver(source: Color, destination: Color): Color {
  const sourceAlpha = source[3];
  if (sourceAlpha === 0) {
    return destination;
  }
  const destinationAlpha = destination[3];
  const outputAlpha255 = sourceAlpha * 255 + destinationAlpha * (255 - sourceAlpha);
  const sourceWeight = Math.floor((sourceAlpha * 255 * 255 * (1 << PRECISION_BITS)) / outputAlpha255);
  const destinationWeight = 255 * (1 << PRECISION_BITS) - sourceWeight;
  return [
    blendChannel(source[0], destination[0], sourceWeight, destinationWeight),
    blendChannel(source[1], destination[1], sourceWeight, destinationWeight),
    blendChannel(source[2], destination[2], sourceWeight, destinationWeight),
    divideBy255(outputAlpha255 + 0x80) & 0xff,
  ];
}
