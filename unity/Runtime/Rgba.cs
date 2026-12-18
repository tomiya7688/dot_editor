using System;
using System.Globalization;

namespace HyperDot
{
    // {
    //   責務: [Rgba: 8ビット4チャンネルの色を表す値型。保存用の#RRGGBB(AA)表記との相互変換を持つ]
    //   フィールド: [R/G/B/A: 各0..255]
    // }
    public readonly struct Rgba : IEquatable<Rgba>
    {
        public static readonly Rgba Transparent = new Rgba(0, 0, 0, 0);

        public readonly byte R, G, B, A;

        public Rgba(byte r, byte g, byte b, byte a)
        {
            R = r; G = g; B = b; A = a;
        }

        // {
        //   責務: [Encode: 保存用の色表現へ変換する]
        //   処理: [完全透明(0,0,0,0)はnull、不透明は#RRGGBB、それ以外は#RRGGBBAA（Python版のencoded_colorと同じ）]
        //   戻り値: [色文字列またはnull]
        // }
        public string Encode()
        {
            if (R == 0 && G == 0 && B == 0 && A == 0) return null;
            string s = "#" + R.ToString("X2") + G.ToString("X2") + B.ToString("X2");
            return A == 255 ? s : s + A.ToString("X2");
        }

        // {
        //   責務: [Decode: 保存用の色表現を検証してRgbaへ戻す]
        //   引数: [value: nullまたは#RRGGBB／#RRGGBBAA]
        //   戻り値: [復元した色]
        //   エラー: [FormatException（書式不正）]
        // }
        public static Rgba Decode(object value)
        {
            if (value == null) return Transparent;
            string s = value as string;
            if (s == null || (s.Length != 7 && s.Length != 9) || s[0] != '#')
                throw new FormatException("pixel colors must use #RRGGBB or #RRGGBBAA");
            for (int i = 1; i < s.Length; i++)
            {
                char c = s[i];
                bool hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
                if (!hex) throw new FormatException("pixel colors must use #RRGGBB or #RRGGBBAA");
            }
            byte Part(int i) => byte.Parse(s.Substring(i, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            return new Rgba(Part(1), Part(3), Part(5), s.Length == 9 ? Part(7) : (byte)255);
        }

        public bool Equals(Rgba o) => R == o.R && G == o.G && B == o.B && A == o.A;
        public override bool Equals(object obj) => obj is Rgba o && Equals(o);
        public override int GetHashCode() => (R << 24) | (G << 16) | (B << 8) | A;
        public static bool operator ==(Rgba a, Rgba b) => a.Equals(b);
        public static bool operator !=(Rgba a, Rgba b) => !a.Equals(b);
        public override string ToString() => Encode() ?? "transparent";
    }
}
