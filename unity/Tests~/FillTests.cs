using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [FillTests: 塗りつぶし（4近傍の同色領域）の画素・細部・履歴の振る舞いを検証する。Rust版のfillと揃える]
    // }
    public class FillTests
    {
        static readonly Rgba Red = new Rgba(255, 0, 0, 255);
        static readonly Rgba Blue = new Rgba(0, 0, 255, 255);

        [Fact]
        public void FillReplacesOnlyTheContiguousSameColorRegion()
        {
            var p = new Project(3, 3);
            p.Paint(1, 0, Red);
            p.Paint(1, 1, Red);
            p.Paint(1, 2, Red);
            Assert.Equal(3, p.Fill(0, 0, Blue));
            for (int y = 0; y < 3; y++)
            {
                Assert.Equal(Blue, p.Sample(0, y));
                Assert.Equal(Red, p.Sample(1, y));
                Assert.Equal(Rgba.Transparent, p.Sample(2, y));
            }
        }

        [Fact]
        public void FillDoesNotCrossDiagonalNeighbors()
        {
            var p = new Project(2, 2);
            p.Paint(1, 0, Red);
            p.Paint(0, 1, Red);
            // (0,0)の4近傍は赤だけなので、対角の(1,1)は塗られない
            Assert.Equal(1, p.Fill(0, 0, Blue));
            Assert.Equal(Blue, p.Sample(0, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(1, 1));
        }

        [Fact]
        public void FillWithSameColorPreserveChangesNothingAndRecordsNothing()
        {
            var p = new Project(2, 2);
            Assert.Equal(0, p.Fill(0, 0, Rgba.Transparent));
            Assert.False(p.Undo());
        }

        [Fact]
        public void FillOutOfBoundsReturnsZero()
        {
            var p = new Project(2, 2);
            Assert.Equal(0, p.Fill(5, 5, Red));
            Assert.False(p.Undo());
        }

        [Fact]
        public void FillWholeCanvasIsOneUndoStep()
        {
            var p = new Project(3, 3);
            Assert.Equal(9, p.Fill(0, 0, Red));
            Assert.Equal(Red, p.Sample(2, 2));
            Assert.True(p.Undo());
            Assert.Equal(Rgba.Transparent, p.Sample(2, 2));
            Assert.False(p.Undo());
        }

        [Fact]
        public void FillChangesOnlyTheActiveLayer()
        {
            var p = new Project(2, 2);
            p.AddLayer("上");
            Assert.Equal(4, p.Fill(0, 0, Red));
            Assert.Equal(Red, p.SampleLayer("上", 1, 1));
            Assert.Equal(Rgba.Transparent, p.SampleLayer("背景", 1, 1));
        }

        [Fact]
        public void PreserveFillKeepsDetailUnderTheFilledCells()
        {
            var p = new Project(2, 2);
            p.SplitCell(0, 0);
            p.PaintChild(0, 0, 0, 0, Red);
            Assert.True(p.HasDetailAt(0, 0));
            // 透明の4セルすべてが対象。細部のあるセルは親の色だけ変わり、細部は残る
            Assert.Equal(4, p.Fill(1, 1, Blue));
            Assert.Equal(Blue, p.Sample(1, 1));
            Assert.True(p.HasDetailAt(0, 0));
        }

        [Fact]
        public void DiscardFillOfSameColorRemovesDetailOnlyWhereItExists()
        {
            var p = new Project(2, 2);
            p.SplitCell(0, 0);
            p.PaintChild(0, 0, 0, 0, Red);
            // 同じ透明色でも、捨てる方針なら細部のあるセルだけが対象になる。
            // 子画素の赤の境界が(1,0)をまたぐため、(1,0)も細部ありとして数える（Rust版のhas_detail_atと同じ判定）
            Assert.Equal(2, p.Fill(0, 0, Rgba.Transparent, DetailPolicy.Discard));
            Assert.False(p.HasDetailAt(0, 0));
            Assert.False(p.IsSplit(0, 0));
            Assert.Equal(Rgba.Transparent, p.Sample(1, 1));
        }
    }
}
