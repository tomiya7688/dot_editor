/**
 * {
 *   "責務": "保持細部の境界に使う分数の座標を、丸めのない正確な整数計算（BigInt）で扱う",
 *   "処理": [
 *     "1: 分子と分母を最大公約数で約分して保持する",
 *     "2: 大小比較・床・天井・内分・密度を、Rust Core の rational_coordinate.rs と同じ式で計算する"
 *   ],
 *   "フィールド": {
 *     "n": "約分後の分子（BigInt）",
 *     "d": "約分後の分母（BigInt、1以上）"
 *   },
 *   "補足": "Rust の u64/u128 の計算と同じ結果になるよう、BigInt で桁あふれなく計算する"
 * }
 */
export class Rational {
  readonly n: bigint;
  readonly d: bigint;

  /**
   * {
   *   "責務": "約分済みの分数を作る（外部からは of を使う）",
   *   "処理": ["1: 分子と分母を格納する"],
   *   "引数": {
   *     "n": "分子",
   *     "d": "分母"
   *   },
   *   "戻り値": "Rational のインスタンス",
   *   "エラー": "なし"
   * }
   */
  private constructor(n: bigint, d: bigint) {
    this.n = n;
    this.d = d;
  }

  /**
   * {
   *   "責務": "分子と分母から、約分済みの分数を作る",
   *   "処理": [
   *     "1: 分母が1以上か確かめる",
   *     "2: 最大公約数で割って約分する"
   *   ],
   *   "引数": {
   *     "numerator": "分子",
   *     "denominator": "分母（1以上）"
   *   },
   *   "戻り値": "約分済みの Rational",
   *   "エラー": "分母が1未満なら RangeError"
   * }
   */
  static of(numerator: bigint | number, denominator: bigint | number): Rational {
    const n = BigInt(numerator);
    const d = BigInt(denominator);
    if (d < 1n) {
      throw new RangeError("分母は1以上にしてください");
    }
    const g = gcd(n, d);
    return new Rational(n / g, d / g);
  }

  /**
   * {
   *   "責務": "画素の中心の座標（位置 + 1/2）を、分数で表す",
   *   "処理": ["1: (2×位置+1) / (2×寸法) を約分して返す"],
   *   "引数": {
   *     "position": "画素の位置（0始まり）",
   *     "extent": "その方向の画素数"
   *   },
   *   "戻り値": "中心の座標",
   *   "エラー": "なし"
   * }
   */
  static center(position: number, extent: number): Rational {
    return Rational.of(2n * BigInt(position) + 1n, 2n * BigInt(extent));
  }

  /**
   * {
   *   "責務": "区間（start〜end）の中で、この座標が何画素目にあたるかを床で求める",
   *   "処理": ["1: 相対位置の分数を作り、整数除算で床を取る"],
   *   "引数": {
   *     "start": "区間の始点",
   *     "end": "区間の終点",
   *     "pixels": "区間に割り当てる画素数"
   *   },
   *   "戻り値": "0始まりの画素番号（床）",
   *   "エラー": "なし"
   * }
   */
  relFloor(start: Rational, end: Rational, pixels: number): number {
    const [num, den] = this.relRatio(start, end, pixels);
    return Number(num / den);
  }

  /**
   * {
   *   "責務": "区間（start〜end）の中で、この座標が何画素目にあたるかを天井で求める",
   *   "処理": ["1: 相対位置の分数を作り、切り上げの整数除算をする"],
   *   "引数": {
   *     "start": "区間の始点",
   *     "end": "区間の終点",
   *     "pixels": "区間に割り当てる画素数"
   *   },
   *   "戻り値": "画素の境界（天井）",
   *   "エラー": "なし"
   * }
   */
  relCeil(start: Rational, end: Rational, pixels: number): number {
    const [num, den] = this.relRatio(start, end, pixels);
    return Number((num + den - 1n) / den);
  }

  /**
   * {
   *   "責務": "区間内の相対位置を、分子と分母の組として求める（床・天井の共通部分）",
   *   "処理": [
   *     "1: 区間の長さ（span）と、始点からの距離を、分数の積で表す",
   *     "2: 分子と分母の組を返す"
   *   ],
   *   "引数": {
   *     "start": "区間の始点",
   *     "end": "区間の終点",
   *     "pixels": "画素数"
   *   },
   *   "戻り値": "[分子, 分母]",
   *   "エラー": "なし"
   * }
   */
  private relRatio(start: Rational, end: Rational, pixels: number): [bigint, bigint] {
    const span = end.n * start.d - start.n * end.d;
    const distance = this.n * start.d - start.n * this.d;
    return [distance * end.d * BigInt(pixels), this.d * span];
  }

  /**
   * {
   *   "責務": "区間（start〜end）の中の、画素の境界 position にあたる座標を求める",
   *   "処理": [
   *     "1: 区間の長さと、画素数・位置から分子と分母を作る",
   *     "2: 約分して返す"
   *   ],
   *   "引数": {
   *     "start": "区間の始点",
   *     "end": "区間の終点",
   *     "position": "画素の境界の番号（0〜pixels）",
   *     "pixels": "区間の画素数"
   *   },
   *   "戻り値": "内分した座標",
   *   "エラー": "なし"
   * }
   */
  static interpolate(start: Rational, end: Rational, position: number, pixels: number): Rational {
    const span = end.n * start.d - start.n * end.d;
    const p = BigInt(pixels);
    const numerator = start.n * end.d * p + span * BigInt(position);
    const denominator = start.d * end.d * p;
    return Rational.of(numerator, denominator);
  }

  /**
   * {
   *   "責務": "区間（start〜end）を pixels 個の画素で覆うときの、必要な解像度（密度）を求める",
   *   "処理": [
   *     "1: 区間の長さと画素数から、切り上げの除算をする",
   *     "2: 結果を u32 の上限で頭打ちにする"
   *   ],
   *   "引数": {
   *     "start": "区間の始点",
   *     "end": "区間の終点",
   *     "pixels": "元画像の画素数"
   *   },
   *   "戻り値": "密度（画素数、1以上になりうる）",
   *   "エラー": "なし"
   * }
   */
  static density(start: Rational, end: Rational, pixels: number): number {
    const span = end.n * start.d - start.n * end.d;
    const numerator = BigInt(pixels) * start.d * end.d;
    const q = (numerator + span - 1n) / span;
    const max = 4_294_967_295n;
    return Number(q > max ? max : q);
  }

  /**
   * {
   *   "責務": "2つの分数が等しいかを判定する（約分済みなので成分の比較で足りる）",
   *   "処理": ["1: 分子と分母がともに等しいかを比べる"],
   *   "引数": {
   *     "other": "比べる相手"
   *   },
   *   "戻り値": "等しければ true",
   *   "エラー": "なし"
   * }
   */
  equals(other: Rational): boolean {
    return this.n === other.n && this.d === other.d;
  }

  /**
   * {
   *   "責務": "2つの分数の大小を比べる",
   *   "処理": ["1: 交差の積で比べて、負・0・正を返す"],
   *   "引数": {
   *     "other": "比べる相手"
   *   },
   *   "戻り値": "this < other なら負、等しければ0、大きければ正",
   *   "エラー": "なし"
   * }
   */
  cmp(other: Rational): number {
    const left = this.n * other.d;
    const right = other.n * this.d;
    return left < right ? -1 : left > right ? 1 : 0;
  }

  /**
   * {
   *   "責務": "分数を、保存形式に書く [分子, 分母] の組にする",
   *   "処理": ["1: 分子と分母を Number にして返す"],
   *   "引数": {},
   *   "戻り値": "[分子, 分母]",
   *   "エラー": "なし"
   * }
   */
  toFraction(): [number, number] {
    return [Number(this.n), Number(this.d)];
  }
}

/**
 * {
 *   "責務": "非負の整数の最大公約数を求める（分数の約分に使う）",
 *   "処理": ["1: ユークリッドの互除法で求める（0 と d の組では d を返す）"],
 *   "引数": {
 *     "a": "整数",
 *     "b": "整数（正）"
 *   },
 *   "戻り値": "最大公約数（1以上）",
 *   "エラー": "なし"
 * }
 */
function gcd(a: bigint, b: bigint): bigint {
  let x = a < 0n ? -a : a;
  let y = b < 0n ? -b : b;
  while (y !== 0n) {
    [x, y] = [y, x % y];
  }
  return x === 0n ? 1n : x;
}
