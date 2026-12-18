/**
 * {
 *   "責務": "RGBA の色（各成分 0〜255）を表す",
 *   "補足": "Rust Core の Color（[u8; 4]）と同じ並び [赤, 緑, 青, アルファ]"
 * }
 */
export type Color = [number, number, number, number];

/**
 * {
 *   "責務": "途中計算で、範囲外の値（オフセットを足した後など）を含みうる色を表す",
 *   "補足": "表示の直前まで飽和させない（Rust の i64 の色と同じ扱い）"
 * }
 */
export type RawColor = [number, number, number, number];

/**
 * {
 *   "責務": "幅と高さ（画素数）の組を表す",
 *   "フィールド": {
 *     "width": "幅（画素数、1以上）",
 *     "height": "高さ（画素数、1以上）"
 *   }
 * }
 */
export interface Size {
  width: number;
  height: number;
}

/**
 * {
 *   "責務": "画素の格子（RGBA）を保持し、座標による読み書きをする",
 *   "処理": [
 *     "1: 幅×高さ×4 バイトの配列を、透明黒で確保する",
 *     "2: 座標から成分を読む・書く"
 *   ],
 *   "フィールド": {
 *     "width": "幅（画素数）",
 *     "height": "高さ（画素数）",
 *     "data": "行優先の RGBA バイト列"
 *   },
 *   "補足": "座標は呼び出し側が範囲内であることを確かめる"
 * }
 */
export class Raster {
  readonly width: number;
  readonly height: number;
  readonly data: Uint8Array;

  /**
   * {
   *   "責務": "指定の寸法の透明な格子を作る",
   *   "処理": ["1: 寸法を格納し、RGBA のバイト列を0で確保する"],
   *   "引数": {
   *     "width": "幅（画素数）",
   *     "height": "高さ（画素数）"
   *   },
   *   "戻り値": "Raster のインスタンス",
   *   "エラー": "なし（寸法の検査は呼び出し側）"
   * }
   */
  constructor(width: number, height: number) {
    this.width = width;
    this.height = height;
    this.data = new Uint8Array(width * height * 4);
  }

  /**
   * {
   *   "責務": "指定の画素の色を読む",
   *   "処理": ["1: 行優先の位置から4成分を取り出す"],
   *   "引数": {
   *     "x": "横の座標（範囲内）",
   *     "y": "縦の座標（範囲内）"
   *   },
   *   "戻り値": "RGBA の色",
   *   "エラー": "なし"
   * }
   */
  sample(x: number, y: number): Color {
    const i = (y * this.width + x) * 4;
    const d = this.data;
    return [d[i]!, d[i + 1]!, d[i + 2]!, d[i + 3]!];
  }

  /**
   * {
   *   "責務": "指定の画素に色を書く",
   *   "処理": ["1: 行優先の位置へ4成分を書き込む"],
   *   "引数": {
   *     "x": "横の座標（範囲内）",
   *     "y": "縦の座標（範囲内）",
   *     "color": "書く色"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  paint(x: number, y: number, color: Color): void {
    const i = (y * this.width + x) * 4;
    this.data[i] = color[0];
    this.data[i + 1] = color[1];
    this.data[i + 2] = color[2];
    this.data[i + 3] = color[3];
  }
}
