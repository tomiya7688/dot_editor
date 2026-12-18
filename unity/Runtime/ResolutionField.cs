using System;
using System.Collections.Generic;
using System.Numerics;

namespace HyperDot
{
    // {
    //   責務: [Box: 単位正方形内の有理数の矩形（左・上・右・下）]
    // }
    public readonly struct Box : IEquatable<Box>
    {
        public readonly Frac X0, Y0, X1, Y1;
        public Box(Frac x0, Frac y0, Frac x1, Frac y1) { X0 = x0; Y0 = y0; X1 = x1; Y1 = y1; }
        public static readonly Box Full = new Box(Frac.Zero, Frac.Zero, Frac.One, Frac.One);

        // {
        //   責務: [Cell: 幅x高さの格子の(x,y)番目のセルの矩形を返す]
        // }
        public static Box Cell(int x, int y, int width, int height) =>
            new Box(new Frac(x, width), new Frac(y, height), new Frac(x + 1, width), new Frac(y + 1, height));

        // {
        //   責務: [Intersect: 2つの矩形の共通部分を返す]
        //   戻り値: [面積を持つ共通部分。無ければnull]
        // }
        public static Box? Intersect(Box a, Box b)
        {
            var l = Frac.Max(a.X0, b.X0); var t = Frac.Max(a.Y0, b.Y0);
            var r = Frac.Min(a.X1, b.X1); var bt = Frac.Min(a.Y1, b.Y1);
            return l < r && t < bt ? new Box(l, t, r, bt) : (Box?)null;
        }

        // {
        //   責務: [Outside: boxからcut（boxとの共通部分）を除いた、重ならない矩形の列を返す]
        // }
        public static List<Box> Outside(Box box, Box cut)
        {
            var c = new[]
            {
                new Box(box.X0, box.Y0, box.X1, cut.Y0),
                new Box(box.X0, cut.Y1, box.X1, box.Y1),
                new Box(box.X0, cut.Y0, cut.X0, cut.Y1),
                new Box(cut.X1, cut.Y0, box.X1, cut.Y1),
            };
            var r = new List<Box>();
            foreach (var b in c) if (b.X0 < b.X1 && b.Y0 < b.Y1) r.Add(b);
            return r;
        }

        public bool Equals(Box o) => X0 == o.X0 && Y0 == o.Y0 && X1 == o.X1 && Y1 == o.Y1;
        public override bool Equals(object obj) => obj is Box b && Equals(b);
        public override int GetHashCode() => X0.GetHashCode() ^ (Y0.GetHashCode() * 7) ^ (X1.GetHashCode() * 13) ^ (Y1.GetHashCode() * 17);
    }

    // {
    //   責務: [Tile: 保持細部の1パッチ。表示範囲clip・画像の元範囲extent・画素・色の加算オフセットを持つ]
    //   補足: [作成後は変更しない（不変扱い）]
    // }
    public sealed class Tile
    {
        public readonly Box Clip, Extent;
        public readonly int Width, Height;
        public readonly Rgba[] Pixels;
        public readonly int[] Offset;
        public Tile(Box clip, Box extent, int w, int h, Rgba[] pixels, int[] offset)
        {
            Clip = clip; Extent = extent; Width = w; Height = h; Pixels = pixels; Offset = offset;
        }
        public bool HasOffset => Offset[0] != 0 || Offset[1] != 0 || Offset[2] != 0 || Offset[3] != 0;
    }

    // {
    //   責務: [ResolutionField: 元画素の境界を保持しながら局所編集と任意解像度の描画を提供する（Python版resolution_fieldの移植）]
    //   フィールド: [Tiles: 単位矩形を分割するパッチ列]
    //   補足: [不変扱い。編集は新しいフィールドを返す]
    // }
    public sealed class ResolutionField
    {
        public const int MaxTiles = 4096;
        public const long MaxStoredPixels = 33177600;

        public readonly IReadOnlyList<Tile> Tiles;

        public ResolutionField()
        {
            Tiles = new[] { new Tile(Box.Full, Box.Full, 1, 1, new[] { Rgba.Transparent }, new int[4]) };
        }

        ResolutionField(IReadOnlyList<Tile> tiles) { Tiles = tiles; }

        // {
        //   責務: [FromImage: 行優先のRGBA画素列から全面1パッチのフィールドを作る]
        // }
        public static ResolutionField FromImage(Rgba[] pixels, int width, int height) =>
            new ResolutionField(new[] { new Tile(Box.Full, Box.Full, width, height, (Rgba[])pixels.Clone(), new int[4]) });

        // 不要になった元画素を切り落とす。画素の境界は動かさない。
        static Tile Crop(Tile t, Box clip, int[] offset)
        {
            var e = t.Extent;
            var dx = (e.X1 - e.X0) / t.Width;
            var dy = (e.Y1 - e.Y0) / t.Height;
            int x0 = (int)BigInteger.Max(0, ((clip.X0 - e.X0) / dx).Floor());
            int y0 = (int)BigInteger.Max(0, ((clip.Y0 - e.Y0) / dy).Floor());
            int x1 = (int)BigInteger.Min(t.Width, ((clip.X1 - e.X0) / dx).Ceil());
            int y1 = (int)BigInteger.Min(t.Height, ((clip.Y1 - e.Y0) / dy).Ceil());
            var ne = new Box(e.X0 + dx * x0, e.Y0 + dy * y0, e.X0 + dx * x1, e.Y0 + dy * y1);
            Rgba[] px = t.Pixels;
            int w = t.Width, h = t.Height;
            if (!(x0 == 0 && y0 == 0 && x1 == t.Width && y1 == t.Height))
            {
                w = x1 - x0; h = y1 - y0;
                px = new Rgba[w * h];
                for (int y = 0; y < h; y++)
                    Array.Copy(t.Pixels, (y + y0) * t.Width + x0, px, y * w, w);
            }
            return new Tile(clip, ne, w, h, px, offset ?? t.Offset);
        }

        static BigInteger Lcm(BigInteger a, BigInteger b) => a / BigInteger.GreatestCommonDivisor(a, b) * b;

        // パッチ数・保存画素数の上限を確認し、超えたら可能なら1枚の画像へまとめる。
        static ResolutionField Checked(List<Tile> tiles)
        {
            bool overTiles = tiles.Count > MaxTiles;
            long total = 0;
            foreach (var t in tiles) total += (long)t.Width * t.Height;
            var field = new ResolutionField(tiles);
            if (!overTiles && total <= MaxStoredPixels) return field;
            bool anyOffset = false;
            foreach (var t in tiles) if (t.HasOffset) anyOffset = true;
            if (!anyOffset)
            {
                BigInteger w = 1, h = 1;
                bool ok = true;
                foreach (var t in tiles)
                {
                    var dx = (t.Extent.X1 - t.Extent.X0) / t.Width;
                    var dy = (t.Extent.Y1 - t.Extent.Y0) / t.Height;
                    w = Lcm(Lcm(Lcm(Lcm(w, dx.D), t.Clip.X0.D), t.Clip.X1.D), t.Extent.X0.D);
                    h = Lcm(Lcm(Lcm(Lcm(h, dy.D), t.Clip.Y0.D), t.Clip.Y1.D), t.Extent.Y0.D);
                    if (w > Project.MaxDimension || h > Project.MaxDimension || w * h > Project.MaxPixels) { ok = false; break; }
                }
                if (ok && w * h <= MaxStoredPixels)
                    return FromImage(field.Render((int)w, (int)h), (int)w, (int)h);
            }
            throw new InvalidOperationException("retained field exceeds the patch/pixel budget; discard unused detail first");
        }

        // {
        //   責務: [Replace: boxの旧い支えを物理的に取り除き、1色の粗いパッチを置く]
        // }
        public ResolutionField Replace(Box box, Rgba color)
        {
            var tiles = new List<Tile>();
            foreach (var t in Tiles)
            {
                var overlap = Box.Intersect(t.Clip, box);
                if (overlap == null) tiles.Add(t);
                else foreach (var piece in Box.Outside(t.Clip, overlap.Value)) tiles.Add(Crop(t, piece, null));
            }
            tiles.Add(new Tile(box, box, 1, 1, new[] { color }, new int[4]));
            return Checked(tiles);
        }

        // {
        //   責務: [Shift: box内の色を元の細かい画素を保ったまま加算オフセットでずらす]
        // }
        public ResolutionField Shift(Box box, int[] delta)
        {
            if (delta[0] == 0 && delta[1] == 0 && delta[2] == 0 && delta[3] == 0) return this;
            var tiles = new List<Tile>();
            foreach (var t in Tiles)
            {
                var overlap = Box.Intersect(t.Clip, box);
                if (overlap == null) { tiles.Add(t); continue; }
                foreach (var piece in Box.Outside(t.Clip, overlap.Value)) tiles.Add(Crop(t, piece, null));
                var off = new int[4];
                for (int i = 0; i < 4; i++)
                {
                    off[i] = t.Offset[i] + delta[i];
                    if (Math.Abs(off[i]) > 1000000) throw new InvalidOperationException("retained color offset exceeds the safety limit");
                }
                tiles.Add(Crop(t, overlap.Value, off));
            }
            return Checked(tiles);
        }

        // {
        //   責務: [HasDetail: boxが保持細部（複数パッチまたは箱より細かい画素）を含むか]
        // }
        public bool HasDetail(Box box)
        {
            Tile first = null;
            foreach (var t in Tiles)
            {
                if (Box.Intersect(t.Clip, box) == null) continue;
                if (first != null) return true;
                first = t;
            }
            if (first == null) return false;
            return (first.Extent.X1 - first.Extent.X0) / first.Width < box.X1 - box.X0
                || (first.Extent.Y1 - first.Extent.Y0) / first.Height < box.Y1 - box.Y0;
        }

        // {
        //   責務: [SampleRaw: 点の色（オフセット込み・丸めなし）を4成分で返す]
        //   エラー: [InvalidOperationException（覆われていない座標）]
        // }
        public int[] SampleRaw(Frac x, Frac y)
        {
            foreach (var t in Tiles)
            {
                if (t.Clip.X0 <= x && x < t.Clip.X1 && t.Clip.Y0 <= y && y < t.Clip.Y1)
                {
                    int ix = (int)BigInteger.Min(t.Width - 1, ((x - t.Extent.X0) * t.Width / (t.Extent.X1 - t.Extent.X0)).Floor());
                    int iy = (int)BigInteger.Min(t.Height - 1, ((y - t.Extent.Y0) * t.Height / (t.Extent.Y1 - t.Extent.Y0)).Floor());
                    var c = t.Pixels[iy * t.Width + ix];
                    return new[] { c.R + t.Offset[0], c.G + t.Offset[1], c.B + t.Offset[2], c.A + t.Offset[3] };
                }
            }
            throw new InvalidOperationException("retained field has an uncovered coordinate");
        }

        static byte Clamp(int v) => (byte)Math.Max(0, Math.Min(255, v));

        // {
        //   責務: [Sample: 点の色を0..255に丸めて返す]
        // }
        public Rgba Sample(Frac x, Frac y)
        {
            var r = SampleRaw(x, y);
            return new Rgba(Clamp(r[0]), Clamp(r[1]), Clamp(r[2]), Clamp(r[3]));
        }

        // {
        //   責務: [Render: 幅x高さの各画素中心で標本化した行優先のRGBA画素列を返す。保存画素は変えない]
        // }
        public Rgba[] Render(int width, int height)
        {
            var output = new Rgba[width * height];
            var half = new Frac(1, 2);
            foreach (var t in Tiles)
            {
                int x0 = (int)BigInteger.Max(0, (t.Clip.X0 * width - half).Ceil());
                int y0 = (int)BigInteger.Max(0, (t.Clip.Y0 * height - half).Ceil());
                int x1 = (int)BigInteger.Min(width, (t.Clip.X1 * width - half).Ceil());
                int y1 = (int)BigInteger.Min(height, (t.Clip.Y1 * height - half).Ceil());
                if (x0 >= x1 || y0 >= y1) continue;
                var sx = new int[x1 - x0];
                var sy = new int[y1 - y0];
                var ew = t.Extent.X1 - t.Extent.X0;
                var eh = t.Extent.Y1 - t.Extent.Y0;
                for (int x = x0; x < x1; x++)
                    sx[x - x0] = (int)BigInteger.Min(t.Width - 1, ((new Frac(2 * x + 1, 2 * width) - t.Extent.X0) * t.Width / ew).Floor());
                for (int y = y0; y < y1; y++)
                    sy[y - y0] = (int)BigInteger.Min(t.Height - 1, ((new Frac(2 * y + 1, 2 * height) - t.Extent.Y0) * t.Height / eh).Floor());
                for (int y = y0; y < y1; y++)
                    for (int x = x0; x < x1; x++)
                    {
                        var c = t.Pixels[sy[y - y0] * t.Width + sx[x - x0]];
                        output[y * width + x] = t.HasOffset
                            ? new Rgba(Clamp(c.R + t.Offset[0]), Clamp(c.G + t.Offset[1]), Clamp(c.B + t.Offset[2]), Clamp(c.A + t.Offset[3]))
                            : c;
                    }
            }
            return output;
        }

        // {
        //   責務: [StoredPixels: 全パッチの保存画素数の合計を返す]
        // }
        public long StoredPixels()
        {
            long n = 0;
            foreach (var t in Tiles) n += (long)t.Width * t.Height;
            return n;
        }

        // {
        //   責務: [RetainedResolution: 保持している最も細かい解像度（横・縦）を返す]
        // }
        public (int, int) RetainedResolution()
        {
            BigInteger w = 0, h = 0;
            foreach (var t in Tiles)
            {
                w = BigInteger.Max(w, (new Frac(t.Width, 1) / (t.Extent.X1 - t.Extent.X0)).Ceil());
                h = BigInteger.Max(h, (new Frac(t.Height, 1) / (t.Extent.Y1 - t.Extent.Y0)).Ceil());
            }
            return ((int)BigInteger.Min(w, int.MaxValue), (int)BigInteger.Min(h, int.MaxValue));
        }

        static List<object> FracPair(Frac f) => new List<object> { (long)f.N, (long)f.D };
        static List<object> BoxSource(Box b) => new List<object> { FracPair(b.X0), FracPair(b.Y0), FracPair(b.X1), FracPair(b.Y1) };

        // {
        //   責務: [ToSource: 保存用のJSON互換リスト（パッチ配列）へ変換する]
        // }
        public List<object> ToSource()
        {
            var list = new List<object>();
            foreach (var t in Tiles)
            {
                var rows = new List<object>();
                for (int y = 0; y < t.Height; y++)
                {
                    var row = new List<object>();
                    for (int x = 0; x < t.Width; x++) row.Add(t.Pixels[y * t.Width + x].Encode());
                    rows.Add(row);
                }
                list.Add(new Dictionary<string, object>
                {
                    ["clip"] = BoxSource(t.Clip),
                    ["extent"] = BoxSource(t.Extent),
                    ["resolution"] = new List<object> { (long)t.Width, (long)t.Height },
                    ["pixels"] = rows,
                    ["offset"] = new List<object> { (long)t.Offset[0], (long)t.Offset[1], (long)t.Offset[2], (long)t.Offset[3] },
                });
            }
            return list;
        }

        // {
        //   責務: [DeclaredStoredPixels: パッチ配列が宣言する保存画素数を、画素を作らずに数える（上限の事前判定用）]
        // }
        public static long DeclaredStoredPixels(object entries)
        {
            var list = entries as List<object>;
            if (list == null) return 0;
            long total = 0;
            foreach (var e in list)
            {
                var d = e as Dictionary<string, object>;
                if (d == null || !d.TryGetValue("resolution", out var r)) continue;
                var s = r as List<object>;
                if (s != null && s.Count == 2 && s[0] is long a && s[1] is long b && a > 0 && b > 0) total += a * b;
            }
            return total;
        }

        static Box SourceBox(object values)
        {
            var l = values as List<object>;
            if (l == null || l.Count != 4) throw new FormatException("patch bounds must contain four rational coordinates");
            var f = new Frac[4];
            for (int i = 0; i < 4; i++)
            {
                var pair = l[i] as List<object>;
                if (pair == null || pair.Count != 2 || !(pair[0] is long n) || !(pair[1] is long d)
                    || !(0 <= n && n <= d && d <= 16777216) || d == 0)
                    throw new FormatException("invalid rational patch coordinate");
                f[i] = new Frac(n, d);
            }
            if (!(f[0] < f[2] && f[1] < f[3])) throw new FormatException("patch bounds must have positive area");
            return new Box(f[0], f[1], f[2], f[3]);
        }

        // {
        //   責務: [FromSource: 保存用のパッチ配列を検証してフィールドへ復元する]
        //   処理: [パッチ数・画素数・範囲・オフセットを確認し、パッチが重ならず単位正方形を過不足なく覆うことを確かめる]
        //   エラー: [FormatException（不正な形式）]
        // }
        public static ResolutionField FromSource(object entries)
        {
            var list = entries as List<object>;
            if (list == null || list.Count < 1 || list.Count > MaxTiles) throw new FormatException("invalid retained patch list");
            var tiles = new List<Tile>();
            long stored = 0;
            foreach (var eo in list)
            {
                var e = eo as Dictionary<string, object>;
                if (e == null) throw new FormatException("invalid retained patch");
                var clip = SourceBox(e.TryGetValue("clip", out var c) ? c : null);
                var extent = SourceBox(e.TryGetValue("extent", out var x) ? x : null);
                if (Box.Intersect(clip, extent) is Box inter ? !inter.Equals(clip) : true)
                    throw new FormatException("patch clip must be inside its source extent");
                var shape = e.TryGetValue("resolution", out var r) ? r as List<object> : null;
                if (shape == null || shape.Count != 2 || !(shape[0] is long w) || !(shape[1] is long h))
                    throw new FormatException("invalid patch resolution");
                if (w < 1 || h < 1 || w > Project.MaxDimension || h > Project.MaxDimension || w * h > Project.MaxPixels)
                    throw new FormatException("invalid patch resolution");
                stored += w * h;
                if (stored > MaxStoredPixels) throw new FormatException("retained field exceeds the stored-pixel budget");
                var off = e.TryGetValue("offset", out var o) ? o as List<object> : null;
                if (off == null || off.Count != 4) throw new FormatException("invalid retained color offset");
                var offset = new int[4];
                for (int i = 0; i < 4; i++)
                {
                    if (!(off[i] is long v) || Math.Abs(v) > 1000000) throw new FormatException("invalid retained color offset");
                    offset[i] = (int)v;
                }
                var rows = e.TryGetValue("pixels", out var p) ? p as List<object> : null;
                if (rows == null || rows.Count != h) throw new FormatException("pixel source dimensions do not match resolution");
                var px = new Rgba[w * h];
                for (int yy = 0; yy < h; yy++)
                {
                    var row = rows[yy] as List<object>;
                    if (row == null || row.Count != w) throw new FormatException("pixel source dimensions do not match resolution");
                    for (int xx = 0; xx < w; xx++) px[yy * w + xx] = Rgba.Decode(row[xx]);
                }
                tiles.Add(new Tile(clip, extent, (int)w, (int)h, px, offset));
            }
            CheckPartition(tiles);
            return new ResolutionField(tiles);
        }

        // 面積の合計が1で、どの2枚も重ならないことを確かめる（総当たり。上限は4096枚）。
        static void CheckPartition(List<Tile> tiles)
        {
            Frac area = Frac.Zero;
            foreach (var t in tiles) area = area + (t.Clip.X1 - t.Clip.X0) * (t.Clip.Y1 - t.Clip.Y0);
            if (area != Frac.One) throw new FormatException("retained patches must cover the canvas exactly");
            for (int i = 0; i < tiles.Count; i++)
                for (int j = i + 1; j < tiles.Count; j++)
                    if (Box.Intersect(tiles[i].Clip, tiles[j].Clip) != null)
                        throw new FormatException("retained patches must not overlap");
        }
    }
}
