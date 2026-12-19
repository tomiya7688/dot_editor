using System;

namespace HyperDot
{
    // {
    //   責務: [PixelBudgetExceededException: 作品の合計画素数の上限を超える操作を、実行前に拒否したことを表す]
    //   フィールド: [NeededPixels: 操作後の合計画素数, MaxPixels: 現在の上限]
    // }
    public sealed class PixelBudgetExceededException : InvalidOperationException
    {
        public long NeededPixels { get; }
        public long MaxPixels { get; }

        public PixelBudgetExceededException(long needed, long max)
            : base("total pixel budget exceeded (needed " + needed + ", limit " + max + ")")
        {
            NeededPixels = needed;
            MaxPixels = max;
        }
    }
}
