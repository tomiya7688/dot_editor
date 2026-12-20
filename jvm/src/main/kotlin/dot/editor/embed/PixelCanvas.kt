package dot.editor.embed

// {
//   責務: [PixelCanvas: 1枚分の画素格子と取り消し・やり直し履歴を持つ]
//   フィールド: [width, height: 画素数, pixels: 行優先のARGB配列, undoStack/redoStack: 変更の履歴]
//   補足: [履歴は作品JSONへ保存しない]
// }
class PixelCanvas(val width: Int, val height: Int) {
    init {
        require(width > 0 && height > 0) { "canvas size must be positive" }
        require(width <= MAX_DIMENSION && height <= MAX_DIMENSION) { "canvas side exceeds limit" }
        require(width.toLong() * height <= MAX_PIXELS) { "canvas is too large" }
    }

    private var pixels = IntArray(width * height)

    // {
    //   責務: [retained: 保持細部。新規は全域を覆う1枚のパッチ、読込んだ値は検査済みのもの。画素編集は Rust 版の Discard の規則で変える]
    // }
    var retained: Retained = Retained.fromRaster(width, height, pixels)
        internal set

    // {
    //   責務: [revision: 画素または保持細部を変えた回数（変更の有無の判定に使う）]
    // }
    internal var revision = 0L
        private set

    // {
    //   責務: [recordHistory: falseなら画素単位の履歴を持たない（Documentが作品単位の履歴を持つ場合）]
    // }
    internal var recordHistory = true

    // {
    //   責務: [Change: 1操作分の変更（位置・変更前後の画素と保持細部）]
    // }
    private class Change(
        val index: IntArray,
        val before: IntArray,
        val after: IntArray,
        val retainedBefore: Retained,
        val retainedAfter: Retained,
    )

    private val undoStack = ArrayList<Change>()
    private val redoStack = ArrayList<Change>()

    val canUndo: Boolean get() = undoStack.isNotEmpty()
    val canRedo: Boolean get() = redoStack.isNotEmpty()

    private fun offset(x: Int, y: Int): Int {
        require(x in 0 until width && y in 0 until height) { "pixel out of range" }
        return y * width + x
    }

    private fun pack(c: Rgba) = packArgb(c)

    private fun unpack(v: Int) = unpackArgb(v)

    // {
    //   責務: [get: 指定画素の色を返す]
    //   引数: [x, y: 座標]
    //   戻り値: [色。範囲外はIllegalArgumentException]
    // }
    fun get(x: Int, y: Int): Rgba = unpack(pixels[offset(x, y)])

    // {
    //   責務: [paint: 1画素を塗り、履歴に1操作として記録する]
    //   処理: [同じ色なら何も記録しない。やり直し履歴は破棄する]
    //   引数: [x, y: 座標, color: 塗る色]
    // }
    fun paint(x: Int, y: Int, color: Rgba) {
        val i = offset(x, y)
        if (pixels[i] == pack(color) && !retained.hasDetailAt(x, y, width, height)) return
        val r = retained.discardCell(x, y, width, height, color)
        apply(Change(intArrayOf(i), intArrayOf(pixels[i]), intArrayOf(pack(color)), retained, r))
    }

    // {
    //   責務: [erase: 1画素を完全透明にする]
    //   引数: [x, y: 座標]
    // }
    fun erase(x: Int, y: Int) = paint(x, y, Rgba.TRANSPARENT)

    // {
    //   責務: [fill: 上下左右でつながる同色領域を塗りつぶす（1回の取り消しで戻る）]
    //   引数: [x, y: 開始座標, color: 塗る色]
    //   戻り値: [変更した画素数]
    // }
    fun fill(x: Int, y: Int, color: Rgba): Int {
        val start = offset(x, y)
        val target = pixels[start]
        val value = pack(color)
        if (target == value) return 0
        val seen = BooleanArray(pixels.size)
        val stack = ArrayDeque<Int>()
        val found = ArrayList<Int>()
        stack.add(start)
        seen[start] = true
        while (stack.isNotEmpty()) {
            val p = stack.removeLast()
            found.add(p)
            val px = p % width
            val py = p / width
            for ((nx, ny) in listOf(px - 1 to py, px + 1 to py, px to py - 1, px to py + 1)) {
                if (nx !in 0 until width || ny !in 0 until height) continue
                val n = ny * width + nx
                if (!seen[n] && pixels[n] == target) {
                    seen[n] = true
                    stack.add(n)
                }
            }
        }
        val index = found.toIntArray()
        var r = retained
        for (p in index) r = r.discardCell(p % width, p / width, width, height, color)
        apply(Change(index, IntArray(index.size) { target }, IntArray(index.size) { value }, retained, r))
        return index.size
    }

    private fun apply(change: Change) {
        val keep = change.index.indices.filter { change.before[it] != change.after[it] }
        if (keep.isEmpty() && change.retainedBefore == change.retainedAfter) return
        val c = Change(
            IntArray(keep.size) { change.index[keep[it]] },
            IntArray(keep.size) { change.before[keep[it]] },
            IntArray(keep.size) { change.after[keep[it]] },
            change.retainedBefore,
            change.retainedAfter,
        )
        for (k in c.index.indices) pixels[c.index[k]] = c.after[k]
        retained = c.retainedAfter
        revision++
        if (recordHistory) {
            undoStack.add(c)
            redoStack.clear()
        }
    }

    // {
    //   責務: [undo: 直前の操作を取り消す]
    //   戻り値: [取り消せたらtrue]
    // }
    fun undo(): Boolean {
        val c = undoStack.removeLastOrNull() ?: return false
        for (k in c.index.indices) pixels[c.index[k]] = c.before[k]
        retained = c.retainedBefore
        revision++
        redoStack.add(c)
        return true
    }

    // {
    //   責務: [redo: 取り消した操作をやり直す]
    //   戻り値: [やり直せたらtrue]
    // }
    fun redo(): Boolean {
        val c = redoStack.removeLastOrNull() ?: return false
        for (k in c.index.indices) pixels[c.index[k]] = c.after[k]
        retained = c.retainedAfter
        revision++
        undoStack.add(c)
        return true
    }

    // {
    //   責務: [loadPixel: 読込時に履歴を残さず画素を設定する]
    //   引数: [x, y: 座標, color: 色]
    // }
    internal fun loadPixel(x: Int, y: Int, color: Rgba) {
        pixels[offset(x, y)] = pack(color)
    }

    // {
    //   責務: [rawPixels: 画素配列を読み取り専用で共有する（作品の履歴用）。detach後に書き換わらない]
    // }
    internal fun rawPixels(): IntArray = pixels

    // {
    //   責務: [detach: 画素配列を複製し、以前共有した配列を書き換えないようにする]
    // }
    internal fun detach() {
        pixels = pixels.copyOf()
    }

    // {
    //   責務: [restore: 履歴を残さず画素配列と保持細部を差し替える]
    //   引数: [data: 共有してよい画素配列（書き換えない）, detail: 保持細部]
    // }
    internal fun restore(data: IntArray, detail: Retained) {
        require(data.size == pixels.size) { "pixel data size mismatch" }
        pixels = data
        retained = detail
        revision++
    }

    // {
    //   責務: [resampled: 最近傍法（Pillow NEAREST）で大きさを変えた新しいキャンバスを作る]
    //   引数: [newWidth, newHeight: 新しい大きさ, policy: 保持細部の方針（PRESERVEは細部を残し、DISCARDは画素から作り直す）]
    //   戻り値: [履歴の無い新しいキャンバス]
    // }
    internal fun resampled(newWidth: Int, newHeight: Int, policy: DetailPolicy): PixelCanvas {
        val out = PixelCanvas(newWidth, newHeight)
        for (y in 0 until newHeight) {
            val sy = ((2L * y + 1) * height / (2L * newHeight)).toInt()
            for (x in 0 until newWidth) {
                val sx = ((2L * x + 1) * width / (2L * newWidth)).toInt()
                out.pixels[y * newWidth + x] = pixels[sy * width + sx]
            }
        }
        out.retained = retained.forResolutionChange(policy, out)
        return out
    }

    companion object {
        // {
        //   責務: [MAX_PIXELS: 画素数の上限（8K仕様の33,177,600 = 7680x4320。Python版・Rust版と同じ）]
        // }
        const val MAX_PIXELS = 33_177_600L

        // {
        //   責務: [MAX_DIMENSION: 1辺の上限（8192。Python版・Rust版と同じ）]
        // }
        const val MAX_DIMENSION = 8192
    }
}
