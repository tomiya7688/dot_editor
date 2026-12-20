package dot.editor.mobile

import dot.editor.embed.PixelCanvas
import dot.editor.embed.Rgba
import kotlin.math.abs
import kotlin.math.max

// {
//   責務: [StrokeTracker: 指の押下・移動・離しを画素の線に直して塗る。筆圧は使わない]
//   処理: [移動はBresenhamで補間する。2本目の指が置かれたら描画を止める（線は残す）。1ストロークの取り消しをまとめる]
//   引数: [canvas: 描く先, viewport: 座標変換]
// }
class StrokeTracker(private val canvas: PixelCanvas, var viewport: Viewport) {
    private var activeId: Int? = null
    private var last: Pair<Int, Int>? = null
    private var steps = 0
    private val done = ArrayDeque<Int>()

    // {
    //   責務: [down: 指が触れた]
    //   処理: [既に描画中なら2本目として描画を終える。範囲外の押下は線を始めない]
    //   引数: [id: 指の識別子, x, y: 画面座標, color: 塗る色（透明なら消去）]
    // }
    fun down(id: Int, x: Float, y: Float, color: Rgba) {
        if (activeId != null) {
            finish()
            return
        }
        activeId = id
        steps = 0
        pen = color
        val p = viewport.toPixel(x, y, canvas.width, canvas.height)
        last = p
        if (p != null) plot(p.first, p.second)
    }

    private var pen = Rgba.TRANSPARENT

    // {
    //   責務: [move: 指が動いた。前の位置から直線で補間して塗る]
    //   引数: [id: 指の識別子, x, y: 画面座標]
    // }
    fun move(id: Int, x: Float, y: Float) {
        if (id != activeId) return
        val p = viewport.toPixel(x, y, canvas.width, canvas.height)
        val from = last
        if (p != null) {
            if (from == null) plot(p.first, p.second) else line(from, p)
        }
        last = p
    }

    // {
    //   責務: [up: 指が離れた。ストロークを確定する]
    //   引数: [id: 指の識別子]
    // }
    fun up(id: Int) {
        if (id == activeId) finish()
    }

    // {
    //   責務: [undoStroke: 直近の1ストロークをまとめて取り消す]
    //   戻り値: [取り消せたらtrue]
    // }
    fun undoStroke(): Boolean {
        val n = done.removeLastOrNull() ?: return false
        repeat(n) { canvas.undo() }
        return true
    }

    private fun finish() {
        if (steps > 0) done.add(steps)
        activeId = null
        last = null
        steps = 0
    }

    private fun plot(x: Int, y: Int) {
        val before = canvas.revision
        canvas.paint(x, y, pen)
        if (canvas.revision != before) steps++
    }

    private fun line(a: Pair<Int, Int>, b: Pair<Int, Int>) {
        val n = max(abs(b.first - a.first), abs(b.second - a.second))
        for (i in 1..n) {
            plot(a.first + (b.first - a.first) * i / n, a.second + (b.second - a.second) * i / n)
        }
    }
}
