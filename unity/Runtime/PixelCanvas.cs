using System;
using System.Collections.Generic;

namespace HyperDot
{
    // {
    //   責務: [DetailPolicy: 親画素を編集するとき、下にある保持細部を残すか捨てるか]
    // }
    public enum DetailPolicy { Preserve, Discard }

    // {
    //   責務: [SplitKey: 分割セルを(格子の幅, 格子の高さ, x, y)で識別する]
    // }
    public readonly struct SplitKey : IEquatable<SplitKey>, IComparable<SplitKey>
    {
        public readonly int W, H, X, Y;
        public SplitKey(int w, int h, int x, int y) { W = w; H = h; X = x; Y = y; }
        public bool Equals(SplitKey o) => W == o.W && H == o.H && X == o.X && Y == o.Y;
        public override bool Equals(object obj) => obj is SplitKey k && Equals(k);
        public override int GetHashCode() => (((W * 31 + H) * 31 + X) * 31) + Y;
        public int CompareTo(SplitKey o)
        {
            int c = W.CompareTo(o.W); if (c != 0) return c;
            c = H.CompareTo(o.H); if (c != 0) return c;
            c = X.CompareTo(o.X); return c != 0 ? c : Y.CompareTo(o.Y);
        }
        public Box Box => Box.Cell(X, Y, W, H);
    }

    // {
    //   責務: [SplitState: 分割セルが保持する親の色と、その格子で展開しているか]
    // }
    public readonly struct SplitState
    {
        public readonly Rgba Base;
        public readonly bool Expanded;
        public SplitState(Rgba b, bool e) { Base = b; Expanded = e; }
    }

    // {
    //   責務: [CanvasState: 取り消し用に保持する、1枚のキャンバスの編集可能な状態の写し]
    //   補足: [Fieldは不変扱いなので参照を共有し、Splitsだけ複製する]
    // }
    public sealed class CanvasState
    {
        public readonly ResolutionField Field;
        public readonly Dictionary<SplitKey, SplitState> Splits;
        public CanvasState(ResolutionField f, Dictionary<SplitKey, SplitState> s) { Field = f; Splits = s; }
    }

    // {
    //   責務: [PixelCanvas: 1枚のレイヤーの画素。保持細部のフィールドと分割セルを持ち、描画・分割・JSON v2の読書きを行う（Python版PixelCanvasの移植）]
    //   フィールド: [Width/Height: 論理解像度]
    // }
    public sealed class PixelCanvas
    {
        public const int MaxSplits = 4096;

        ResolutionField field = new ResolutionField();
        Dictionary<SplitKey, SplitState> splits = new Dictionary<SplitKey, SplitState>();
        Rgba[] viewCache;

        public int Width { get; private set; }
        public int Height { get; private set; }

        public PixelCanvas(int width, int height)
        {
            Width = width;
            Height = height;
        }

        public ResolutionField Field => field;

        // {
        //   責務: [Capture: 取り消し用に現在の状態を写す]
        // }
        public CanvasState Capture() => new CanvasState(field, new Dictionary<SplitKey, SplitState>(splits));

        // {
        //   責務: [Restore: 写した状態へ戻す]
        // }
        public void Restore(CanvasState s)
        {
            field = s.Field;
            splits = new Dictionary<SplitKey, SplitState>(s.Splits);
            viewCache = null;
        }

        void Commit(ResolutionField f, Dictionary<SplitKey, SplitState> s)
        {
            field = f;
            splits = s;
            viewCache = null;
        }

        public long StoredPixels() => field.StoredPixels();

        SplitKey Key(int x, int y) => new SplitKey(Width, Height, x, y);
        Box CellBox(int x, int y) => Box.Cell(x, y, Width, Height);

        Box ChildBox(int x, int y, int cx, int cy)
        {
            CheckChild(cx, cy);
            return Box.Cell(2 * x + cx, 2 * y + cy, 2 * Width, 2 * Height);
        }

        static void CheckChild(int cx, int cy)
        {
            if (cx < 0 || cx > 1) throw new ArgumentOutOfRangeException("cx", "child coordinate must be 0 or 1");
            if (cy < 0 || cy > 1) throw new ArgumentOutOfRangeException("cy", "child coordinate must be 0 or 1");
        }

        static (Frac, Frac) Center(Box b) => ((b.X0 + b.X1) / 2, (b.Y0 + b.Y1) / 2);

        bool InBounds(int x, int y) => x >= 0 && x < Width && y >= 0 && y < Height;

        static bool Contains(Box b, (Frac, Frac) c) => b.X0 <= c.Item1 && c.Item1 < b.X1 && b.Y0 <= c.Item2 && c.Item2 < b.Y1;

        // {
        //   責務: [ProjectionAt: 指定の解像度での表示用画素列を作る。その解像度と一致する分割セルは親の色で上書きする]
        //   引数: [w/h: 表示する解像度]
        //   戻り値: [行優先のRGBA画素列（新しい配列）]
        // }
        Rgba[] ProjectionAt(int w, int h)
        {
            var o = field.Render(w, h);
            foreach (var kv in splits)
                if (kv.Key.W == w && kv.Key.H == h) o[kv.Key.Y * w + kv.Key.X] = kv.Value.Base;
            return o;
        }

        // 現在の論理解像度での表示用画素列（分割セルの親の色を上書き）。
        Rgba[] Projection()
        {
            if (viewCache != null) return viewCache;
            viewCache = ProjectionAt(Width, Height);
            return viewCache;
        }

        // {
        //   責務: [Sample: 親画素の色を返す。分割セルは保持している親の色]
        //   エラー: [ArgumentOutOfRangeException（範囲外）]
        // }
        public Rgba Sample(int x, int y)
        {
            if (!InBounds(x, y)) throw new ArgumentOutOfRangeException(x < 0 || x >= Width ? "x" : "y");
            return Projection()[y * Width + x];
        }

        // {
        //   責務: [SampleChild: 分割セルの子画素(cx,cy)の色を返す]
        //   エラー: [ArgumentOutOfRangeException（範囲外・子座標が0/1以外）, InvalidOperationException（保持細部が無い）]
        // }
        public Rgba SampleChild(int x, int y, int cx, int cy)
        {
            if (!InBounds(x, y)) throw new ArgumentOutOfRangeException(x < 0 || x >= Width ? "x" : "y");
            var box = ChildBox(x, y, cx, cy);
            if (!HasDetailAt(x, y)) throw new InvalidOperationException("child sampling requires preserved child detail");
            var c = Center(box);
            return field.Sample(c.Item1, c.Item2);
        }

        public bool IsSplit(int x, int y) => splits.TryGetValue(Key(x, y), out var s) && s.Expanded;

        // {
        //   責務: [HasDetailAt: そのセルの下に保持細部（分割・細かい画素・親と違う色の分割）があるか]
        // }
        public bool HasDetailAt(int x, int y)
        {
            if (!InBounds(x, y)) return false;
            var box = CellBox(x, y);
            if (splits.ContainsKey(Key(x, y)) || field.HasDetail(box)) return true;
            foreach (var kv in splits)
            {
                var sb = kv.Key.Box;
                var overlap = Box.Intersect(sb, box);
                if (overlap == null) continue;
                if (overlap.Value.Equals(sb)) return true;
                var c = Center(sb);
                if (Contains(box, c) && kv.Value.Base != field.Sample(c.Item1, c.Item2)) return true;
            }
            return false;
        }

        public bool HasRefinements
        {
            get { foreach (var kv in splits) if (kv.Key.W == Width && kv.Key.H == Height && kv.Value.Expanded) return true; return false; }
        }

        // {
        //   責務: [Paint: 親画素1つの色を変える。保持細部は方針に従って残す・捨てる]
        //   戻り値: [状態が変わればtrue]
        // }
        public bool Paint(int x, int y, Rgba color, DetailPolicy policy = DetailPolicy.Preserve)
        {
            if (!InBounds(x, y)) return false;
            bool detail = HasDetailAt(x, y);
            if (Sample(x, y) == color && !(policy == DetailPolicy.Discard && detail)) return false;
            var r = Edited(field, new Dictionary<SplitKey, SplitState>(splits), x, y, color, null, policy);
            Commit(r.Item1, r.Item2);
            return true;
        }

        // {
        //   責務: [PaintChild: 分割セルの子画素1つの色を変える]
        //   エラー: [ArgumentOutOfRangeException（子座標）, InvalidOperationException（分割セルでない）]
        // }
        public bool PaintChild(int x, int y, int cx, int cy, Rgba color, DetailPolicy policy = DetailPolicy.Preserve)
        {
            CheckChild(cx, cy);
            if (!InBounds(x, y)) return false;
            if (!IsSplit(x, y)) throw new InvalidOperationException("child painting requires a split cell");
            var box = ChildBox(x, y, cx, cy);
            var c = Center(box);
            bool detail = field.HasDetail(box);
            if (field.Sample(c.Item1, c.Item2) == color && !(policy == DetailPolicy.Discard && detail)) return false;
            var r = Edited(field, new Dictionary<SplitKey, SplitState>(splits), x, y, color, (cx, cy), policy);
            Commit(r.Item1, r.Item2);
            return true;
        }

        (ResolutionField, Dictionary<SplitKey, SplitState>) Edited(ResolutionField f, Dictionary<SplitKey, SplitState> s,
            int x, int y, Rgba replacement, (int, int)? child, DetailPolicy policy)
        {
            var box = child == null ? CellBox(x, y) : ChildBox(x, y, child.Value.Item1, child.Value.Item2);
            var key = Key(x, y);
            if (child == null && s.TryGetValue(key, out var own) && policy == DetailPolicy.Preserve)
            {
                s[key] = new SplitState(replacement, own.Expanded);
                return (f, s);
            }
            if (policy == DetailPolicy.Preserve && f.HasDetail(box))
            {
                var bc = Center(box);
                var reference = f.SampleRaw(bc.Item1, bc.Item2);
                var delta = new[] { replacement.R - reference[0], replacement.G - reference[1], replacement.B - reference[2], replacement.A - reference[3] };
                f = f.Shift(box, delta);
                foreach (var kv in new List<KeyValuePair<SplitKey, SplitState>>(s))
                {
                    if (child != null && kv.Key.Equals(key)) continue;
                    if (!Contains(box, Center(kv.Key.Box))) continue;
                    var b = kv.Value.Base;
                    s[kv.Key] = new SplitState(new Rgba(Cl(b.R + delta[0]), Cl(b.G + delta[1]), Cl(b.B + delta[2]), Cl(b.A + delta[3])), kv.Value.Expanded);
                }
            }
            else
            {
                f = f.Replace(box, replacement);
                if (policy == DetailPolicy.Discard)
                {
                    foreach (var k in new List<SplitKey>(s.Keys))
                    {
                        if (child != null && k.Equals(key)) continue;
                        var sb = k.Box;
                        var overlap = Box.Intersect(sb, box);
                        if (overlap == null) continue;
                        if (overlap.Value.Equals(sb)) s.Remove(k);
                        else if (Contains(box, Center(sb))) s[k] = new SplitState(replacement, s[k].Expanded);
                    }
                }
            }
            return (f, s);
        }

        static byte Cl(int v) => (byte)Math.Max(0, Math.Min(255, v));

        // {
        //   責務: [SplitCell: セルを2x2の子画素へ分割する。親の色は保つ]
        //   戻り値: [新たに分割したらtrue]
        // }
        public bool SplitCell(int x, int y)
        {
            if (!InBounds(x, y) || IsSplit(x, y)) return false;
            CheckDoubled();
            var key = Key(x, y);
            if (!splits.ContainsKey(key) && splits.Count >= MaxSplits) throw new InvalidOperationException("too many retained split cells");
            var s = new Dictionary<SplitKey, SplitState>(splits);
            var b = s.TryGetValue(key, out var st) ? st.Base : Sample(x, y);
            s[key] = new SplitState(b, true);
            Commit(field, s);
            return true;
        }

        // {
        //   責務: [SplitRegion: 矩形内の未分割セルをまとめて分割する（1回の取り消しで戻せる）]
        //   戻り値: [新たに分割したセル数]
        //   エラー: [ArgumentException（矩形が不正・範囲外）]
        // }
        public int SplitRegion(int x, int y, int width, int height)
        {
            if (width <= 0 || height <= 0) throw new ArgumentException("split region dimensions must be positive");
            if (x < 0 || y < 0 || x + width > Width || y + height > Height) throw new ArgumentException("split region must fit entirely inside the canvas");
            CheckDoubled();
            Dictionary<SplitKey, SplitState> s = null;
            int changed = 0;
            for (int row = y; row < y + height; row++)
                for (int col = x; col < x + width; col++)
                {
                    if (IsSplit(col, row)) continue;
                    s = s ?? new Dictionary<SplitKey, SplitState>(splits);
                    var key = Key(col, row);
                    if (!s.ContainsKey(key) && s.Count >= MaxSplits) throw new InvalidOperationException("too many retained split cells");
                    var b = s.TryGetValue(key, out var st) ? st.Base : Sample(col, row);
                    s[key] = new SplitState(b, true);
                    changed++;
                }
            if (s == null) return 0;
            Commit(field, s);
            return changed;
        }

        void CheckDoubled()
        {
            if (2L * Width > Project.MaxDimension || 2L * Height > Project.MaxDimension || 4L * Width * Height > Project.MaxPixels)
                throw new ArgumentException("resolution dimensions exceed the limit when split");
        }

        // {
        //   責務: [CollapseCell: 分割を閉じる。discardDetailなら下の細部も捨てる]
        //   戻り値: [状態が変わればtrue]
        // }
        public bool CollapseCell(int x, int y, bool discardDetail)
        {
            if (!InBounds(x, y)) return false;
            if (discardDetail) return DiscardDetail(x, y, 1, 1) > 0;
            if (!IsSplit(x, y)) return false;
            var s = new Dictionary<SplitKey, SplitState>(splits);
            var key = Key(x, y);
            s[key] = new SplitState(s[key].Base, false);
            Commit(field, s);
            return true;
        }

        // {
        //   責務: [DiscardDetail: 矩形内の保持細部を、いまの見た目の色の粗い画素へ置き換えて捨てる]
        //   戻り値: [捨てたセル数]
        // }
        public int DiscardDetail(int x, int y, int width, int height)
        {
            if (width <= 0 || height <= 0) throw new ArgumentException("detail discard region must have positive width and height");
            if (!InBounds(x, y) || x + width > Width || y + height > Height) throw new ArgumentOutOfRangeException("x", "detail discard region must fit inside the canvas");
            var targets = new List<(int, int, Rgba)>();
            for (int py = y; py < y + height; py++)
                for (int px = x; px < x + width; px++)
                    if (HasDetailAt(px, py)) targets.Add((px, py, Sample(px, py)));
            if (targets.Count == 0) return 0;
            var f = field;
            var s = new Dictionary<SplitKey, SplitState>(splits);
            foreach (var t in targets)
            {
                var r = Edited(f, s, t.Item1, t.Item2, t.Item3, null, DetailPolicy.Discard);
                f = r.Item1; s = r.Item2;
            }
            Commit(f, s);
            return targets.Count;
        }

        // {
        //   責務: [Fill: 起点と同じ表示色の4近傍領域を指定色で塗る。細部の扱いは方針に従う（Rust版のfillと同じ規則）]
        //   処理: [
        //     1: 範囲外、または同色を保持方針で塗るだけなら何もしない
        //     2: 表示画素から4近傍の同色領域を求め、捨てる方針では細部のあるセルだけを対象にする
        //     3: 全面を単色にできるなら1枚の単色フィールドにし、それ以外は対象セルを1つずつ編集する
        //   ]
        //   引数: [x/y: 起点, color: 塗る色, policy: 細部を保持または捨てる方針]
        //   戻り値: [対象にしたセル数（変更がなければ0）]
        //   補足: [履歴は作品（Project）が1回分として記録する]
        // }
        public int Fill(int x, int y, Rgba color, DetailPolicy policy = DetailPolicy.Preserve)
        {
            if (!InBounds(x, y)) return 0;
            var original = Sample(x, y);
            if (original == color && policy == DetailPolicy.Preserve) return 0;
            var region = FloodRegion(Projection(), x, y);
            // 分割が1つでもあれば、全面単色化の前に細部ありとして扱う（Rust版と同じ）
            bool hasDetail = splits.Count > 0;
            var targets = new List<int>();
            foreach (int index in region)
            {
                bool detail = HasDetailAt(index % Width, index / Width);
                hasDetail |= detail;
                if (original != color || detail) targets.Add(index);
            }
            if (targets.Count == 0) return 0;
            if (targets.Count == Width * Height && (policy == DetailPolicy.Discard || !hasDetail))
            {
                Commit(ResolutionField.FromImage(new[] { color }, 1, 1), new Dictionary<SplitKey, SplitState>());
            }
            else
            {
                var f = field;
                var s = new Dictionary<SplitKey, SplitState>(splits);
                foreach (int index in targets)
                {
                    var r = Edited(f, s, index % Width, index / Width, color, null, policy);
                    f = r.Item1;
                    s = r.Item2;
                }
                Commit(f, s);
            }
            return targets.Count;
        }

        // {
        //   責務: [FloodRegion: 起点と同じ表示色の4近傍を、幅優先で列挙する]
        //   引数: [view: 行優先の表示画素列（読むだけで変えない）, x/y: 起点]
        //   戻り値: [領域の線形インデックス（y * Width + x）の列。起点を含む]
        // }
        List<int> FloodRegion(Rgba[] view, int x, int y)
        {
            var original = view[y * Width + x];
            var visited = new bool[Width * Height];
            var queue = new List<int>();
            int start = y * Width + x;
            visited[start] = true;
            queue.Add(start);
            void Visit(int n)
            {
                if (visited[n]) return;
                visited[n] = true;
                if (view[n] == original) queue.Add(n);
            }
            for (int cursor = 0; cursor < queue.Count; cursor++)
            {
                int index = queue[cursor];
                int px = index % Width, py = index / Width;
                if (px > 0) Visit(index - 1);
                if (px + 1 < Width) Visit(index + 1);
                if (py > 0) Visit(index - Width);
                if (py + 1 < Height) Visit(index + Width);
            }
            return queue;
        }

        // {
        //   責務: [PlanResize: 解像度を変えた後の状態を計算する。自分の状態は変えない（作品側が全層を揃えて置き換える）]
        //   処理: [
        //     1: 細部を保持するなら保持フィールドと分割をそのまま写す
        //     2: 細部を捨てるなら、新しい解像度の表示画素から保持フィールドを作り直し、分割を空にする
        //   ]
        //   引数: [w/h: 新しい論理解像度（上限内であること）, policy: 細部を保持または捨てる方針]
        //   戻り値: [変更後の状態]
        // }
        public CanvasState PlanResize(int w, int h, DetailPolicy policy)
        {
            if (policy == DetailPolicy.Preserve)
                return new CanvasState(field, new Dictionary<SplitKey, SplitState>(splits));
            return new CanvasState(ResolutionField.FromImage(ProjectionAt(w, h), w, h), new Dictionary<SplitKey, SplitState>());
        }

        // {
        //   責務: [Adopt: 論理解像度と状態を同時に置き換える。解像度変更の適用・取り消し・やり直しに使う]
        //   引数: [w/h: 置き換える論理解像度, s: 置き換える状態]
        // }
        public void Adopt(int w, int h, CanvasState s)
        {
            Width = w;
            Height = h;
            Restore(s);
        }

        // {
        //   責務: [NativeSize: 展開した分割セルがあれば縦横2倍、なければ論理解像度を返す]
        // }
        public (int, int) NativeSize() => HasRefinements ? (2 * Width, 2 * Height) : (Width, Height);

        // {
        //   責務: [RenderNative: 展開済みセルを2倍の細かさで描いた、行優先のRGBA画素列を返す]
        // }
        public Rgba[] RenderNative()
        {
            var view = Projection();
            if (!HasRefinements) return (Rgba[])view.Clone();
            int w = 2 * Width, h = 2 * Height;
            var o = new Rgba[w * h];
            for (int y = 0; y < h; y++)
                for (int x = 0; x < w; x++) o[y * w + x] = view[(y / 2) * Width + x / 2];
            foreach (var kv in splits)
            {
                if (kv.Key.W != Width || kv.Key.H != Height || !kv.Value.Expanded) continue;
                for (int cy = 0; cy < 2; cy++)
                    for (int cx = 0; cx < 2; cx++)
                        o[(2 * kv.Key.Y + cy) * w + 2 * kv.Key.X + cx] = SampleChild(kv.Key.X, kv.Key.Y, cx, cy);
            }
            return o;
        }

        // {
        //   責務: [RenderResolution: 指定解像度へ保持細部を直接投影した画素列を返す]
        // }
        public Rgba[] RenderResolution(int w, int h) => field.Render(w, h);

        List<object> RefinedCells()
        {
            var keys = new List<SplitKey>();
            foreach (var k in splits.Keys) if (k.W == Width && k.H == Height) keys.Add(k);
            keys.Sort((a, b) => a.X != b.X ? a.X.CompareTo(b.X) : a.Y.CompareTo(b.Y));
            var list = new List<object>();
            foreach (var k in keys)
            {
                var rows = new List<object>();
                for (int cy = 0; cy < 2; cy++)
                {
                    var row = new List<object>();
                    for (int cx = 0; cx < 2; cx++)
                    {
                        var c = Center(ChildBox(k.X, k.Y, cx, cy));
                        row.Add(field.Sample(c.Item1, c.Item2).Encode());
                    }
                    rows.Add(row);
                }
                list.Add(new Dictionary<string, object>
                {
                    ["x"] = (long)k.X, ["y"] = (long)k.Y, ["expanded"] = splits[k].Expanded, ["children"] = rows,
                });
            }
            return list;
        }

        static List<object> PixelRows(Rgba[] px, int w, int h)
        {
            var rows = new List<object>();
            for (int y = 0; y < h; y++)
            {
                var row = new List<object>();
                for (int x = 0; x < w; x++) row.Add(px[y * w + x].Encode());
                rows.Add(row);
            }
            return rows;
        }

        // {
        //   責務: [ToSource: version 2のJSON互換辞書へ変換する（pixels・retained_field・retained_splits・refined_cells）]
        // }
        public Dictionary<string, object> ToSource()
        {
            var keys = new List<SplitKey>(splits.Keys);
            keys.Sort();
            var sp = new List<object>();
            foreach (var k in keys)
                sp.Add(new Dictionary<string, object>
                {
                    ["resolution"] = new List<object> { (long)k.W, (long)k.H },
                    ["x"] = (long)k.X, ["y"] = (long)k.Y,
                    ["base"] = splits[k].Base.Encode(), ["expanded"] = splits[k].Expanded,
                });
            var d = new Dictionary<string, object>
            {
                ["version"] = 2L,
                ["canvas_size"] = (long)Width,
                ["resolution"] = new List<object> { (long)Width, (long)Height },
                ["pixels"] = PixelRows(Projection(), Width, Height),
                ["retained_field"] = field.ToSource(),
                ["retained_splits"] = sp,
            };
            var cells = RefinedCells();
            if (cells.Count > 0) d["refined_cells"] = cells;
            return d;
        }

        static long Int(object v, string what)
        {
            if (v is long l) return l;
            throw new FormatException(what + " must be an integer");
        }

        static Rgba[] DecodeRows(object pixels, int w, int h)
        {
            var rows = pixels as List<object>;
            if (rows == null || rows.Count != h) throw new FormatException("pixel source dimensions do not match resolution");
            var o = new Rgba[w * h];
            for (int y = 0; y < h; y++)
            {
                var row = rows[y] as List<object>;
                if (row == null || row.Count != w) throw new FormatException("pixel source dimensions do not match resolution");
                for (int x = 0; x < w; x++) o[y * w + x] = Rgba.Decode(row[x]);
            }
            return o;
        }

        static void CheckResolution(long w, long h)
        {
            if (w < 1 || h < 1 || w > Project.MaxDimension || h > Project.MaxDimension || w * h > Project.MaxPixels)
                throw new FormatException("resolution dimensions must be 1.." + Project.MaxDimension);
        }

        // {
        //   責務: [FromSource: version 1または2の層辞書から復元する]
        //   処理: [v1は正方形の表示画素と2x2の子画素（refined_cells）を移行する。v2は保持フィールド・分割を検証し、表示画素とrefined_cellsが保持状態と一致することを確かめる]
        //   エラー: [FormatException（不正な形式・不一致）]
        // }
        public static PixelCanvas FromSource(object source)
        {
            var d = source as Dictionary<string, object>;
            if (d == null) throw new FormatException("pixel project must be a JSON object");
            long version = d.TryGetValue("version", out var vv) ? Int(vv, "version") : 1;
            if (version != 1 && version != 2) throw new FormatException("unsupported pixel project version");
            if (version == 1) return FromV1(d);
            var shape = d.TryGetValue("resolution", out var ro) ? ro as List<object> : null;
            if (shape == null || shape.Count != 2) throw new FormatException("invalid project resolution");
            long w = Int(shape[0], "resolution"), h = Int(shape[1], "resolution");
            CheckResolution(w, h);
            var model = new PixelCanvas((int)w, (int)h);
            if (!d.TryGetValue("canvas_size", out var cs) || !(cs is long csl) || csl != w)
                throw new FormatException("canvas_size does not match resolution width");
            model.field = ResolutionField.FromSource(d.TryGetValue("retained_field", out var rf) ? rf : null);
            var list = d.TryGetValue("retained_splits", out var rs) ? rs as List<object> : null;
            if (list == null || list.Count > MaxSplits) throw new FormatException("invalid retained split list");
            foreach (var eo in list)
            {
                var e = eo as Dictionary<string, object>;
                if (e == null) throw new FormatException("invalid retained split");
                var dims = e.TryGetValue("resolution", out var dr) ? dr as List<object> : null;
                if (dims == null || dims.Count != 2) throw new FormatException("invalid split resolution");
                long sw = Int(dims[0], "resolution"), sh = Int(dims[1], "resolution");
                CheckResolution(sw, sh);
                if (!(e.TryGetValue("x", out var xo) && xo is long sx) || !(e.TryGetValue("y", out var yo) && yo is long sy)
                    || sx < 0 || sx >= sw || sy < 0 || sy >= sh)
                    throw new FormatException("invalid retained split coordinate");
                if (!(e.TryGetValue("expanded", out var eo2) && eo2 is bool expanded))
                    throw new FormatException("invalid retained split expansion state");
                if (expanded) CheckResolution(2 * sw, 2 * sh);
                var key = new SplitKey((int)sw, (int)sh, (int)sx, (int)sy);
                if (model.splits.ContainsKey(key)) throw new FormatException("duplicate retained split");
                model.splits[key] = new SplitState(Rgba.Decode(e.TryGetValue("base", out var bo) ? bo : null), expanded);
            }
            var preview = DecodeRows(d.TryGetValue("pixels", out var po) ? po : null, (int)w, (int)h);
            var actual = model.Projection();
            for (int i = 0; i < preview.Length; i++)
                if (preview[i] != actual[i]) throw new FormatException("project pixels disagree with retained field");
            var given = d.TryGetValue("refined_cells", out var rc) ? rc : new List<object>();
            if (MiniJson.Serialize(given) != MiniJson.Serialize(model.RefinedCells()))
                throw new FormatException("project refined_cells disagree with retained field");
            return model;
        }

        static PixelCanvas FromV1(Dictionary<string, object> d)
        {
            if (!(d.TryGetValue("canvas_size", out var so) && so is long size)) throw new FormatException("resolution must contain positive integers");
            CheckResolution(size, size);
            var model = new PixelCanvas((int)size, (int)size);
            var image = DecodeRows(d.TryGetValue("pixels", out var po) ? po : null, (int)size, (int)size);
            var f = ResolutionField.FromImage(image, (int)size, (int)size);
            var cells = d.TryGetValue("refined_cells", out var co) ? co : new List<object>();
            var cl = cells as List<object>;
            if (cl == null || cl.Count > MaxSplits) throw new FormatException("invalid refined_cells");
            foreach (var eo in cl)
            {
                var e = eo as Dictionary<string, object>;
                if (e == null) throw new FormatException("invalid refined cell");
                if (!(e.TryGetValue("x", out var xo) && xo is long x) || !(e.TryGetValue("y", out var yo) && yo is long y)
                    || !model.InBounds((int)x, (int)y) || model.splits.ContainsKey(model.Key((int)x, (int)y)))
                    throw new FormatException("invalid or duplicate refined cell coordinate");
                bool expanded = true;
                if (e.TryGetValue("expanded", out var xp))
                {
                    if (!(xp is bool b)) throw new FormatException("refined cell expanded must be a boolean");
                    expanded = b;
                }
                var children = DecodeRows(e.TryGetValue("children", out var ch) ? ch : null, 2, 2);
                if (expanded) CheckResolution(2 * size, 2 * size);
                model.splits[model.Key((int)x, (int)y)] = new SplitState(image[(int)y * (int)size + (int)x], expanded);
                for (int cy = 0; cy < 2; cy++)
                    for (int cx = 0; cx < 2; cx++)
                        f = f.Replace(model.ChildBox((int)x, (int)y, cx, cy), children[cy * 2 + cx]);
            }
            model.field = f;
            return model;
        }
    }
}
