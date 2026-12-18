using System;
using System.IO;
using System.IO.Compression;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [SplitPngBudgetTests: 分割画素の編集・JSON往復、PNG書出、総画素数の上限を検証する]
    // }
    public class SplitPngBudgetTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);
        static readonly Rgba Blue = new Rgba(0, 0, 255, 255);

        // Python版が出力した、分割と子画素と保持パッチを含む作品JSON。
        const string PythonSplit = "{\"version\": 2, \"canvas_size\": 2, \"resolution\": [2, 2], \"active_layer\": \"\\u80cc\\u666f\", \"layers\": [{\"name\": \"\\u80cc\\u666f\", \"visible\": true, \"source\": {\"version\": 2, \"canvas_size\": 2, \"resolution\": [2, 2], \"pixels\": [[null, null], [null, \"#0000FF\"]], \"retained_field\": [{\"clip\": [[0, 1], [1, 4], [1, 1], [1, 2]], \"extent\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"resolution\": [1, 1], \"pixels\": [[null]], \"offset\": [0, 0, 0, 0]}, {\"clip\": [[0, 1], [1, 2], [1, 2], [1, 1]], \"extent\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"resolution\": [1, 1], \"pixels\": [[null]], \"offset\": [0, 0, 0, 0]}, {\"clip\": [[0, 1], [0, 1], [1, 4], [1, 4]], \"extent\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"resolution\": [1, 1], \"pixels\": [[null]], \"offset\": [0, 0, 0, 0]}, {\"clip\": [[1, 2], [0, 1], [1, 1], [1, 4]], \"extent\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"resolution\": [1, 1], \"pixels\": [[null]], \"offset\": [0, 0, 0, 0]}, {\"clip\": [[1, 4], [0, 1], [1, 2], [1, 4]], \"extent\": [[1, 4], [0, 1], [1, 2], [1, 4]], \"resolution\": [1, 1], \"pixels\": [[\"#FF0000\"]], \"offset\": [0, 0, 0, 0]}, {\"clip\": [[1, 2], [1, 2], [1, 1], [1, 1]], \"extent\": [[1, 2], [1, 2], [1, 1], [1, 1]], \"resolution\": [1, 1], \"pixels\": [[\"#0000FF\"]], \"offset\": [0, 0, 0, 0]}], \"retained_splits\": [{\"resolution\": [2, 2], \"x\": 0, \"y\": 0, \"base\": null, \"expanded\": true}], \"refined_cells\": [{\"x\": 0, \"y\": 0, \"expanded\": true, \"children\": [[null, \"#FF0000\"], [null, null]]}]}}]}";

        static Project Build()
        {
            var p = new Project(2, 2);
            p.SplitCell(0, 0);
            p.PaintChild(0, 0, 1, 0, Red);
            p.Paint(1, 1, Blue);
            return p;
        }

        static string Norm(string json) => MiniJson.Serialize(MiniJson.Parse(json));

        [Fact]
        public void SplitCellMakesChildrenEditableWithoutChangingParent()
        {
            var p = new Project(2, 2);
            Assert.True(p.SplitCell(0, 0));
            Assert.False(p.SplitCell(0, 0));
            Assert.True(p.IsSplit(0, 0));
            Assert.Equal(Rgba.Transparent, p.SampleChild(0, 0, 1, 0));
            Assert.True(p.PaintChild(0, 0, 1, 0, Red));
            Assert.Equal(Red, p.SampleChild(0, 0, 1, 0));
            Assert.Equal(Rgba.Transparent, p.SampleChild(0, 0, 0, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(0, 0));
        }

        [Fact]
        public void ChildPaintRequiresSplitCellAndValidChild()
        {
            var p = new Project(2, 2);
            Assert.Throws<InvalidOperationException>(() => p.PaintChild(0, 0, 0, 0, Red));
            p.SplitCell(0, 0);
            Assert.Throws<ArgumentOutOfRangeException>(() => p.PaintChild(0, 0, 2, 0, Red));
        }

        [Fact]
        public void ChildPaintIsUndoable()
        {
            var p = new Project(2, 2);
            p.SplitCell(0, 0);
            p.PaintChild(0, 0, 1, 1, Red);
            Assert.True(p.Undo());
            Assert.Equal(Rgba.Transparent, p.SampleChild(0, 0, 1, 1));
            Assert.True(p.Undo());
            Assert.False(p.IsSplit(0, 0));
            Assert.True(p.Redo());
            Assert.True(p.IsSplit(0, 0));
        }

        [Fact]
        public void CollapseKeepsDetailAndDiscardRemovesIt()
        {
            var p = Build();
            Assert.True(p.CollapseCell(0, 0, false));
            Assert.False(p.IsSplit(0, 0));
            Assert.True(p.HasDetailAt(0, 0));
            Assert.True(p.SplitCell(0, 0));
            Assert.Equal(Red, p.SampleChild(0, 0, 1, 0));
            Assert.True(p.CollapseCell(0, 0, true));
            Assert.False(p.HasDetailAt(0, 0));
        }

        [Fact]
        public void SplitRegionSplitsEveryCell()
        {
            var p = new Project(3, 3);
            Assert.Equal(4, p.SplitRegion(0, 0, 2, 2));
            Assert.Equal(0, p.SplitRegion(0, 0, 2, 2));
            Assert.Throws<ArgumentException>(() => p.SplitRegion(2, 2, 2, 2));
        }

        [Fact]
        public void PaintingParentOfSplitKeepsChildDetailByDefault()
        {
            var p = Build();
            Assert.True(p.Paint(0, 0, Blue));
            Assert.Equal(Blue, p.Sample(0, 0));
            Assert.True(p.HasDetailAt(0, 0));
        }

        [Fact]
        public void JsonMatchesPythonOutputForSameOperations()
        {
            Assert.Equal(Norm(PythonSplit), Norm(Build().ToJson()));
        }

        [Fact]
        public void ReadsPythonSplitJsonAndWritesItBackUnchanged()
        {
            var p = Project.FromJson(PythonSplit);
            Assert.True(p.IsSplit(0, 0));
            Assert.Equal(Red, p.SampleChild(0, 0, 1, 0));
            Assert.Equal(Blue, p.Sample(1, 1));
            Assert.Equal(Norm(PythonSplit), Norm(p.ToJson()));
            Assert.True(p.PaintChild(0, 0, 0, 1, Blue));
            var q = Project.FromJson(p.ToJson());
            Assert.Equal(Blue, q.SampleChild(0, 0, 0, 1));
        }

        [Fact]
        public void PreviewDisagreeingWithFieldIsRejected()
        {
            string bad = PythonSplit.Replace("[[null, null], [null, \"#0000FF\"]]", "[[null, null], [null, null]]");
            Assert.Throws<FormatException>(() => Project.FromJson(bad));
        }

        [Fact]
        public void V2LayerWithoutRetainedFieldIsRejected()
        {
            string json = "{\"version\":2,\"canvas_size\":1,\"resolution\":[1,1],\"active_layer\":\"a\",\"layers\":[{\"name\":\"a\",\"visible\":true,\"source\":{\"version\":2,\"canvas_size\":1,\"resolution\":[1,1],\"pixels\":[[null]]}}]}";
            Assert.Throws<FormatException>(() => Project.FromJson(json));
        }

        [Fact]
        public void V1ProjectWithRefinedCellsIsMigrated()
        {
            string json = "{\"version\":1,\"canvas_size\":2,\"layers\":[{\"name\":\"a\",\"visible\":true,\"source\":{\"version\":1,\"canvas_size\":2,\"pixels\":[[null,null],[null,null]],\"refined_cells\":[{\"x\":1,\"y\":0,\"expanded\":true,\"children\":[[\"#FF0000\",null],[null,null]]}]}}]}";
            var p = Project.FromJson(json);
            Assert.True(p.IsSplit(1, 0));
            Assert.Equal(Red, p.SampleChild(1, 0, 0, 0));
        }

        static byte[] Inflate(byte[] z)
        {
            using var src = new MemoryStream(z, 2, z.Length - 2);
            using var ds = new DeflateStream(src, CompressionMode.Decompress);
            using var o = new MemoryStream();
            ds.CopyTo(o);
            return o.ToArray();
        }

        static int Be(byte[] b, int i) => (b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3];

        [Fact]
        public void PngExportHasHeaderAndCorrectPixels()
        {
            var p = new Project(2, 1);
            p.Paint(1, 0, new Rgba(1, 2, 3, 4));
            byte[] png = p.ExportPng();
            Assert.Equal(new byte[] { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A }, png[..8]);
            Assert.Equal(13, Be(png, 8));
            Assert.Equal("IHDR", System.Text.Encoding.ASCII.GetString(png, 12, 4));
            Assert.Equal(2, Be(png, 16));
            Assert.Equal(1, Be(png, 20));
            Assert.Equal(8, png[24]);
            Assert.Equal(6, png[25]);
            int idat = Array.IndexOf(png, (byte)'I', 33);
            int len = Be(png, idat - 4);
            byte[] raw = Inflate(png[(idat + 4)..(idat + 4 + len)]);
            Assert.Equal(new byte[] { 0, 0, 0, 0, 0, 1, 2, 3, 4 }, raw);
            Assert.Equal("IEND", System.Text.Encoding.ASCII.GetString(png, png.Length - 8, 4));
        }

        [Fact]
        public void PngExportAtNativeSizeDoublesExpandedCells()
        {
            var p = Build();
            byte[] png = p.ExportPng();
            Assert.Equal(4, Be(png, 16));
            Assert.Equal(4, Be(png, 20));
        }

        [Fact]
        public void PngExportAtOutputResolutionProjectsDetail()
        {
            var p = Build();
            byte[] png = p.ExportPng(4, 4);
            Assert.Equal(4, Be(png, 16));
            Assert.Throws<ArgumentException>(() => p.ExportPng(0, 4));
        }

        [Fact]
        public void PngCrcIsValid()
        {
            byte[] png = new Project(1, 1).ExportPng();
            int len = Be(png, 8);
            uint crc = (uint)Be(png, 16 + len);
            Assert.Equal(PngWriter.Crc32(png, 12, 4 + len), crc);
        }

        [Fact]
        public void AddLayerBeyondPixelBudgetIsRejected()
        {
            // 保持している画素数は1層あたり1（全面透明）。追加は幅x高さ（4）を足して判定する。
            var p = new Project(2, 2, 5);
            p.AddLayer("b");
            var e = Assert.Throws<PixelBudgetExceededException>(() => p.AddLayer("c"));
            Assert.Equal(6, e.NeededPixels);
            Assert.Equal(5, e.MaxPixels);
            Assert.Equal(2, p.LayerNames.Count);
        }

        [Fact]
        public void FromJsonRejectsOverBudgetBeforeBuilding()
        {
            var p = new Project(2, 2);
            p.AddLayer("b");
            string json = p.ToJson();
            Assert.Throws<PixelBudgetExceededException>(() => Project.FromJson(json, 1));
            Assert.Equal(2, Project.FromJson(json, 2).LayerNames.Count);
        }

        [Fact]
        public void DefaultBudgetMatchesPython()
        {
            Assert.Equal(4160L * 262144L, Project.DefaultMaxPixels);
        }
    }
}
