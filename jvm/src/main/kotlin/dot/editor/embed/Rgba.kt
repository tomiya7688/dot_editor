package dot.editor.embed

// {
//   責務: [Rgba: ストレートアルファの8ビット色を表す]
//   フィールド: [r, g, b, a: 各0..255]
// }
data class Rgba(val r: Int, val g: Int, val b: Int, val a: Int) {
    init {
        require(r in 0..255 && g in 0..255 && b in 0..255 && a in 0..255) { "channel out of range" }
    }

    // {
    //   責務: [toHex: 作品JSONの色文字列にする]
    //   戻り値: [完全透明(0,0,0,0)はnull、不透明は#RRGGBB、他は#RRGGBBAA（大文字）]
    // }
    fun toHex(): String? = when {
        this == TRANSPARENT -> null
        a == 255 -> "#%02X%02X%02X".format(r, g, b)
        else -> "#%02X%02X%02X%02X".format(r, g, b, a)
    }

    companion object {
        // {
        //   責務: [TRANSPARENT: 完全透明色]
        // }
        val TRANSPARENT = Rgba(0, 0, 0, 0)

        // {
        //   責務: [fromHex: 作品JSONの色（nullまたは#RRGGBB/#RRGGBBAA）を復元する]
        //   引数: [text: 色文字列またはnull]
        //   戻り値: [色。形式不正ならProjectFormatException]
        // }
        fun fromHex(text: String?): Rgba {
            if (text == null) return TRANSPARENT
            val ok = (text.length == 7 || text.length == 9) && text[0] == '#' &&
                text.drop(1).all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }
            if (!ok) throw ProjectFormatException("invalid color string")
            fun ch(i: Int) = text.substring(i, i + 2).toInt(16)
            return Rgba(ch(1), ch(3), ch(5), if (text.length == 9) ch(7) else 255)
        }

        private fun div255(v: Int) = ((v shr 8) + v) shr 8

        private fun blend(s: Int, d: Int, sw: Int, dw: Int): Int =
            div255(s * sw + d * dw + (0x80 shl 7)) shr 7

        // {
        //   責務: [over: 上の色を下の色に重ねる（Pillowのalpha_compositeと同じ整数演算）]
        //   引数: [src: 上の色, dst: 下の色]
        //   戻り値: [合成後の色]
        // }
        fun over(src: Rgba, dst: Rgba): Rgba {
            if (src.a == 0) return dst
            val outAlpha255 = src.a * 255 + dst.a * (255 - src.a)
            val sw = (src.a.toLong() * 255 * 255 * 128 / outAlpha255).toInt()
            val dw = 255 * 128 - sw
            return Rgba(
                blend(src.r, dst.r, sw, dw),
                blend(src.g, dst.g, sw, dw),
                blend(src.b, dst.b, sw, dw),
                div255(outAlpha255 + 0x80),
            )
        }
    }
}
