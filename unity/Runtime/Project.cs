using System;
using System.Collections.Generic;

namespace HyperDot
{
    // {
    //   責務: [Project: レイヤー付きの作品。作成・描画・取り消し/やり直し・JSON v2の読書きを、C#だけで受け持つ]
    //   フィールド: [Width/Height: 解像度, ActiveLayer: 描画先レイヤー名, LayerNames: 合成順（下から上）のレイヤー名]
    //   補足: [Python版（pixel_layers）のversion 2 JSONと互換。分割画素（retained_splits）の編集は未対応で、読み込み時は表示用のpixelsだけを使う]
    // }
    public sealed class Project
    {
        public const int MaxDimension = 8192;
        public const long MaxPixels = 33177600;
        public const int MaxLayers = 256;
        public const string DefaultLayerName = "背景";
        const int MaxHistory = 1000;

        sealed class Layer
        {
            public string Name;
            public bool Visible = true;
            public Rgba[] Pixels;
        }

        interface IEdit { void Undo(Project p); void Redo(Project p); }

        sealed class PaintEdit : IEdit
        {
            public Layer Target; public int Index; public Rgba Before, After;
            public void Undo(Project p) { Target.Pixels[Index] = Before; }
            public void Redo(Project p) { Target.Pixels[Index] = After; }
        }

        sealed class AddLayerEdit : IEdit
        {
            public Layer Added; public string PreviousActive;
            public void Undo(Project p) { p.layers.Remove(Added); p.ActiveLayer = PreviousActive; }
            public void Redo(Project p) { p.layers.Add(Added); p.ActiveLayer = Added.Name; }
        }

        sealed class VisibleEdit : IEdit
        {
            public Layer Target; public bool Before, After;
            public void Undo(Project p) { Target.Visible = Before; }
            public void Redo(Project p) { Target.Visible = After; }
        }

        readonly List<Layer> layers = new List<Layer>();
        readonly List<IEdit> undoStack = new List<IEdit>();
        readonly List<IEdit> redoStack = new List<IEdit>();

        public int Width { get; private set; }
        public int Height { get; private set; }
        public string ActiveLayer { get; private set; }

        // {
        //   責務: [Project: 背景レイヤー1枚の空の作品を作る]
        //   引数: [width/height: 1..8192、総画素数は33,177,600以下]
        //   エラー: [ArgumentException（寸法不正）]
        // }
        public Project(int width, int height)
        {
            CheckSize(width, height);
            Width = width;
            Height = height;
            layers.Add(NewLayer(DefaultLayerName));
            ActiveLayer = DefaultLayerName;
        }

        static void CheckSize(int w, int h)
        {
            if (w < 1 || w > MaxDimension || h < 1 || h > MaxDimension)
                throw new ArgumentException("resolution dimensions must be 1.." + MaxDimension);
            if ((long)w * h > MaxPixels)
                throw new ArgumentException("resolution must contain at most " + MaxPixels + " pixels");
        }

        Layer NewLayer(string name) => new Layer { Name = name, Pixels = new Rgba[Width * Height] };

        public IReadOnlyList<string> LayerNames
        {
            get
            {
                var l = new List<string>();
                foreach (var x in layers) l.Add(x.Name);
                return l;
            }
        }

        Layer Find(string name)
        {
            foreach (var l in layers) if (l.Name == name) return l;
            throw new ArgumentException("layer not found: " + name);
        }

        int IndexOf(int x, int y)
        {
            if (x < 0 || x >= Width || y < 0 || y >= Height)
                throw new ArgumentOutOfRangeException(x < 0 || x >= Width ? "x" : "y");
            return y * Width + x;
        }

        void Record(IEdit e)
        {
            undoStack.Add(e);
            if (undoStack.Count > MaxHistory) undoStack.RemoveAt(0);
            redoStack.Clear();
        }

        // {
        //   責務: [AddLayer: 最上層に空のレイヤーを足して選択する。取り消せる]
        //   エラー: [ArgumentException（空名・重複・256層超過）]
        // }
        public void AddLayer(string name)
        {
            if (name == null || name.Trim().Length == 0) throw new ArgumentException("layer name must not be empty");
            string clean = name.Trim();
            foreach (var l in layers) if (l.Name == clean) throw new ArgumentException("layer already exists: " + clean);
            if (layers.Count >= MaxLayers) throw new ArgumentException("too many layers");
            var layer = NewLayer(clean);
            var edit = new AddLayerEdit { Added = layer, PreviousActive = ActiveLayer };
            layers.Add(layer);
            ActiveLayer = clean;
            Record(edit);
        }

        // {
        //   責務: [SetLayerVisible: レイヤーの表示/非表示を切り替える。取り消せる]
        //   戻り値: [状態が変わればtrue]
        // }
        public bool SetLayerVisible(string name, bool visible)
        {
            var l = Find(name);
            if (l.Visible == visible) return false;
            Record(new VisibleEdit { Target = l, Before = l.Visible, After = visible });
            l.Visible = visible;
            return true;
        }

        public bool IsLayerVisible(string name) => Find(name).Visible;

        // {
        //   責務: [Paint: 選択中レイヤーの1画素を指定色にする]
        //   戻り値: [画素が変わればtrue（同じ色なら履歴も積まない）]
        //   エラー: [ArgumentOutOfRangeException（座標が範囲外）]
        // }
        public bool Paint(int x, int y, Rgba color)
        {
            var l = Find(ActiveLayer);
            int i = IndexOf(x, y);
            // 完全透明は表現を一つにそろえる（Python版と同じく透明は(0,0,0,0)）。
            if (color.A == 0) color = Rgba.Transparent;
            if (l.Pixels[i] == color) return false;
            Record(new PaintEdit { Target = l, Index = i, Before = l.Pixels[i], After = color });
            l.Pixels[i] = color;
            return true;
        }

        // {
        //   責務: [Erase: 選択中レイヤーの1画素を透明にする]
        //   戻り値: [画素が変わればtrue]
        // }
        public bool Erase(int x, int y) => Paint(x, y, Rgba.Transparent);

        public Rgba Sample(int x, int y) => Find(ActiveLayer).Pixels[IndexOf(x, y)];

        public Rgba SampleLayer(string name, int x, int y) => Find(name).Pixels[IndexOf(x, y)];

        // {
        //   責務: [Composite: 表示中のレイヤーを下から順にアルファ合成した1画素を返す]
        //   補足: [通常の「上に重ねる」合成（非乗算）。結果が透明なら(0,0,0,0)]
        // }
        public Rgba Composite(int x, int y)
        {
            int i = IndexOf(x, y);
            double r = 0, g = 0, b = 0, a = 0;
            foreach (var l in layers)
            {
                if (!l.Visible) continue;
                Rgba s = l.Pixels[i];
                double sa = s.A / 255.0;
                double oa = sa + a * (1 - sa);
                if (oa <= 0) continue;
                r = (s.R * sa + r * a * (1 - sa)) / oa;
                g = (s.G * sa + g * a * (1 - sa)) / oa;
                b = (s.B * sa + b * a * (1 - sa)) / oa;
                a = oa;
            }
            if (a <= 0) return Rgba.Transparent;
            return new Rgba((byte)Math.Round(r), (byte)Math.Round(g), (byte)Math.Round(b), (byte)Math.Round(a * 255));
        }

        // {
        //   責務: [Undo: 直前の編集を取り消す]
        //   戻り値: [取り消せればtrue]
        // }
        public bool Undo()
        {
            if (undoStack.Count == 0) return false;
            var e = undoStack[undoStack.Count - 1];
            undoStack.RemoveAt(undoStack.Count - 1);
            e.Undo(this);
            redoStack.Add(e);
            return true;
        }

        // {
        //   責務: [Redo: 取り消した編集をやり直す]
        //   戻り値: [やり直せればtrue]
        // }
        public bool Redo()
        {
            if (redoStack.Count == 0) return false;
            var e = redoStack[redoStack.Count - 1];
            redoStack.RemoveAt(redoStack.Count - 1);
            e.Redo(this);
            undoStack.Add(e);
            return true;
        }

        // {
        //   責務: [ToJson: 作品をPython版互換のJSON v2文字列にする]
        //   処理: [各層をpixels（行の配列）と、全面1枚のretained_field・空のretained_splitsで書き出す。編集履歴は含めない]
        //   戻り値: [JSON文字列]
        // }
        public string ToJson()
        {
            var layerList = new List<object>();
            foreach (var l in layers)
            {
                layerList.Add(new Dictionary<string, object>
                {
                    ["name"] = l.Name,
                    ["visible"] = l.Visible,
                    ["source"] = LayerSource(l),
                });
            }
            return MiniJson.Serialize(new Dictionary<string, object>
            {
                ["version"] = 2L,
                ["canvas_size"] = (long)Width,
                ["resolution"] = new List<object> { (long)Width, (long)Height },
                ["active_layer"] = ActiveLayer,
                ["layers"] = layerList,
            });
        }

        object LayerSource(Layer l)
        {
            var rows = new List<object>();
            for (int y = 0; y < Height; y++)
            {
                var row = new List<object>();
                for (int x = 0; x < Width; x++) row.Add(l.Pixels[y * Width + x].Encode());
                rows.Add(row);
            }
            object Frac(long n, long d) => new List<object> { n, d };
            var whole = new List<object> { Frac(0, 1), Frac(0, 1), Frac(1, 1), Frac(1, 1) };
            var tile = new Dictionary<string, object>
            {
                ["clip"] = whole,
                ["extent"] = whole,
                ["resolution"] = new List<object> { (long)Width, (long)Height },
                ["pixels"] = rows,
                ["offset"] = new List<object> { 0L, 0L, 0L, 0L },
            };
            return new Dictionary<string, object>
            {
                ["version"] = 2L,
                ["canvas_size"] = (long)Width,
                ["resolution"] = new List<object> { (long)Width, (long)Height },
                ["pixels"] = rows,
                ["retained_field"] = new List<object> { tile },
                ["retained_splits"] = new List<object>(),
            };
        }

        static long AsInt(object v, string what)
        {
            if (v is long l) return l;
            throw new FormatException(what + " must be an integer");
        }

        // {
        //   責務: [FromJson: version 1または2の作品JSONから作品を復元する]
        //   処理: [形式・層数(1..256)・名前の重複と空名・表示フラグ・全層の解像度一致・active_layerの実在・色の書式を検証する。履歴は空]
        //   引数: [json: 作品JSON]
        //   戻り値: [復元した作品]
        //   エラー: [FormatException（不正な形式）]
        // }
        public static Project FromJson(string json)
        {
            var root = MiniJson.Parse(json) as Dictionary<string, object>;
            if (root == null) throw new FormatException("layered project must be a JSON object");
            long version = root.TryGetValue("version", out var vv) ? AsInt(vv, "version") : 1;
            if (version != 1 && version != 2) throw new FormatException("unsupported layered project version");
            var entries = root.TryGetValue("layers", out var le) ? le as List<object> : null;
            if (entries == null || entries.Count < 1 || entries.Count > MaxLayers)
                throw new FormatException("layer source must contain 1..256 layers");

            Project project = null;
            var seen = new HashSet<string>();
            foreach (var entryObj in entries)
            {
                var entry = entryObj as Dictionary<string, object>;
                if (entry == null) throw new FormatException("invalid layer entry");
                string name = entry.TryGetValue("name", out var n) ? n as string : null;
                if (name == null || name.Trim().Length == 0) throw new FormatException("layer name must not be empty");
                if (!seen.Add(name)) throw new FormatException("duplicate layer name: " + name);
                bool visible = true;
                if (entry.TryGetValue("visible", out var vis))
                {
                    if (!(vis is bool vb)) throw new FormatException("layer visible must be a boolean");
                    visible = vb;
                }
                var src = entry.TryGetValue("source", out var so) ? so as Dictionary<string, object> : null;
                if (src == null) throw new FormatException("invalid layer source");
                var rowsObj = src.TryGetValue("pixels", out var po) ? po as List<object> : null;
                if (rowsObj == null || rowsObj.Count == 0) throw new FormatException("pixel source dimensions do not match resolution");
                int h = rowsObj.Count;
                var first = rowsObj[0] as List<object>;
                if (first == null || first.Count == 0) throw new FormatException("pixel source dimensions do not match resolution");
                int w = first.Count;
                try { CheckSize(w, h); }
                catch (ArgumentException e) { throw new FormatException(e.Message); }
                if (src.TryGetValue("resolution", out var ro))
                {
                    var rl = ro as List<object>;
                    if (rl == null || rl.Count != 2 || AsInt(rl[0], "resolution") != w || AsInt(rl[1], "resolution") != h)
                        throw new FormatException("layer resolution does not match pixels");
                }
                if (project == null) { project = new Project(w, h); project.layers.Clear(); }
                else if (project.Width != w || project.Height != h)
                    throw new FormatException("all layers must use the same canvas size and resolution");

                var layer = project.NewLayer(name);
                layer.Visible = visible;
                for (int y = 0; y < h; y++)
                {
                    var row = rowsObj[y] as List<object>;
                    if (row == null || row.Count != w) throw new FormatException("pixel source dimensions do not match resolution");
                    for (int x = 0; x < w; x++) layer.Pixels[y * w + x] = Rgba.Decode(row[x]);
                }
                project.layers.Add(layer);
            }

            if (root.TryGetValue("canvas_size", out var cs) && cs != null && AsInt(cs, "canvas_size") != project.Width)
                throw new FormatException("layered canvas_size does not match layer size");
            if (version == 2)
            {
                var rl = root.TryGetValue("resolution", out var ro) ? ro as List<object> : null;
                if (rl == null || rl.Count != 2 || AsInt(rl[0], "resolution") != project.Width || AsInt(rl[1], "resolution") != project.Height)
                    throw new FormatException("layered resolution does not match layer resolution");
            }
            string active = project.layers[0].Name;
            if (root.TryGetValue("active_layer", out var ao))
            {
                active = ao as string;
                if (active == null || !seen.Contains(active)) throw new FormatException("active_layer must reference an existing layer");
            }
            project.ActiveLayer = active;
            return project;
        }
    }
}
