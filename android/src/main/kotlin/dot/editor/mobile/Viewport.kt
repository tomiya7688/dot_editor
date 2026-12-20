package dot.editor.mobile

import kotlin.math.floor
import kotlin.math.max

// {
//   責務: [Viewport: 画面座標（dp）と画素座標の変換。1画素の表示倍率と作品左上の画面位置を持つ]
//   フィールド: [scale: 1画素の表示サイズ, originX/originY: 作品左上の画面座標]
// }
data class Viewport(val scale: Float, val originX: Float, val originY: Float) {
    init {
        require(scale > 0f) { "scale must be positive" }
    }

    // {
    //   責務: [toPixel: 画面座標を画素座標にする]
    //   引数: [x, y: 画面座標, width, height: 作品の画素数]
    //   戻り値: [画素座標。範囲外はnull]
    // }
    fun toPixel(x: Float, y: Float, width: Int, height: Int): Pair<Int, Int>? {
        val px = floor((x - originX) / scale).toInt()
        val py = floor((y - originY) / scale).toInt()
        return if (px in 0 until width && py in 0 until height) px to py else null
    }

    companion object {
        // {
        //   責務: [fit: 作品が画面に収まる最大の整数倍率で、中央に置く表示を作る]
        //   引数: [screenW, screenH: 画面の大きさ, width, height: 作品の画素数]
        //   戻り値: [Viewport（倍率は最低1）]
        // }
        fun fit(screenW: Int, screenH: Int, width: Int, height: Int): Viewport {
            val s = max(1, minOf(screenW / width, screenH / height))
            return Viewport(s.toFloat(), (screenW - s * width) / 2f, (screenH - s * height) / 2f)
        }
    }
}
