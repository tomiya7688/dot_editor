import { Rational } from "./rational.js";
import type { Size } from "./raster.js";

/**
 * {
 *   "責務": "保持細部の矩形（分数の左上・右下）を表し、交差・包含・差分を求める",
 *   "処理": [
 *     "1: 4つの分数の境界（左・上・右・下）を保持する",
 *     "2: 交差・包含・残りの帯（outside）を Rust Core の field_bounds.rs と同じ規則で求める"
 *   ],
 *   "フィールド": {
 *     "left": "左端（含む）",
 *     "top": "上端（含む）",
 *     "right": "右端（含まない）",
 *     "bottom": "下端（含まない）"
 *   }
 * }
 */
export class FieldBounds {
  readonly left: Rational;
  readonly top: Rational;
  readonly right: Rational;
  readonly bottom: Rational;

  /**
   * {
   *   "責務": "4つの分数から矩形を作る",
   *   "処理": ["1: 境界を格納する"],
   *   "引数": {
   *     "left": "左端", "top": "上端", "right": "右端", "bottom": "下端"
   *   },
   *   "戻り値": "FieldBounds のインスタンス",
   *   "エラー": "なし"
   * }
   */
  constructor(left: Rational, top: Rational, right: Rational, bottom: Rational) {
    this.left = left;
    this.top = top;
    this.right = right;
    this.bottom = bottom;
  }

  /**
   * {
   *   "責務": "単位正方形（0〜1の全域）を表す矩形を作る",
   *   "処理": ["1: 左上 0/1、右下 1/1 の矩形を返す"],
   *   "引数": {},
   *   "戻り値": "全域の矩形",
   *   "エラー": "なし"
   * }
   */
  static full(): FieldBounds {
    return new FieldBounds(Rational.of(0, 1), Rational.of(0, 1), Rational.of(1, 1), Rational.of(1, 1));
  }

  /**
   * {
   *   "責務": "格子の1セルの範囲を、分数の矩形で表す",
   *   "処理": ["1: x/幅、(x+1)/幅、y/高さ、(y+1)/高さ の分数で矩形を作る"],
   *   "引数": {
   *     "grid": "格子の寸法",
   *     "x": "横の座標",
   *     "y": "縦の座標"
   *   },
   *   "戻り値": "セルの矩形",
   *   "エラー": "なし"
   * }
   */
  static cell(grid: Size, x: number, y: number): FieldBounds {
    return new FieldBounds(
      Rational.of(x, grid.width),
      Rational.of(y, grid.height),
      Rational.of(x + 1, grid.width),
      Rational.of(y + 1, grid.height),
    );
  }

  /**
   * {
   *   "責務": "2つの矩形が同じ範囲かを判定する",
   *   "処理": ["1: 4つの境界がすべて等しいかを比べる"],
   *   "引数": {
   *     "other": "比べる矩形"
   *   },
   *   "戻り値": "同じなら true",
   *   "エラー": "なし"
   * }
   */
  equals(other: FieldBounds): boolean {
    return (
      this.left.equals(other.left) &&
      this.top.equals(other.top) &&
      this.right.equals(other.right) &&
      this.bottom.equals(other.bottom)
    );
  }

  /**
   * {
   *   "責務": "点（分数の座標）が矩形の中（左上を含み、右下を含まない）にあるかを判定する",
   *   "処理": ["1: left<=x<right と top<=y<bottom を確かめる"],
   *   "引数": {
   *     "x": "横の座標（分数）",
   *     "y": "縦の座標（分数）"
   *   },
   *   "戻り値": "含まれれば true",
   *   "エラー": "なし"
   * }
   */
  contains(x: Rational, y: Rational): boolean {
    return this.left.cmp(x) <= 0 && x.cmp(this.right) < 0 && this.top.cmp(y) <= 0 && y.cmp(this.bottom) < 0;
  }

  /**
   * {
   *   "責務": "2つの矩形の重なりを求める",
   *   "処理": [
   *     "1: 左と上は大きい方、右と下は小さい方を取る",
   *     "2: 幅と高さが正なら重なりを返す"
   *   ],
   *   "引数": {
   *     "other": "相手の矩形"
   *   },
   *   "戻り値": "重なりの矩形、重ならなければ null",
   *   "エラー": "なし"
   * }
   */
  intersection(other: FieldBounds): FieldBounds | null {
    const left = maxOf(this.left, other.left);
    const top = maxOf(this.top, other.top);
    const right = minOf(this.right, other.right);
    const bottom = minOf(this.bottom, other.bottom);
    if (left.cmp(right) < 0 && top.cmp(bottom) < 0) {
      return new FieldBounds(left, top, right, bottom);
    }
    return null;
  }

  /**
   * {
   *   "責務": "この矩形から、重なり（cut）を除いた残りを、重ならない4つの帯で返す",
   *   "処理": [
   *     "1: 上の全幅の帯、下の全幅の帯、左の中央の帯、右の中央の帯の順に作る",
   *     "2: 空の帯を除く"
   *   ],
   *   "引数": {
   *     "cut": "取り除く矩形（この矩形に含まれること）"
   *   },
   *   "戻り値": "残りの矩形の配列（順序は Rust Core と同じ）",
   *   "エラー": "なし"
   * }
   */
  outside(cut: FieldBounds): FieldBounds[] {
    const pieces = [
      new FieldBounds(this.left, this.top, this.right, cut.top),
      new FieldBounds(this.left, cut.bottom, this.right, this.bottom),
      new FieldBounds(this.left, cut.top, cut.left, cut.bottom),
      new FieldBounds(cut.right, cut.top, this.right, cut.bottom),
    ];
    return pieces.filter((p) => p.left.cmp(p.right) < 0 && p.top.cmp(p.bottom) < 0);
  }
}

/**
 * {
 *   "責務": "2つの分数の大きい方を返す",
 *   "処理": ["1: 比較して大きい方を返す"],
 *   "引数": {
 *     "a": "分数", "b": "分数"
 *   },
 *   "戻り値": "大きい方",
 *   "エラー": "なし"
 * }
 */
function maxOf(a: Rational, b: Rational): Rational {
  return a.cmp(b) >= 0 ? a : b;
}

/**
 * {
 *   "責務": "2つの分数の小さい方を返す",
 *   "処理": ["1: 比較して小さい方を返す"],
 *   "引数": {
 *     "a": "分数", "b": "分数"
 *   },
 *   "戻り値": "小さい方",
 *   "エラー": "なし"
 * }
 */
function minOf(a: Rational, b: Rational): Rational {
  return a.cmp(b) <= 0 ? a : b;
}
