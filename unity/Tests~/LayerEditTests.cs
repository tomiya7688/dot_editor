using System;
using HyperDot;
using Xunit;

namespace HyperDot.Tests
{
    // {
    //   責務: [LayerEditTests: レイヤーの削除・改名・並べ替えと、その取り消しを検証する。Rust版のremove_layer・rename_layer・move_layerと揃える]
    // }
    public class LayerEditTests
    {
        [Fact]
        public void RemoveLayerRemovesTheNamedLayerKeepingTheActiveOne()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            p.AddLayer("B");
            p.RemoveLayer("A");
            Assert.Equal(new[] { "背景", "B" }, p.LayerNames);
            Assert.Equal("B", p.ActiveLayer);
        }

        [Fact]
        public void RemovingTheActiveLayerSelectsTheFirstLayer()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            Assert.Equal("A", p.ActiveLayer);
            p.RemoveLayer("A");
            Assert.Equal("背景", p.ActiveLayer);
        }

        [Fact]
        public void RemovingTheLastLayerIsRejected()
        {
            var p = new Project(2, 2);
            Assert.Throws<InvalidOperationException>(() => p.RemoveLayer("背景"));
            Assert.Equal(new[] { "背景" }, p.LayerNames);
        }

        [Fact]
        public void UndoOfRemoveRestoresPositionAndActiveLayer()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            p.AddLayer("B");
            p.RemoveLayer("A");
            Assert.True(p.Undo());
            Assert.Equal(new[] { "背景", "A", "B" }, p.LayerNames);
            Assert.Equal("B", p.ActiveLayer);
        }

        [Fact]
        public void RenameLayerChangesNameAndFollowsTheActiveLayer()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            Assert.True(p.RenameLayer("A", "  B  "));
            Assert.Equal(new[] { "背景", "B" }, p.LayerNames);
            Assert.Equal("B", p.ActiveLayer);
            Assert.True(p.Undo());
            Assert.Equal(new[] { "背景", "A" }, p.LayerNames);
            Assert.Equal("A", p.ActiveLayer);
        }

        [Fact]
        public void RenameToTheSameNameChangesNothing()
        {
            var p = new Project(2, 2);
            Assert.False(p.RenameLayer("背景", "背景"));
            Assert.False(p.Undo());
        }

        [Fact]
        public void RenameRejectsEmptyAndDuplicateNames()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            Assert.Throws<ArgumentException>(() => p.RenameLayer("A", "  "));
            Assert.Throws<ArgumentException>(() => p.RenameLayer("A", "背景"));
            Assert.Equal(new[] { "背景", "A" }, p.LayerNames);
        }

        [Fact]
        public void MoveLayerSwapsWithNeighborAndStopsAtTheEnds()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            p.AddLayer("B");
            Assert.True(p.MoveLayer("B", Project.MoveDirection.Down));
            Assert.Equal(new[] { "背景", "B", "A" }, p.LayerNames);
            Assert.Equal("B", p.ActiveLayer);
            // 最下層を下へ、最上層を上へは動かせない
            Assert.False(p.MoveLayer("背景", Project.MoveDirection.Down));
            Assert.False(p.MoveLayer("A", Project.MoveDirection.Up));
            Assert.True(p.Undo());
            Assert.Equal(new[] { "背景", "A", "B" }, p.LayerNames);
        }

        [Fact]
        public void MoveLayerUpAndRedoRestoreTheOrder()
        {
            var p = new Project(2, 2);
            p.AddLayer("A");
            Assert.True(p.MoveLayer("背景", Project.MoveDirection.Up));
            Assert.Equal(new[] { "A", "背景" }, p.LayerNames);
            Assert.True(p.Undo());
            Assert.Equal(new[] { "背景", "A" }, p.LayerNames);
            Assert.True(p.Redo());
            Assert.Equal(new[] { "A", "背景" }, p.LayerNames);
        }
    }
}
