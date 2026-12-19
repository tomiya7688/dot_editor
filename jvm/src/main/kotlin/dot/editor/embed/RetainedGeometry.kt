package dot.editor.embed

import java.math.BigInteger

// {
//   責務: [RetainedBudgetExceededException: 保持細部の上限（パッチ数・保存画素数・分数の桁）を超えたことを表す。超えた編集は行われない]
// }
class RetainedBudgetExceededException(message: String) : RuntimeException(message)

// {
//   責務: [Frac: 単位区間の既約な有理数（分子・分母）を桁あふれなく扱う]
//   フィールド: [n: 分子（0以上）, d: 分母（1以上）]
//   補足: [保持細部の座標（保存形式の分数）と、切り抜きで生じる分数を同じ型で持つ。Rust版のRationalCoordinateに対応]
// }
internal class Frac private constructor(val n: BigInteger, val d: BigInteger) : Comparable<Frac> {
    // {
    //   責務: [compareTo: 大小を比べる（両辺に分母を掛けて整数で比べる）]
    //   引数: [other: 比べる相手]
    //   戻り値: [負・0・正]
    // }
    override fun compareTo(other: Frac): Int = (n * other.d).compareTo(other.n * d)

    // {
    //   責務: [equals: 既約な分子・分母が同じなら等しいとする]
    // }
    override fun equals(other: Any?): Boolean = other is Frac && n == other.n && d == other.d

    override fun hashCode(): Int = n.hashCode() * 31 + d.hashCode()

    // {
    //   責務: [relFloor: 区間内の相対位置を、画素数で割った床の整数にする（画素の境界に内向きに丸める）]
    //   引数: [start: 区間の始点, end: 区間の終点, pixels: 区間の画素数]
    //   戻り値: [床の値（0以上を想定）]
    // }
    fun relFloor(start: Frac, end: Frac, pixels: Long): Long {
        val (num, den) = relRatio(start, end, pixels)
        return floorDiv(num, den).longValueExact()
    }

    // {
    //   責務: [relCeil: 区間内の相対位置を、画素数で割った天井の整数にする（画素の境界に外向きに丸める）]
    //   引数: [start: 区間の始点, end: 区間の終点, pixels: 区間の画素数]
    //   戻り値: [天井の値（0以上を想定）]
    // }
    fun relCeil(start: Frac, end: Frac, pixels: Long): Long {
        val (num, den) = relRatio(start, end, pixels)
        return ceilDiv(num, den).longValueExact()
    }

    // {
    //   責務: [relRatio: 相対位置を分子・分母の組で求める]
    //   引数: [start: 区間の始点, end: 区間の終点, pixels: 区間の画素数]
    //   戻り値: [分子と分母（分母は正）]
    // }
    private fun relRatio(start: Frac, end: Frac, pixels: Long): Pair<BigInteger, BigInteger> {
        val span = end.n * start.d - start.n * end.d
        val distance = n * start.d - start.n * d
        return Pair(distance * end.d * BigInteger.valueOf(pixels), d * span)
    }

    // {
    //   責務: [toJson: 保存形式の [分子, 分母] にする]
    //   戻り値: [既約の分子と分母]
    //   エラー: [64bitを超える場合はRetainedBudgetExceededException]
    // }
    fun toJson(): List<Long> {
        try {
            return listOf(n.longValueExact(), d.longValueExact())
        } catch (e: ArithmeticException) {
            throw RetainedBudgetExceededException("保持細部の分数が保存できる範囲を超えます")
        }
    }

    companion object {
        // {
        //   責務: [of: 分子・分母から既約な分数を作る]
        //   引数: [n: 分子（0以上）, d: 分母（1以上）]
        //   戻り値: [既約な分数]
        //   エラー: [分母が1未満、または分子が負ならIllegalArgumentException]
        // }
        fun of(n: BigInteger, d: BigInteger): Frac {
            require(d.signum() > 0 && n.signum() >= 0) { "fraction must be non-negative with a positive denominator" }
            val g = n.gcd(d)
            return Frac(n.divide(g), d.divide(g))
        }

        // {
        //   責務: [of: 長整数の分子・分母から既約な分数を作る]
        //   引数: [n: 分子, d: 分母]
        //   戻り値: [既約な分数]
        // }
        fun of(n: Long, d: Long): Frac = of(BigInteger.valueOf(n), BigInteger.valueOf(d))

        // {
        //   責務: [interpolate: 区間内の位置（画素の境界の番号）の座標を求める]
        //   引数: [start: 区間の始点, end: 区間の終点, position: 画素の境界の番号, pixels: 区間の画素数]
        //   戻り値: [区間内の座標]
        // }
        fun interpolate(start: Frac, end: Frac, position: Long, pixels: Long): Frac {
            val span = end.n * start.d - start.n * end.d
            val p = BigInteger.valueOf(pixels)
            val num = start.n * end.d * p + span * BigInteger.valueOf(position)
            val den = start.d * end.d * p
            return of(num, den)
        }

        // {
        //   責務: [density: 区間を覆う格子の寸法（画素1つが1セルになる寸法）を求める]
        //   引数: [start: 区間の始点, end: 区間の終点, pixels: 区間の画素数]
        //   戻り値: [天井の寸法。u32の上限で打ち切る]
        // }
        fun density(start: Frac, end: Frac, pixels: Long): Long {
            val span = end.n * start.d - start.n * end.d
            val num = BigInteger.valueOf(pixels) * start.d * end.d
            val q = ceilDiv(num, span).min(BigInteger.valueOf(U32_MAX))
            return q.toLong()
        }

        private const val U32_MAX = 4_294_967_295L

        // {
        //   責務: [floorDiv: 床の除算（分母は正）]
        // }
        private fun floorDiv(a: BigInteger, b: BigInteger): BigInteger {
            val qr = a.divideAndRemainder(b)
            return if (qr[1].signum() < 0) qr[0] - BigInteger.ONE else qr[0]
        }

        // {
        //   責務: [ceilDiv: 天井の除算（分母は正）]
        // }
        private fun ceilDiv(a: BigInteger, b: BigInteger): BigInteger {
            val qr = a.divideAndRemainder(b)
            return if (qr[1].signum() > 0) qr[0] + BigInteger.ONE else qr[0]
        }
    }
}

// {
//   責務: [Box: 単位正方形内の矩形（左・上・右・下の分数）を持つ不変値]
//   補足: [範囲は半開区間。Rust版のFieldBoundsに対応し、切り抜きの残りの並び順も揃える]
// }
internal class Box(val l: Frac, val t: Frac, val r: Frac, val b: Frac) {
    // {
    //   責務: [isPositive: 面積が正かを判定する]
    //   戻り値: [左<右かつ上<下ならtrue]
    // }
    fun isPositive(): Boolean = l < r && t < b

    // {
    //   責務: [intersection: 2つの矩形の重なりを求める]
    //   引数: [o: 相手の矩形]
    //   戻り値: [面積が正の重なり。無ければnull]
    // }
    fun intersection(o: Box): Box? {
        val left = maxOf(l, o.l)
        val top = maxOf(t, o.t)
        val right = minOf(r, o.r)
        val bottom = minOf(b, o.b)
        return if (left < right && top < bottom) Box(left, top, right, bottom) else null
    }

    // {
    //   責務: [inside: この矩形が相手に含まれるかを判定する]
    //   引数: [o: 相手の矩形]
    //   戻り値: [含まれればtrue]
    // }
    fun inside(o: Box): Boolean = l >= o.l && t >= o.t && r <= o.r && b <= o.b

    // {
    //   責務: [containsPoint: 点（半開区間）が矩形に含まれるかを判定する]
    //   引数: [x: 横座標, y: 縦座標]
    //   戻り値: [含まれればtrue]
    // }
    fun containsPoint(x: Frac, y: Frac): Boolean = x >= l && x < r && y >= t && y < b

    // {
    //   責務: [outside: 切り抜く矩形を除いた残りを、Rust版と同じ順（上・下・左・右の帯）で返す]
    //   引数: [cut: 切り抜く矩形（この矩形に含まれる）]
    //   戻り値: [面積が正の残りの矩形の並び]
    // }
    fun outside(cut: Box): List<Box> = listOf(
        Box(l, t, r, cut.t),
        Box(l, cut.b, r, b),
        Box(l, cut.t, cut.l, cut.b),
        Box(cut.r, cut.t, r, cut.b),
    ).filter { it.isPositive() }

    // {
    //   責務: [toJson: 保存形式の [左, 上, 右, 下]（各 [分子, 分母]）にする]
    //   戻り値: [保存形式の4つの分数]
    // }
    fun toJson(): List<List<Long>> = listOf(l.toJson(), t.toJson(), r.toJson(), b.toJson())

    // {
    //   責務: [equals: 4つの分数が同じなら等しいとする]
    // }
    override fun equals(other: Any?): Boolean =
        other is Box && l == other.l && t == other.t && r == other.r && b == other.b

    override fun hashCode(): Int = ((l.hashCode() * 31 + t.hashCode()) * 31 + r.hashCode()) * 31 + b.hashCode()

    companion object {
        // {
        //   責務: [cell: 格子の1セルに対応する単位正方形内の矩形を作る]
        //   引数: [x: 横のセル座標, y: 縦のセル座標, width: 格子の幅, height: 格子の高さ]
        //   戻り値: [半開区間 [x/w, (x+1)/w) × [y/h, (y+1)/h) の矩形]
        // }
        fun cell(x: Int, y: Int, width: Int, height: Int): Box = Box(
            Frac.of(x.toLong(), width.toLong()), Frac.of(y.toLong(), height.toLong()),
            Frac.of(x + 1L, width.toLong()), Frac.of(y + 1L, height.toLong()),
        )

        // {
        //   責務: [full: 単位正方形全体を作る]
        //   戻り値: [[0,1]×[0,1] の矩形]
        // }
        fun full(): Box = Box(Frac.of(0, 1), Frac.of(0, 1), Frac.of(1, 1), Frac.of(1, 1))
    }
}
