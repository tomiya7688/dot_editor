using System;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [ProjectTests: 作品の作成・描画・取り消し・JSON v2の読書きを検証する]
    // }
    public class ProjectTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);

        [Fact]
        public void NewProjectHasTransparentBackgroundLayer()
        {
            var p = new Project(4, 3);
            Assert.Equal(4, p.Width);
            Assert.Equal(3, p.Height);
            Assert.Equal("背景", p.ActiveLayer);
            Assert.Equal(Rgba.Transparent, p.Sample(0, 0));
        }

        [Fact]
        public void InvalidSizeIsRejected()
        {
            Assert.Throws<ArgumentException>(() => new Project(0, 4));
            Assert.Throws<ArgumentException>(() => new Project(8193, 4));
        }

        [Fact]
        public void PaintChangesPixelAndReportsChange()
        {
            var p = new Project(2, 2);
            Assert.True(p.Paint(1, 1, Red));
            Assert.Equal(Red, p.Sample(1, 1));
            Assert.False(p.Paint(1, 1, Red));
            Assert.False(p.Paint(2, 0, Red));
            Assert.Throws<ArgumentOutOfRangeException>(() => p.Sample(2, 0));
        }

        [Fact]
        public void EraseMakesPixelTransparent()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            Assert.True(p.Erase(0, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(0, 0));
        }

        [Fact]
        public void UndoAndRedoRestorePixels()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            Assert.True(p.Undo());
            Assert.Equal(Rgba.Transparent, p.Sample(0, 0));
            Assert.True(p.Redo());
            Assert.Equal(Red, p.Sample(0, 0));
            Assert.True(p.Undo());
            Assert.False(p.Undo());
        }

        [Fact]
        public void NewEditClearsRedo()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            p.Undo();
            p.Paint(1, 0, Red);
            Assert.False(p.Redo());
        }

        [Fact]
        public void AddLayerIsUndoable()
        {
            var p = new Project(2, 2);
            p.AddLayer("下絵");
            Assert.Equal("下絵", p.ActiveLayer);
            Assert.Equal(2, p.LayerNames.Count);
            Assert.Throws<ArgumentException>(() => p.AddLayer("下絵"));
            Assert.Throws<ArgumentException>(() => p.AddLayer("  "));
            p.Undo();
            Assert.Single(p.LayerNames);
            Assert.Equal("背景", p.ActiveLayer);
        }

        [Fact]
        public void PaintGoesToActiveLayerAndCompositeStacksVisible()
        {
            var p = new Project(1, 1);
            p.Paint(0, 0, Red);
            p.AddLayer("上");
            p.Paint(0, 0, new Rgba(0, 0, 255, 255));
            Assert.Equal(new Rgba(0, 0, 255, 255), p.Composite(0, 0));
            p.SetLayerVisible("上", false);
            Assert.Equal(Red, p.Composite(0, 0));
        }

        [Fact]
        public void ToJsonMatchesPythonV2Shape()
        {
            var p = new Project(2, 2);
            p.Paint(1, 1, Red);
            string json = p.ToJson();
            var doc = (System.Collections.Generic.Dictionary<string, object>)MiniJson.Parse(json);
            Assert.Equal(2.0, Convert.ToDouble(doc["version"]));
            Assert.Equal("背景", doc["active_layer"]);
            Assert.Contains("\"#FF0000\"", json);
            Assert.Contains("\"retained_field\"", json);
            Assert.Contains("\"retained_splits\"", json);
        }

        [Fact]
        public void JsonRoundTripKeepsLayersVisibilityAndAlpha()
        {
            var p = new Project(3, 2);
            p.Paint(2, 1, new Rgba(1, 2, 3, 128));
            p.AddLayer("上");
            p.SetLayerVisible("上", false);
            p.Paint(0, 0, Red);
            var q = Project.FromJson(p.ToJson());
            Assert.Equal(3, q.Width);
            Assert.Equal(2, q.Height);
            Assert.Equal("上", q.ActiveLayer);
            Assert.False(q.IsLayerVisible("上"));
            Assert.Equal(new Rgba(1, 2, 3, 128), q.SampleLayer("背景", 2, 1));
            Assert.Equal(Red, q.SampleLayer("上", 0, 0));
            Assert.False(q.Undo());
        }

        [Fact]
        public void FromJsonReadsPythonOutput()
        {
            const string json = "{\"version\": 2, \"canvas_size\": 2, \"resolution\": [2, 2], \"active_layer\": \"\\u80cc\\u666f\", \"layers\": [{\"name\": \"\\u80cc\\u666f\", \"visible\": true, \"source\": {\"version\": 2, \"canvas_size\": 2, \"resolution\": [2, 2], \"pixels\": [[null, null], [null, \"#FF0000\"]], \"retained_field\": [{\"clip\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"extent\": [[0, 1], [0, 1], [1, 1], [1, 1]], \"resolution\": [2, 2], \"pixels\": [[null, null], [null, \"#FF0000\"]], \"offset\": [0, 0, 0, 0]}], \"retained_splits\": []}}]}";
            var p = Project.FromJson(json);
            Assert.Equal(Red, p.Sample(1, 1));
            Assert.Equal("背景", p.ActiveLayer);
        }

        [Theory]
        [InlineData("[]")]
        [InlineData("{\"version\": 3, \"layers\": []}")]
        [InlineData("{\"version\": 2, \"layers\": []}")]
        [InlineData("{not json")]
        public void InvalidJsonIsRejected(string json)
        {
            Assert.Throws<FormatException>(() => Project.FromJson(json));
        }

        [Fact]
        public void BadColorAndDuplicateLayerAreRejected()
        {
            const string head = "{\"version\":2,\"canvas_size\":1,\"resolution\":[1,1],\"active_layer\":\"a\",\"layers\":[";
            string layer(string c) => "{\"name\":\"a\",\"visible\":true,\"source\":{\"version\":2,\"canvas_size\":1,\"resolution\":[1,1],\"pixels\":[[" + c + "]],\"retained_field\":[{\"clip\":[[0,1],[0,1],[1,1],[1,1]],\"extent\":[[0,1],[0,1],[1,1],[1,1]],\"resolution\":[1,1],\"pixels\":[[" + c + "]],\"offset\":[0,0,0,0]}],\"retained_splits\":[]}}";
            Assert.Throws<FormatException>(() => Project.FromJson(head + layer("\"red\"") + "]}"));
            Assert.Throws<FormatException>(() => Project.FromJson(head + layer("null") + "," + layer("null") + "]}"));
        }

        [Fact]
        public void MiniJsonRoundTripsEscapes()
        {
            string s = MiniJson.Serialize(new System.Collections.Generic.List<object> { "a\"b\\c\n日本", null, true, 3L });
            var back = (System.Collections.Generic.List<object>)MiniJson.Parse(s);
            Assert.Equal("a\"b\\c\n日本", back[0]);
            Assert.Null(back[1]);
            Assert.Equal(true, back[2]);
        }
    }
}
