using System;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [ImageImportTests: PNGの復号・画像の合わせ込み・画像レイヤーの取込を検証する。Rust版のimport imageと揃える]
    // }
    public class ImageImportTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);

        static Rgba[] Gradient(int w, int h)
        {
            var p = new Rgba[w * h];
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) p[y * w + x] = new Rgba((byte)x, (byte)y, 255, 255);
            return p;
        }

        [Fact]
        public void PngRoundTripsThroughWriterAndReader()
        {
            var src = Gradient(5, 3);
            src[4] = new Rgba(1, 2, 3, 77);
            var got = PngReader.Decode(PngWriter.Encode(src, 5, 3), out int w, out int h);
            Assert.Equal((5, 3), (w, h));
            Assert.Equal(src, got);
        }

        [Fact]
        public void DotArtPngIsReadable()
        {
            var src = Gradient(4, 4);
            var got = PngReader.Decode(DotArtPng.Encode(src, 4, 4, null), out _, out _);
            Assert.Equal(src, got);
        }

        [Fact]
        public void BrokenPngFailsWithFormatException()
        {
            var png = PngWriter.Encode(Gradient(2, 2), 2, 2);
            png[20] ^= 0xFF;
            Assert.Throws<FormatException>(() => PngReader.Decode(png, out _, out _));
            Assert.Throws<FormatException>(() => PngReader.Decode(new byte[] { 1, 2, 3 }, out _, out _));
        }

        [Fact]
        public void SmallImageIsCenteredNotEnlarged()
        {
            var f = ImageFit.Fit(Gradient(3, 2), 3, 2, 8, 7);
            Assert.Equal(new Rgba(0, 0, 255, 255), f[2 * 8 + 2]);
            Assert.Equal(new Rgba(2, 1, 255, 255), f[3 * 8 + 4]);
            Assert.Equal(Rgba.Transparent, f[2 * 8 + 1]);
            Assert.Equal(Rgba.Transparent, f[3 * 8 + 5]);
        }

        [Fact]
        public void LargeImageIsShrunkKeepingAspect()
        {
            Assert.Equal((4, 2), ImageFit.Dimensions(20, 10, 4, 4));
            Assert.Equal((2, 1), ImageFit.Dimensions(5, 1, 2, 2));
            var f = ImageFit.Fit(Gradient(20, 10), 20, 10, 4, 4);
            Assert.Equal(Rgba.Transparent, f[0]);
            Assert.Equal(new Rgba(2, 2, 255, 255), f[1 * 4 + 0]);
            Assert.Equal(new Rgba(17, 7, 255, 255), f[2 * 4 + 3]);
        }

        [Fact]
        public void ImportAddsTopLayerKeepsSelectionAndUndoes()
        {
            var p = new Project(4, 4);
            p.Paint(0, 0, Red);
            var png = PngWriter.Encode(Gradient(4, 4), 4, 4);
            string name = p.ImportPng(png);
            Assert.Equal("画像", name);
            Assert.Equal(Project.DefaultLayerName, p.ActiveLayer);
            Assert.Equal(new[] { Project.DefaultLayerName, "画像" }, p.LayerNames);
            Assert.Equal(new Rgba(1, 2, 255, 255), p.SampleLayer("画像", 1, 2));
            Assert.Equal("画像2", p.ImportPng(png));
            Assert.True(p.Undo());
            Assert.True(p.Undo());
            Assert.Equal(new[] { Project.DefaultLayerName }, p.LayerNames);
            Assert.True(p.Redo());
            Assert.Equal(Project.DefaultLayerName, p.ActiveLayer);
            Assert.Equal(Red, p.SampleLayer(Project.DefaultLayerName, 0, 0));
        }

        [Fact]
        public void ImportedLayerSurvivesJsonRoundTrip()
        {
            var p = new Project(4, 4);
            p.ImportImage(Gradient(2, 2), 2, 2);
            var q = Project.FromJson(p.ToJson());
            Assert.Equal(p.SampleLayer("画像", 1, 1), q.SampleLayer("画像", 1, 1));
            Assert.Equal(p.ToJson(), q.ToJson());
        }
    }
}
