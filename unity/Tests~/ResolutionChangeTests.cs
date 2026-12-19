using System;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [ResolutionChangeTests: 作品の論理解像度の変更（細部保持・細部破棄・全層の一括・取り消し）を検証する。Rust版のset_resolutionと揃える]
    // }
    public class ResolutionChangeTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);
        static readonly Rgba Blue = new Rgba(0, 0, 255, 255);

        [Fact]
        public void PreserveChangeKeepsTheImageAtTheNewResolution()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            Assert.True(p.SetResolution(4, 4));
            Assert.Equal(4, p.Width);
            Assert.Equal(4, p.Height);
            Assert.Equal(Red, p.Sample(0, 0));
            Assert.Equal(Red, p.Sample(1, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(2, 0));
        }

        [Fact]
        public void SameResolutionWithPreserveChangesNothingAndRecordsNothing()
        {
            var p = new Project(2, 2);
            Assert.False(p.SetResolution(2, 2));
            Assert.False(p.Undo());
        }

        [Fact]
        public void OutOfLimitResolutionIsRejected()
        {
            var p = new Project(2, 2);
            Assert.Throws<ArgumentException>(() => p.SetResolution(8193, 1));
            // 辺は上限内でも総画素数が上限を超える
            Assert.Throws<ArgumentException>(() => p.SetResolution(8192, 8192));
            Assert.Equal(2, p.Width);
        }

        [Fact]
        public void ChangeAppliesToEveryLayerAndUndoRedoRestoresIt()
        {
            var p = new Project(2, 2);
            p.Paint(0, 0, Red);
            p.AddLayer("上");
            p.Paint(1, 1, Blue);
            Assert.True(p.SetResolution(3, 3));
            Assert.Equal(3, p.Width);
            Assert.Equal(Blue, p.SampleLayer("上", 2, 2));
            Assert.Equal(new[] { "背景", "上" }, p.LayerNames);

            Assert.True(p.Undo());
            Assert.Equal(2, p.Width);
            Assert.Equal(2, p.Height);
            Assert.Equal(Blue, p.SampleLayer("上", 1, 1));
            Assert.Equal(Red, p.SampleLayer("背景", 0, 0));

            Assert.True(p.Redo());
            Assert.Equal(3, p.Width);
            Assert.Equal(Blue, p.SampleLayer("上", 2, 2));
        }

        [Fact]
        public void DiscardChangeDropsSplitDetailAndKeepsTheVisibleColor()
        {
            var p = new Project(2, 2);
            p.SplitCell(0, 0);
            p.PaintChild(0, 0, 1, 1, Red);
            Assert.True(p.SetResolution(2, 2, DetailPolicy.Discard));
            Assert.False(p.IsSplit(0, 0));
            Assert.False(p.HasDetailAt(0, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(0, 0));
        }
    }
}
