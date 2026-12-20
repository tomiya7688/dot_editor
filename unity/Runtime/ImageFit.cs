using System;

namespace HyperDot
{
    // {
    //   責務: [ImageFit: 取り込んだ画像を作品の解像度へ合わせる。Python・Rust版（image_fit）と同じ規則]
    // }
    public static class ImageFit
    {
        public const string LayerName = "画像";

        // {
        //   責務: [Dimensions: 縦横比を保ち、拡大せずにキャンバスへ収める縮小後の大きさを求める]
        //   処理: [ratio = min(1, W/w, H/h) を倍精度で求め、各辺を偶数丸めして最小1にする]
        //   引数: [w/h: 画像の寸法, cw/ch: キャンバスの寸法]
        //   戻り値: [縮小後の幅と高さ]
        // }
        public static (int, int) Dimensions(int w, int h, int cw, int ch)
        {
            double ratio = Math.Min(1.0, Math.Min((double)cw / w, (double)ch / h));
            return (Side(w * ratio), Side(h * ratio));
        }

        static int Side(double v) => Math.Max(1, (int)Math.Round(v, MidpointRounding.ToEven));

        static int[] Sources(int sourceLen, int targetLen)
        {
            double scale = (double)sourceLen / targetLen;
            double position = scale * 0.5;
            var r = new int[targetLen];
            for (int i = 0; i < targetLen; i++)
            {
                r[i] = Math.Min((int)position, sourceLen - 1);
                position += scale;
            }
            return r;
        }

        // {
        //   責務: [Fit: 画像を最近傍で縮小し、透明なキャンバスの中央（切り捨て）へ置く]
        //   引数: [pixels: 行優先の画素列, w/h: 画像の寸法, cw/ch: キャンバスの寸法]
        //   戻り値: [キャンバスと同じ大きさの画素列]
        //   エラー: [ArgumentException（寸法・画素数が合わない）]
        // }
        public static Rgba[] Fit(Rgba[] pixels, int w, int h, int cw, int ch)
        {
            if (w < 1 || h < 1 || cw < 1 || ch < 1 || pixels == null || pixels.Length != (long)w * h)
                throw new ArgumentException("invalid image dimensions");
            var (tw, th) = Dimensions(w, h, cw, ch);
            var o = new Rgba[cw * ch];
            int left = (cw - tw) / 2, top = (ch - th) / 2;
            var cols = Sources(w, tw);
            var rows = Sources(h, th);
            for (int y = 0; y < th; y++)
                for (int x = 0; x < tw; x++)
                    o[(top + y) * cw + left + x] = pixels[rows[y] * w + cols[x]];
            return o;
        }

        // {
        //   責務: [UniqueName: 既存の名前と重ならない画像レイヤー名（画像・画像2・画像3…）を決める]
        // }
        public static string UniqueName(System.Collections.Generic.IReadOnlyList<string> existing)
        {
            string name = LayerName;
            var set = new System.Collections.Generic.HashSet<string>(existing);
            for (int n = 2; set.Contains(name); n++) name = LayerName + n;
            return name;
        }
    }
}
