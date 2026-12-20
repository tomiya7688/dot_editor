using System;
using System.Linq;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [CanvasRatioPresetTests: 新規作品の比率プリセット（1:1・16:9・9:16・3:2・2:3）の大きさと、上限（1辺8192・総画素33,177,600）内に収まることを検証する]
    // }
    public class CanvasRatioPresetTests
    {
        [Theory]
        [InlineData("1:1", 5760, 5760, 33177600L)]
        [InlineData("16:9", 7680, 4320, 33177600L)]
        [InlineData("9:16", 4320, 7680, 33177600L)]
        [InlineData("3:2", 7053, 4702, 33163206L)]
        [InlineData("2:3", 4702, 7053, 33163206L)]
        public void PresetHasTheSpecifiedSizeAndPixelCount(string name, int width, int height, long pixels)
        {
            Assert.True(CanvasRatioPresets.TryFind(name, out var preset));
            Assert.Equal(name, preset.Name);
            Assert.Equal(width, preset.Width);
            Assert.Equal(height, preset.Height);
            Assert.Equal(pixels, preset.Pixels);
        }

        [Fact]
        public void AllPresetsAreListedInSpecOrder()
        {
            var names = CanvasRatioPresets.All.Select(p => p.Name).ToArray();
            Assert.Equal(new[] { "1:1", "16:9", "9:16", "3:2", "2:3" }, names);
        }

        [Fact]
        public void EveryPresetFitsTheLimits()
        {
            foreach (var p in CanvasRatioPresets.All)
            {
                Assert.True(p.Width >= 1 && p.Width <= Project.MaxDimension, p.Name);
                Assert.True(p.Height >= 1 && p.Height <= Project.MaxDimension, p.Name);
                Assert.True(p.Pixels <= Project.MaxPixels, p.Name);
            }
        }

        [Fact]
        public void UnknownNameIsNotFound()
        {
            Assert.False(CanvasRatioPresets.TryFind("4:3", out _));
            Assert.False(CanvasRatioPresets.TryFind(null, out _));
        }

        [Fact]
        public void FindByNameIsCaseSensitiveAndExact()
        {
            Assert.False(CanvasRatioPresets.TryFind(" 1:1", out _));
            Assert.True(CanvasRatioPresets.TryFind("16:9", out _));
        }
    }
}
