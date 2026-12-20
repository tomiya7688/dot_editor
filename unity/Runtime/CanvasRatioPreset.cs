using System;
using System.Collections.Generic;

namespace HyperDot
{
    // {
    //   責務: [CanvasRatio: 比率プリセット1件（比率名と幅・高さ）を持つ不変の値]
    //   フィールド: [Name: 比率名（例: "16:9"）, Width/Height: 大きさ（画素）]
    //   補足: [上限（Project.MaxDimension・Project.MaxPixels）内であることは CanvasRatioPresets の定義で保証する]
    // }
    public readonly struct CanvasRatio
    {
        public readonly string Name;
        public readonly int Width;
        public readonly int Height;

        public CanvasRatio(string name, int width, int height)
        {
            Name = name; Width = width; Height = height;
        }

        // {
        //   責務: [Pixels: 幅×高さの総画素数を返す]
        //   戻り値: [総画素数（long）]
        // }
        public long Pixels => (long)Width * Height;
    }

    // {
    //   責務: [CanvasRatioPresets: 新規作品の大きさの比率プリセット（仕様 docs/design/canvas-size-8k.md 3.8）を定数として持ち、比率名から大きさを引く]
    //   補足: [3:2・2:3は、総画素の上限内で最大になる大きさ（7053×4702）を使う]
    // }
    public static class CanvasRatioPresets
    {
        public static readonly CanvasRatio Square = new CanvasRatio("1:1", 5760, 5760);
        public static readonly CanvasRatio Landscape16x9 = new CanvasRatio("16:9", 7680, 4320);
        public static readonly CanvasRatio Portrait9x16 = new CanvasRatio("9:16", 4320, 7680);
        public static readonly CanvasRatio Landscape3x2 = new CanvasRatio("3:2", 7053, 4702);
        public static readonly CanvasRatio Portrait2x3 = new CanvasRatio("2:3", 4702, 7053);

        // {
        //   責務: [All: 比率プリセットの一覧を仕様の順（1:1・16:9・9:16・3:2・2:3）で持つ]
        // }
        public static readonly IReadOnlyList<CanvasRatio> All = new[]
        {
            Square, Landscape16x9, Portrait9x16, Landscape3x2, Portrait2x3,
        };

        // {
        //   責務: [TryFind: 比率名（完全一致）からプリセットを探す]
        //   引数: [name: 比率名（例: "16:9"）。nullは見つからない扱い]
        //   戻り値: [見つかったときtrue。preset に大きさを入れる。見つからないときfalse]
        // }
        public static bool TryFind(string name, out CanvasRatio preset)
        {
            foreach (var p in All)
            {
                if (string.Equals(p.Name, name, StringComparison.Ordinal))
                {
                    preset = p;
                    return true;
                }
            }
            preset = default;
            return false;
        }
    }
}
