using System;
using System.Numerics;

namespace HyperDot
{
    // {
    //   責務: [Frac: 分子・分母がBigIntegerの正確な有理数。保持細部の境界をずれなく扱う]
    //   フィールド: [N: 分子, D: 分母（既約・正。default値は0として扱う）]
    // }
    public readonly struct Frac : IComparable<Frac>, IEquatable<Frac>
    {
        public readonly BigInteger N;
        readonly BigInteger d;
        public BigInteger D => d.IsZero ? BigInteger.One : d;

        public static readonly Frac Zero = new Frac(0, 1);
        public static readonly Frac One = new Frac(1, 1);

        public Frac(BigInteger n, BigInteger den)
        {
            if (den.IsZero) throw new DivideByZeroException();
            if (den.Sign < 0) { n = -n; den = -den; }
            var g = BigInteger.GreatestCommonDivisor(n, den);
            if (g > BigInteger.One) { n /= g; den /= g; }
            N = n;
            d = den;
        }

        public static Frac operator +(Frac a, Frac b) => new Frac(a.N * b.D + b.N * a.D, a.D * b.D);
        public static Frac operator -(Frac a, Frac b) => new Frac(a.N * b.D - b.N * a.D, a.D * b.D);
        public static Frac operator *(Frac a, Frac b) => new Frac(a.N * b.N, a.D * b.D);
        public static Frac operator /(Frac a, Frac b) => new Frac(a.N * b.D, a.D * b.N);
        public static bool operator <(Frac a, Frac b) => a.CompareTo(b) < 0;
        public static bool operator >(Frac a, Frac b) => a.CompareTo(b) > 0;
        public static bool operator <=(Frac a, Frac b) => a.CompareTo(b) <= 0;
        public static bool operator >=(Frac a, Frac b) => a.CompareTo(b) >= 0;
        public static bool operator ==(Frac a, Frac b) => a.Equals(b);
        public static bool operator !=(Frac a, Frac b) => !a.Equals(b);
        public static implicit operator Frac(long v) => new Frac(v, 1);

        public int CompareTo(Frac o) => (N * o.D).CompareTo(o.N * D);
        public bool Equals(Frac o) => N == o.N && D == o.D;
        public override bool Equals(object obj) => obj is Frac f && Equals(f);
        public override int GetHashCode() => N.GetHashCode() ^ (D.GetHashCode() * 31);
        public override string ToString() => N + "/" + D;

        public static Frac Min(Frac a, Frac b) => a <= b ? a : b;
        public static Frac Max(Frac a, Frac b) => a >= b ? a : b;

        // {
        //   責務: [Floor: 床関数（負の値は小さい側へ丸める）]
        // }
        public BigInteger Floor()
        {
            var q = BigInteger.Divide(N, D);
            if (N.Sign < 0 && q * D != N) q -= 1;
            return q;
        }

        // {
        //   責務: [Ceil: 天井関数]
        // }
        public BigInteger Ceil()
        {
            var q = BigInteger.Divide(N, D);
            if (N.Sign > 0 && q * D != N) q += 1;
            return q;
        }
    }
}
