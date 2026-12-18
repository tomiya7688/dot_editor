using System;
using System.Collections.Generic;

namespace HyperDot
{
    // {
    //   責務: [Project: レイヤー付きの作品。作成・描画・分割・取り消し/やり直し・JSON v2の読書き・PNG書出を、C#だけで受け持つ（Python版pixel_layersの移植）]
    //   フィールド: [Width/Height: 解像度, ActiveLayer: 描画先レイヤー名, LayerNames: 合成順（下から上）のレイヤー名, MaxPixels: 保持画素数の合計上限]
    //   補足: [Python版のversion 2 JSONと互換（分割・保持細部を含む）。PNGは通常のPNG（dtEd付きの完成絵形式は未対応）]
    // }
    public sealed class Project
    {
        public const int MaxDimension = 8192;
        public const long MaxPixels = 33177600;
        public const int MaxLayers = 256;
        public const string DefaultLayerName = "背景";
        // 設定の既定値（4160 MiB）を画素数にした合計上限。Python版のDEFAULT_MAX_PIXELSと同じ。
        public const long DefaultMaxPixels = 4160L * 262144L;
        const int MaxHistory = 1000;

        sealed class Layer
        {
            public string Name;
            public bool Visible = true;
            public PixelCanvas Canvas;
        }

        interface IEdit { void Undo(Project p); void Redo(Project p); }

        sealed class CanvasEdit : IEdit
        {
            public PixelCanvas Canvas; public CanvasState Before, After;
            public void Undo(Project p) { Canvas.Restore(Before); }
            public void Redo(Project p) { Canvas.Restore(After); }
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
        public long MaxStoredPixels { get; }

        // {
        //   責務: [Project: 背景レイヤー1枚の空の作品を作る]
        //   引数: [width/height: 1..8192、総画素数は33,177,600以下, maxPixels: 保持画素数の合計上限]
        //   エラー: [ArgumentException（寸法不正）]
        // }
        public Project(int width, int height, long maxPixels = DefaultMaxPixels)
        {
            CheckSize(width, height);
            Width = width;
            Height = height;
            MaxStoredPixels = maxPixels;
            layers.Add(new Layer { Name = DefaultLayerName, Canvas = new PixelCanvas(width, height) });
            ActiveLayer = DefaultLayerName;
        }

        static void CheckSize(int w, int h)
        {
            if (w < 1 || w > MaxDimension || h < 1 || h > MaxDimension)
                throw new ArgumentException("resolution dimensions must be 1.." + MaxDimension);
            if ((long)w * h > MaxPixels)
                throw new ArgumentException("resolution must contain at most " + MaxPixels + " pixels");
        }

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

        PixelCanvas Active => Find(ActiveLayer).Canvas;

        // 全レイヤーの保持画素数の合計。
        long StoredPixels()
        {
            long n = 0;
            foreach (var l in layers) n += l.Canvas.StoredPixels();
            return n;
        }

        void CheckBudget(long needed)
        {
            if (needed > MaxStoredPixels) throw new PixelBudgetExceededException(needed, MaxStoredPixels);
        }

        void Record(IEdit e)
        {
            undoStack.Add(e);
            if (undoStack.Count > MaxHistory) undoStack.RemoveAt(0);
            redoStack.Clear();
        }

        // 選択中レイヤーへの編集を1回分として履歴に記録する。変化が無ければ記録しない。
        bool EditActive(Func<PixelCanvas, bool> op)
        {
            var c = Active;
            var before = c.Capture();
            long storedBefore = StoredPixels();
            if (!op(c)) return false;
            if (StoredPixels() > MaxStoredPixels && StoredPixels() > storedBefore)
            {
                long needed = StoredPixels();
                c.Restore(before);
                throw new PixelBudgetExceededException(needed, MaxStoredPixels);
            }
            Record(new CanvasEdit { Canvas = c, Before = before, After = c.Capture() });
            return true;
        }

        // {
        //   責務: [AddLayer: 最上層に空のレイヤーを足して選択する。取り消せる]
        //   エラー: [ArgumentException（空名・重複・256層超過）, PixelBudgetExceededException（合計画素数の上限）]
        // }
        public void AddLayer(string name)
        {
            if (name == null || name.Trim().Length == 0) throw new ArgumentException("layer name must not be empty");
            string clean = name.Trim();
            foreach (var l in layers) if (l.Name == clean) throw new ArgumentException("layer already exists: " + clean);
            if (layers.Count >= MaxLayers) throw new ArgumentException("too many layers");
            CheckBudget(StoredPixels() + (long)Width * Height);
            var layer = new Layer { Name = clean, Canvas = new PixelCanvas(Width, Height) };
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
        //   責務: [Paint: 選択中レイヤーの親画素1つを指定色にする]
        //   戻り値: [画素が変わればtrue（同じ色なら履歴も積まない）]
        // }
        public bool Paint(int x, int y, Rgba color, DetailPolicy policy = DetailPolicy.Preserve) =>
            EditActive(c => c.Paint(x, y, color, policy));

        // {
        //   責務: [Erase: 選択中レイヤーの親画素1つを透明にする]
        // }
        public bool Erase(int x, int y, DetailPolicy policy = DetailPolicy.Preserve) => Paint(x, y, Rgba.Transparent, policy);

        // {
        //   責務: [PaintChild: 分割済みセルの子画素(cx,cy)を指定色にする]
        //   エラー: [InvalidOperationException（分割セルでない）, ArgumentOutOfRangeException（子座標）]
        // }
        public bool PaintChild(int x, int y, int cx, int cy, Rgba color, DetailPolicy policy = DetailPolicy.Preserve) =>
            EditActive(c => c.PaintChild(x, y, cx, cy, color, policy));

        // {
        //   責務: [SplitCell: セルを2x2の子画素へ分割する]
        // }
        public bool SplitCell(int x, int y) => EditActive(c => c.SplitCell(x, y));

        // {
        //   責務: [SplitRegion: 矩形内のセルをまとめて分割する（1回の取り消し単位）]
        //   戻り値: [新たに分割した数]
        // }
        public int SplitRegion(int x, int y, int w, int h)
        {
            int n = 0;
            EditActive(c => { n = c.SplitRegion(x, y, w, h); return n > 0; });
            return n;
        }

        // {
        //   責務: [CollapseCell: 分割を閉じる。discardDetailなら細部も捨てる]
        // }
        public bool CollapseCell(int x, int y, bool discardDetail) => EditActive(c => c.CollapseCell(x, y, discardDetail));

        public bool IsSplit(int x, int y) => Active.IsSplit(x, y);

        public bool HasDetailAt(int x, int y) => Active.HasDetailAt(x, y);

        public Rgba Sample(int x, int y) => Active.Sample(x, y);

        public Rgba SampleChild(int x, int y, int cx, int cy) => Active.SampleChild(x, y, cx, cy);

        public Rgba SampleLayer(string name, int x, int y) => Find(name).Canvas.Sample(x, y);

        // 下の色の上に上の色を重ねる（通常のアルファ合成。8ビットに丸める）。
        static Rgba Over(Rgba below, Rgba above)
        {
            double sa = above.A / 255.0, ba = below.A / 255.0;
            double oa = sa + ba * (1 - sa);
            if (oa <= 0) return Rgba.Transparent;
            byte Ch(byte s, byte b) => (byte)Math.Round((s * sa + b * ba * (1 - sa)) / oa);
            return new Rgba(Ch(above.R, below.R), Ch(above.G, below.G), Ch(above.B, below.B), (byte)Math.Round(oa * 255));
        }

        // {
        //   責務: [Composite: 表示中のレイヤーを下から順に合成した、親画素1つの色を返す]
        // }
        public Rgba Composite(int x, int y)
        {
            var acc = Rgba.Transparent;
            foreach (var l in layers)
                if (l.Visible) acc = Over(acc, l.Canvas.Sample(x, y));
            return acc;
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
        //   責務: [ExportPng: 表示中のレイヤーを合成し、ネイティブ解像度（展開した分割があれば2倍）のPNGにする]
        //   戻り値: [PNGのバイト列]
        // }
        public byte[] ExportPng()
        {
            int tw = Width, th = Height;
            foreach (var l in layers)
            {
                var n = l.Canvas.NativeSize();
                tw = Math.Max(tw, n.Item1); th = Math.Max(th, n.Item2);
            }
            var acc = new Rgba[tw * th];
            foreach (var l in layers)
            {
                if (!l.Visible) continue;
                var n = l.Canvas.NativeSize();
                var px = l.Canvas.RenderNative();
                for (int y = 0; y < th; y++)
                    for (int x = 0; x < tw; x++)
                        acc[y * tw + x] = Over(acc[y * tw + x], px[(y * n.Item2 / th) * n.Item1 + x * n.Item1 / tw]);
            }
            return PngWriter.Encode(acc, tw, th);
        }

        // {
        //   責務: [ExportPng: 保持細部を指定解像度へ直接投影して合成したPNGにする]
        //   エラー: [ArgumentException（寸法が範囲外）]
        // }
        public byte[] ExportPng(int width, int height)
        {
            CheckSize(width, height);
            var acc = new Rgba[width * height];
            foreach (var l in layers)
            {
                if (!l.Visible) continue;
                var px = l.Canvas.RenderResolution(width, height);
                for (int i = 0; i < acc.Length; i++) acc[i] = Over(acc[i], px[i]);
            }
            return PngWriter.Encode(acc, width, height);
        }

        // {
        //   責務: [ToJson: 作品をPython版互換のJSON v2文字列にする（分割・保持細部を含む。編集履歴は含めない）]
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
                    ["source"] = l.Canvas.ToSource(),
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

        static long AsInt(object v, string what)
        {
            if (v is long l) return l;
            throw new FormatException(what + " must be an integer");
        }

        // {
        //   責務: [FromJson: version 1または2の作品JSONから作品を復元する]
        //   処理: [形式・層数(1..256)・名前の重複と空名・表示フラグ・全層の解像度一致・active_layerの実在を検証する。各層は画像を作る前に、宣言された保持画素数で合計上限を判定する。履歴は空]
        //   引数: [json: 作品JSON, maxPixels: 保持画素数の合計上限]
        //   戻り値: [復元した作品]
        //   エラー: [FormatException（不正な形式）, PixelBudgetExceededException（上限超過）]
        // }
        public static Project FromJson(string json, long maxPixels = DefaultMaxPixels)
        {
            var root = MiniJson.Parse(json) as Dictionary<string, object>;
            if (root == null) throw new FormatException("layered project must be a JSON object");
            long version = root.TryGetValue("version", out var vv) ? AsInt(vv, "version") : 1;
            if (version != 1 && version != 2) throw new FormatException("unsupported layered project version");
            var entries = root.TryGetValue("layers", out var le) ? le as List<object> : null;
            if (entries == null || entries.Count < 1 || entries.Count > MaxLayers)
                throw new FormatException("layer source must contain 1..256 layers");

            var loaded = new List<Layer>();
            var seen = new HashSet<string>();
            long stored = 0;
            int w = 0, h = 0;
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
                entry.TryGetValue("source", out var src);
                var srcDict = src as Dictionary<string, object>;
                // 画像を作る前に、宣言された保持画素数で上限を確かめる。
                long declared = srcDict != null && srcDict.TryGetValue("retained_field", out var rf) ? ResolutionField.DeclaredStoredPixels(rf) : 0;
                if (stored + declared > maxPixels) throw new PixelBudgetExceededException(stored + declared, maxPixels);
                var canvas = PixelCanvas.FromSource(src);
                if (loaded.Count == 0) { w = canvas.Width; h = canvas.Height; }
                else if (canvas.Width != w || canvas.Height != h)
                    throw new FormatException("all layers must use the same canvas size and resolution");
                stored += canvas.StoredPixels();
                if (stored > maxPixels) throw new PixelBudgetExceededException(stored, maxPixels);
                loaded.Add(new Layer { Name = name, Visible = visible, Canvas = canvas });
            }

            if (root.TryGetValue("canvas_size", out var cs) && cs != null && AsInt(cs, "canvas_size") != w)
                throw new FormatException("layered canvas_size does not match layer size");
            if (version == 2)
            {
                var rl = root.TryGetValue("resolution", out var ro) ? ro as List<object> : null;
                if (rl == null || rl.Count != 2 || AsInt(rl[0], "resolution") != w || AsInt(rl[1], "resolution") != h)
                    throw new FormatException("layered resolution does not match layer resolution");
            }
            string active = loaded[0].Name;
            if (root.TryGetValue("active_layer", out var ao))
            {
                active = ao as string;
                if (active == null || !seen.Contains(active)) throw new FormatException("active_layer must reference an existing layer");
            }
            var project = new Project(w, h, maxPixels);
            project.layers.Clear();
            project.layers.AddRange(loaded);
            project.ActiveLayer = active;
            return project;
        }
    }
}
