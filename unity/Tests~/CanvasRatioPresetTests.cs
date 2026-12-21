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

        // {
        //   責務: [各プリセットの幅と高さの比が、比率名（例: "16:9"）の比と一致することを検証する]
        //   処理: [
        //     1: 比率名を「:」で分けて a と b を得る
        //     2: 幅×b と 高さ×a が等しいことを確認する（整数の比較で誤差を出さない）
        //   ]
        //   引数: なし
        //   戻り値: なし（不一致があれば失敗）
        // }
        [Fact]
        public void EveryPresetMatchesItsAspectRatioName()
        {
            foreach (var p in CanvasRatioPresets.All)
            {
                var parts = p.Name.Split(':');
                Assert.Equal(2, parts.Length);
                long a = long.Parse(parts[0]);
                long b = long.Parse(parts[1]);
                Assert.Equal(p.Height * a, p.Width * b);
            }
        }

        // {
        //   責務: [比率プリセットの比率名が重複しないことを検証する]
        //   処理: [一覧の名前を集めて件数と重複除去後の件数を比べる]
        //   引数: なし
        //   戻り値: なし（重複があれば失敗）
        // }
        [Fact]
        public void PresetNamesAreUnique()
        {
            var names = CanvasRatioPresets.All.Select(p => p.Name).ToArray();
            Assert.Equal(names.Length, names.Distinct().Count());
        }

        // {
        //   責務: [見つからなかったとき、preset に既定値（名前null・大きさ0）が入ることを検証する]
        //   処理: [未知の比率名で TryFind を呼び、out の値が default と一致するか確認する]
        //   引数: なし
        //   戻り値: なし（既定値でなければ失敗）
        // }
        [Fact]
        public void NotFoundReturnsDefaultPreset()
        {
            Assert.False(CanvasRatioPresets.TryFind("4:3", out var preset));
            Assert.Equal(default(CanvasRatio).Name, preset.Name);
            Assert.Equal(0, preset.Width);
            Assert.Equal(0, preset.Height);
        }
    }
}
