using System;
using System.IO;
using System.IO.Compression;

namespace HyperDot
{
    // {
    //   責務: [PngReader: 外部ライブラリなしで、PNG（全色型・全ビット深度・インターレース対応）の画素をRGBA 8ビットへ復号する]
    //   補足: [BMP/JPEG/GIF/WebPはここでは扱わない。Unityではエンジンの画像読込（ImageConversion.LoadImage）で復号した画素を ImageFit/Project.ImportImage へ渡す]
    // }
    public static class PngReader
    {
        static readonly byte[] Signature = { 137, 80, 78, 71, 13, 10, 26, 10 };

        // {
        //   責務: [Decode: PNGのバイト列を行優先のRGBA画素列へ復号する]
        //   処理: [
        //     1: 署名・チャンクのCRC・IHDRを検査し、辺と画素数の上限を復号前に確かめる
        //     2: IDATを連結してzlib展開し、行フィルタを戻す（Adam7も展開する）
        //     3: 色型・ビット深度ごとにRGBA8へ変換する（tRNSの透過色・パレットの透明度を含む）
        //   ]
        //   引数: [bytes: PNGのバイト列, width/height: 復号した寸法]
        //   戻り値: [行優先の画素列]
        //   エラー: [FormatException（壊れた入力）, ArgumentException（寸法が上限外）]
        // }
        public static Rgba[] Decode(byte[] bytes, out int width, out int height)
        {
            if (bytes == null || bytes.Length < 8) throw new FormatException("not a PNG");
            for (int i = 0; i < 8; i++) if (bytes[i] != Signature[i]) throw new FormatException("not a PNG");
            int pos = 8;
            int w = 0, h = 0, depth = 0, ctype = 0, interlace = 0;
            byte[] palette = null, trns = null;
            var idat = new MemoryStream();
            bool header = false, ended = false;
            while (pos + 12 <= bytes.Length && !ended)
            {
                long len = ((long)bytes[pos] << 24) | ((long)bytes[pos + 1] << 16) | ((long)bytes[pos + 2] << 8) | bytes[pos + 3];
                if (len > bytes.Length - pos - 12) throw new FormatException("truncated PNG chunk");
                string kind = System.Text.Encoding.ASCII.GetString(bytes, pos + 4, 4);
                int dpos = pos + 8, n = (int)len;
                uint stored = ((uint)bytes[dpos + n] << 24) | ((uint)bytes[dpos + n + 1] << 16) | ((uint)bytes[dpos + n + 2] << 8) | bytes[dpos + n + 3];
                if (stored != PngWriter.Crc32(bytes, pos + 4, 4 + n)) throw new FormatException("PNG chunk CRC mismatch");
                if (!header && kind != "IHDR") throw new FormatException("IHDR must come first");
                switch (kind)
                {
                    case "IHDR":
                        if (n != 13 || header) throw new FormatException("invalid IHDR");
                        long lw = ((long)bytes[dpos] << 24) | ((long)bytes[dpos + 1] << 16) | ((long)bytes[dpos + 2] << 8) | bytes[dpos + 3];
                        long lh = ((long)bytes[dpos + 4] << 24) | ((long)bytes[dpos + 5] << 16) | ((long)bytes[dpos + 6] << 8) | bytes[dpos + 7];
                        if (lw < 1 || lh < 1 || lw > Project.MaxDimension || lh > Project.MaxDimension || lw * lh > Project.MaxPixels)
                            throw new ArgumentException("image dimensions are outside the limit");
                        w = (int)lw; h = (int)lh;
                        depth = bytes[dpos + 8]; ctype = bytes[dpos + 9]; interlace = bytes[dpos + 12];
                        if (bytes[dpos + 10] != 0 || bytes[dpos + 11] != 0 || interlace > 1) throw new FormatException("unsupported PNG method");
                        if (!ValidFormat(ctype, depth)) throw new FormatException("invalid PNG color type or depth");
                        header = true;
                        break;
                    case "PLTE":
                        if (n % 3 != 0 || n == 0 || n > 768) throw new FormatException("invalid PLTE");
                        palette = new byte[n]; Array.Copy(bytes, dpos, palette, 0, n);
                        break;
                    case "tRNS":
                        trns = new byte[n]; Array.Copy(bytes, dpos, trns, 0, n);
                        break;
                    case "IDAT":
                        idat.Write(bytes, dpos, n);
                        break;
                    case "IEND":
                        ended = true;
                        break;
                }
                pos = dpos + n + 4;
            }
            if (!header || !ended || idat.Length == 0) throw new FormatException("incomplete PNG");
            if (ctype == 3 && palette == null) throw new FormatException("missing PLTE");

            int channels = ctype == 0 ? 1 : ctype == 2 ? 3 : ctype == 3 ? 1 : ctype == 4 ? 2 : 4;
            int bpp = Math.Max(1, channels * depth / 8);
            byte[] raw = Inflate(idat.ToArray());
            var outPx = new Rgba[w * h];
            int[] xs = { 0 }, ys = { 0 }, dx = { 1 }, dy = { 1 };
            if (interlace == 1)
            {
                xs = new[] { 0, 4, 0, 2, 0, 1, 0 }; ys = new[] { 0, 0, 4, 0, 2, 0, 1 };
                dx = new[] { 8, 8, 4, 4, 2, 2, 1 }; dy = new[] { 8, 8, 8, 4, 4, 2, 2 };
            }
            int offset = 0;
            for (int pass = 0; pass < xs.Length; pass++)
            {
                int pw = (w - xs[pass] + dx[pass] - 1) / dx[pass];
                int ph = (h - ys[pass] + dy[pass] - 1) / dy[pass];
                if (pw <= 0 || ph <= 0) continue;
                int stride = (pw * channels * depth + 7) / 8;
                if (offset + (long)ph * (stride + 1) > raw.Length) throw new FormatException("PNG data too short");
                var prev = new byte[stride];
                var cur = new byte[stride];
                for (int row = 0; row < ph; row++)
                {
                    int ft = raw[offset++];
                    Array.Copy(raw, offset, cur, 0, stride);
                    offset += stride;
                    Unfilter(ft, cur, prev, bpp);
                    for (int col = 0; col < pw; col++)
                        outPx[(ys[pass] + row * dy[pass]) * w + xs[pass] + col * dx[pass]] = Pixel(cur, col, ctype, depth, palette, trns);
                    var t = prev; prev = cur; cur = t;
                }
            }
            width = w; height = h;
            return outPx;
        }

        static bool ValidFormat(int ctype, int depth)
        {
            switch (ctype)
            {
                case 0: return depth == 1 || depth == 2 || depth == 4 || depth == 8 || depth == 16;
                case 3: return depth == 1 || depth == 2 || depth == 4 || depth == 8;
                case 2: case 4: case 6: return depth == 8 || depth == 16;
                default: return false;
            }
        }

        static byte[] Inflate(byte[] z)
        {
            if (z.Length < 6 || (z[0] & 0x0F) != 8 || ((z[0] << 8) | z[1]) % 31 != 0) throw new FormatException("invalid zlib stream");
            try
            {
                using (var src = new MemoryStream(z, 2, z.Length - 2))
                using (var ds = new DeflateStream(src, CompressionMode.Decompress))
                using (var dst = new MemoryStream())
                {
                    ds.CopyTo(dst);
                    return dst.ToArray();
                }
            }
            catch (InvalidDataException) { throw new FormatException("invalid deflate data"); }
        }

        static void Unfilter(int type, byte[] cur, byte[] prev, int bpp)
        {
            for (int i = 0; i < cur.Length; i++)
            {
                int a = i >= bpp ? cur[i - bpp] : 0, b = prev[i], c = i >= bpp ? prev[i - bpp] : 0, add;
                switch (type)
                {
                    case 0: add = 0; break;
                    case 1: add = a; break;
                    case 2: add = b; break;
                    case 3: add = (a + b) / 2; break;
                    case 4:
                        int p = a + b - c, pa = Math.Abs(p - a), pb = Math.Abs(p - b), pc = Math.Abs(p - c);
                        add = (pa <= pb && pa <= pc) ? a : (pb <= pc ? b : c);
                        break;
                    default: throw new FormatException("invalid PNG filter");
                }
                cur[i] = (byte)(cur[i] + add);
            }
        }

        static int Sample(byte[] row, int index, int depth)
        {
            if (depth == 8) return row[index];
            if (depth == 16) return (row[index * 2] << 8) | row[index * 2 + 1];
            int bit = index * depth;
            int shift = 8 - depth - (bit & 7);
            return (row[bit >> 3] >> shift) & ((1 << depth) - 1);
        }

        static byte Scale(int v, int depth) => depth == 16 ? (byte)(v >> 8) : depth == 8 ? (byte)v : (byte)(v * 255 / ((1 << depth) - 1));

        static Rgba Pixel(byte[] row, int col, int ctype, int depth, byte[] palette, byte[] trns)
        {
            switch (ctype)
            {
                case 0:
                {
                    int g = Sample(row, col, depth);
                    byte v = Scale(g, depth);
                    bool clear = trns != null && trns.Length >= 2 && g == ((trns[0] << 8) | trns[1]);
                    return new Rgba(v, v, v, clear ? (byte)0 : (byte)255);
                }
                case 2:
                {
                    int r = Sample(row, col * 3, depth), g = Sample(row, col * 3 + 1, depth), b = Sample(row, col * 3 + 2, depth);
                    bool clear = trns != null && trns.Length >= 6 && r == ((trns[0] << 8) | trns[1])
                        && g == ((trns[2] << 8) | trns[3]) && b == ((trns[4] << 8) | trns[5]);
                    return new Rgba(Scale(r, depth), Scale(g, depth), Scale(b, depth), clear ? (byte)0 : (byte)255);
                }
                case 3:
                {
                    int i = Sample(row, col, depth);
                    if (i * 3 + 2 >= palette.Length) throw new FormatException("palette index out of range");
                    byte a = trns != null && i < trns.Length ? trns[i] : (byte)255;
                    return new Rgba(palette[i * 3], palette[i * 3 + 1], palette[i * 3 + 2], a);
                }
                case 4:
                {
                    byte v = Scale(Sample(row, col * 2, depth), depth);
                    return new Rgba(v, v, v, Scale(Sample(row, col * 2 + 1, depth), depth));
                }
                default:
                    return new Rgba(Scale(Sample(row, col * 4, depth), depth), Scale(Sample(row, col * 4 + 1, depth), depth),
                        Scale(Sample(row, col * 4 + 2, depth), depth), Scale(Sample(row, col * 4 + 3, depth), depth));
            }
        }
    }
}
