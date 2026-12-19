using System;
using System.Text;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [DotArtPngTests: 完成絵形式（補助チャンクdtEdを持つPNG）の書出し・読込・エラー種別を検証する。Rust版のdot_art_pngと揃える]
    // }
    public class DotArtPngTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);
        static readonly Rgba Blue = new Rgba(0, 0, 255, 255);

        // {
        //   責務: [ChunkTypeAt: PNGの指定位置にあるチャンクの種別名を返す]
        //   引数: [png: PNGのバイト列, offset: チャンクの先頭（長さの位置）]
        //   戻り値: [4文字の種別名]
        // }
        static string ChunkTypeAt(byte[] png, int offset) => Encoding.ASCII.GetString(png, offset + 4, 4);

        // {
        //   責務: [ReadKind: 読込が失敗したときのDotArtExceptionの種別名を返す]
        //   引数: [png: 読むバイト列]
        //   戻り値: [種別名。失敗しなければnull]
        // }
        static string ReadKind(byte[] png)
        {
            try
            {
                DotArtPng.Read(png);
                return null;
            }
            catch (DotArtException e)
            {
                return e.Kind;
            }
        }

        [Fact]
        public void EncodePlacesDtEdRightAfterIhdrAndEndsWithIend()
        {
            var px = new[] { Red, Blue };
            var png = DotArtPng.Encode(px, 2, 1, new DotArtMeta { Scale = 3, Author = "Tomiya" });
            Assert.Equal("IHDR", ChunkTypeAt(png, 8));
            // IHDRは長さ4+種別4+本体13+CRC4で33バイト。その直後がdtEd
            Assert.Equal("dtEd", ChunkTypeAt(png, 33));
            Assert.Equal("IEND", ChunkTypeAt(png, png.Length - 12));
        }

        [Fact]
        public void ReadReturnsSizeScaleAuthorAndSortedUniquePalette()
        {
            var px = new[] { Red, Blue, Red };
            var file = DotArtPng.Read(DotArtPng.Encode(px, 3, 1, new DotArtMeta { Scale = 3, Author = "Tomiya" }));
            Assert.Equal(3, file.Width);
            Assert.Equal(1, file.Height);
            Assert.NotNull(file.Info);
            Assert.Equal(1L, file.Info.FormatVersion);
            Assert.Equal(3, file.Info.Scale);
            Assert.Equal("Tomiya", file.Info.Author);
            // 色は(R,G,B,A)の昇順で、重複なし
            Assert.Equal(new[] { Blue, Red }, file.Info.Palette.ToArray());
        }

        [Fact]
        public void DefaultMetaWritesScaleOneAndNoAuthor()
        {
            var file = DotArtPng.Read(DotArtPng.Encode(new[] { Red }, 1, 1, new DotArtMeta()));
            Assert.Equal(1, file.Info.Scale);
            Assert.Null(file.Info.Author);
        }

        [Fact]
        public void PngWithoutDtEdReadsWithoutInfo()
        {
            var png = PngWriter.Encode(new[] { Red, Blue }, 2, 1);
            var file = DotArtPng.Read(png);
            Assert.Equal(2, file.Width);
            Assert.Equal(1, file.Height);
            Assert.Null(file.Info);
        }

        [Fact]
        public void ReadRejectsBytesThatAreNotPng()
        {
            Assert.Equal("not_png", ReadKind(new byte[] { 1, 2, 3 }));
        }

        [Fact]
        public void ReadRejectsChunkWithBadCrc()
        {
            var png = DotArtPng.Encode(new[] { Red }, 1, 1, new DotArtMeta());
            // dtEdの本体の先頭（長さ4+種別4の後）を壊すと、CRCが合わなくなる
            png[41] ^= 0xFF;
            Assert.Equal("corrupt", ReadKind(png));
        }

        [Fact]
        public void ReadRejectsResolutionMismatch()
        {
            var json = Encoding.UTF8.GetBytes("{\"format_version\":1,\"width\":5,\"height\":1,\"scale\":1,\"palette\":[]}");
            var png = PngWriter.Encode(new[] { Red, Blue }, 2, 1, "dtEd", json);
            Assert.Equal("resolution_mismatch", ReadKind(png));
        }

        [Fact]
        public void ReadRejectsUnknownFormatVersion()
        {
            var json = Encoding.UTF8.GetBytes("{\"format_version\":2,\"width\":1,\"height\":1,\"scale\":1,\"palette\":[]}");
            var png = PngWriter.Encode(new[] { Red }, 1, 1, "dtEd", json);
            Assert.Equal("unknown_version", ReadKind(png));
        }

        [Fact]
        public void ReadRejectsInvalidScaleAndPalette()
        {
            var zeroScale = Encoding.UTF8.GetBytes("{\"format_version\":1,\"width\":1,\"height\":1,\"scale\":0,\"palette\":[]}");
            Assert.Equal("invalid_field", ReadKind(PngWriter.Encode(new[] { Red }, 1, 1, "dtEd", zeroScale)));
            var badColor = Encoding.UTF8.GetBytes("{\"format_version\":1,\"width\":1,\"height\":1,\"scale\":1,\"palette\":[[256,0,0,255]]}");
            Assert.Equal("invalid_field", ReadKind(PngWriter.Encode(new[] { Red }, 1, 1, "dtEd", badColor)));
        }

        [Fact]
        public void ReadRejectsInvalidJson()
        {
            var bad = Encoding.UTF8.GetBytes("{not json");
            Assert.Equal("invalid_json", ReadKind(PngWriter.Encode(new[] { Red }, 1, 1, "dtEd", bad)));
        }

        [Fact]
        public void EncodeRejectsScaleAndLongAuthorOutOfRange()
        {
            var e1 = Assert.Throws<DotArtException>(() => DotArtPng.Encode(new[] { Red }, 1, 1, new DotArtMeta { Scale = 0 }));
            Assert.Equal("invalid_field", e1.Kind);
            var longAuthor = new string('a', 257);
            var e2 = Assert.Throws<DotArtException>(() => DotArtPng.Encode(new[] { Red }, 1, 1, new DotArtMeta { Author = longAuthor }));
            Assert.Equal("invalid_field", e2.Kind);
        }

        [Fact]
        public void EncodeRejectsMoreThan65536Colors()
        {
            // 8192x9の画素のうち先頭の65537画素だけが異なる色。残りは先頭と同じ色
            var px = new Rgba[8192 * 9];
            for (int i = 0; i < 65537; i++)
                px[i] = new Rgba((byte)(i & 0xFF), (byte)((i >> 8) & 0xFF), (byte)((i >> 16) & 0xFF), 255);
            for (int i = 65537; i < px.Length; i++) px[i] = px[0];
            Assert.Equal(65537, DotArtPng.CountColors(px));
            var e = Assert.Throws<DotArtException>(() => DotArtPng.Encode(px, 8192, 9, new DotArtMeta()));
            Assert.Equal("invalid_field", e.Kind);
        }

        [Fact]
        public void ProjectExportDotArtPngCarriesTheCompositeAndInfo()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            var file = DotArtPng.Read(p.ExportDotArtPng(new DotArtMeta { Scale = 2 }));
            Assert.Equal(2, file.Width);
            Assert.Equal(2, file.Height);
            Assert.Equal(2, file.Info.Scale);
            // 透明（0,0,0,0）と赤の2色
            Assert.Equal(new[] { Rgba.Transparent, Red }, file.Info.Palette.ToArray());
        }
    }
}
