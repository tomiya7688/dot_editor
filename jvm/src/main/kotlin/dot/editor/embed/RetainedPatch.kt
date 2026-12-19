package dot.editor.embed

// {
//   責務: [PatchSource: 保持パッチの中身。単色（編集で作られた値）か、画素を持つ画像（読込んだ値・切り抜いた値）]
//   補足: [Rust版のFieldPatchの元（solid・raster）に対応する。単色は切り抜いても単色のまま保つ]
// }
internal sealed class PatchSource {
    // {
    //   責務: [Solid: 単色のパッチの中身]
    //   フィールド: [color: 単色]
    // }
    data class Solid(val color: Rgba) : PatchSource()

    // {
    //   責務: [Raster: 画素を持つパッチの中身]
    //   フィールド: [extent: 画素の並びが覆う範囲, width・height: 画素の寸法, pixels: 行優先のARGB（画素ごとに1つ）]
    //   補足: [画素 (i, j) は extent を width×height に等分した区画。extent は切り抜きの後も、その区画に合わせて更新する]
    // }
    class Raster(val extent: Box, val width: Int, val height: Int, val pixels: IntArray) : PatchSource() {
        // {
        //   責務: [equals: 範囲・寸法・画素の内容が同じなら等しいとする]
        // }
        override fun equals(other: Any?): Boolean =
            other is Raster && extent == other.extent && width == other.width && height == other.height &&
                pixels.contentEquals(other.pixels)

        override fun hashCode(): Int = (extent.hashCode() * 31 + width) * 31 + pixels.contentHashCode()
    }
}

// {
//   責務: [FieldPatch: 保持細部の1つの矩形（パッチ）を表す不変値。範囲・格子・色の差分・中身を持つ]
//   フィールド: [
//     clip: 表示範囲（単位正方形内）,
//     gridWidth・gridHeight: 保持している格子の寸法（細部の判定に使う）,
//     offset: 色の差分（RGBA、4つの整数）,
//     source: 中身
//   ]
//   補足: [編集は新しいパッチを作る。Rust版のFieldPatchに対応する]
// }
internal class FieldPatch(
    val clip: Box,
    val gridWidth: Long,
    val gridHeight: Long,
    val offset: List<Long>,
    val source: PatchSource,
) {
    // {
    //   責務: [storedPixels: このパッチが保持している画素数（予算の計算に使う）]
    //   戻り値: [単色は1、画像は幅×高さ]
    // }
    val storedPixels: Long
        get() = when (val s = source) {
            is PatchSource.Solid -> 1L
            is PatchSource.Raster -> s.width.toLong() * s.height
        }

    // {
    //   責務: [cropped: 表示範囲を指定の範囲に切り詰めた新しいパッチを作る（Rust版のcroppedと同じ）]
    //   処理: [
    //     1: 単色なら範囲だけ差し替える
    //     2: 画像なら範囲を画素の境界へ外向きに丸め、その区画の画素だけを複製する
    //     3: 元の範囲と寸法が変わらなければ画素を共有する
    //   ]
    //   引数: [bounds: 切り詰める範囲（この表示範囲に含まれる）]
    //   戻り値: [切り詰めた新しいパッチ]
    //   エラー: [範囲が画像の外なら IllegalStateException（内部の不整合）]
    // }
    fun cropped(bounds: Box): FieldPatch {
        val src = source
        if (src !is PatchSource.Raster) return FieldPatch(bounds, gridWidth, gridHeight, offset, src)
        val x0 = bounds.l.relFloor(src.extent.l, src.extent.r, src.width.toLong())
        val y0 = bounds.t.relFloor(src.extent.t, src.extent.b, src.height.toLong())
        val x1 = bounds.r.relCeil(src.extent.l, src.extent.r, src.width.toLong())
        val y1 = bounds.b.relCeil(src.extent.t, src.extent.b, src.height.toLong())
        check(x0 >= 0 && y0 >= 0 && x1 <= src.width && y1 <= src.height) { "保持細部の切り抜きが画像の外です（内部エラー）" }
        if (x0 == 0L && y0 == 0L && x1 == src.width.toLong() && y1 == src.height.toLong()) {
            return FieldPatch(bounds, gridWidth, gridHeight, offset, src)
        }
        val w = (x1 - x0).toInt()
        val h = (y1 - y0).toInt()
        val pixels = IntArray(w * h)
        for (j in 0 until h) {
            System.arraycopy(src.pixels, (y0.toInt() + j) * src.width + x0.toInt(), pixels, j * w, w)
        }
        val extent = Box(
            Frac.interpolate(src.extent.l, src.extent.r, x0, src.width.toLong()),
            Frac.interpolate(src.extent.t, src.extent.b, y0, src.height.toLong()),
            Frac.interpolate(src.extent.l, src.extent.r, x1, src.width.toLong()),
            Frac.interpolate(src.extent.t, src.extent.b, y1, src.height.toLong()),
        )
        return FieldPatch(bounds, gridWidth, gridHeight, offset, PatchSource.Raster(extent, w, h, pixels))
    }

    // {
    //   責務: [toJson: 保存形式の retained_field の要素にする]
    //   処理: [
    //     1: 単色なら範囲を表示範囲とし、寸法 [1,1]・色1つの画素にする
    //     2: 画像なら元画像の範囲・寸法・画素（行優先）を書く
    //   ]
    //   戻り値: [clip・extent・resolution・pixels・offset を持つMap（この順）]
    //   エラー: [分数が保存できない場合はRetainedBudgetExceededException]
    // }
    fun toJson(): Map<String, Any?> {
        val extent: Box
        val resolution: List<Long>
        val rows: List<List<String?>>
        when (val s = source) {
            is PatchSource.Solid -> {
                extent = clip
                resolution = listOf(1L, 1L)
                rows = listOf(listOf(s.color.toHex()))
            }
            is PatchSource.Raster -> {
                extent = s.extent
                resolution = listOf(s.width.toLong(), s.height.toLong())
                rows = (0 until s.height).map { j ->
                    (0 until s.width).map { i -> unpackArgb(s.pixels[j * s.width + i]).toHex() }
                }
            }
        }
        return linkedMapOf(
            "clip" to clip.toJson(),
            "extent" to extent.toJson(),
            "resolution" to resolution,
            "pixels" to rows,
            "offset" to offset,
        )
    }

    // {
    //   責務: [equals: 範囲・格子・差分・中身が同じなら等しいとする（履歴で変更有無を判定するため）]
    // }
    override fun equals(other: Any?): Boolean =
        other is FieldPatch && clip == other.clip && gridWidth == other.gridWidth &&
            gridHeight == other.gridHeight && offset == other.offset && source == other.source

    override fun hashCode(): Int =
        ((clip.hashCode() * 31 + gridWidth.hashCode()) * 31 + gridHeight.hashCode()) * 31 +
            offset.hashCode() * 31 + source.hashCode()

    companion object {
        private const val MAX_OFFSET = 1_000_000L
        private const val MAX_DENOMINATOR = 1L shl 30

        // {
        //   責務: [solid: 単色のパッチを作る（セルの編集で使う）]
        //   引数: [clip: 表示範囲, gridWidth・gridHeight: 格子の寸法, color: 単色]
        //   戻り値: [差分が0の単色パッチ]
        // }
        fun solid(clip: Box, gridWidth: Long, gridHeight: Long, color: Rgba): FieldPatch =
            FieldPatch(clip, gridWidth, gridHeight, listOf(0L, 0L, 0L, 0L), PatchSource.Solid(color))

        // {
        //   責務: [fullRaster: 単位正方形全体を覆う画像のパッチを作る（新規作品・解像度の破棄で使う）]
        //   引数: [width: 画素の幅, height: 画素の高さ, pixels: 行優先のARGB（この中では複製して持つ）]
        //   戻り値: [格子が画像の寸法に一致する全域のパッチ]
        // }
        fun fullRaster(width: Int, height: Int, pixels: IntArray): FieldPatch = FieldPatch(
            Box.full(), width.toLong(), height.toLong(), listOf(0L, 0L, 0L, 0L),
            PatchSource.Raster(Box.full(), width, height, pixels.copyOf()),
        )

        // {
        //   責務: [parse: 保存形式のretained_fieldの要素を検査して、パッチを作る]
        //   処理: [
        //     1: clip・extent の分数を検査し、clip が extent に含まれることを確かめる
        //     2: resolution と pixels の寸法・色を検査する
        //     3: 格子の寸法を、extent と画素の寸法から求める
        //     4: 色の差分（±1,000,000 の整数4つ）を検査する
        //   ]
        //   引数: [entry: 保存形式の1要素]
        //   戻り値: [検査済みのパッチ。不正なら ProjectFormatException]
        // }
        fun parse(entry: Map<*, *>): FieldPatch {
            val clip = bounds(entry["clip"], "retained_field patch needs a clip")
            val extent = bounds(entry["extent"], "retained_field patch needs an extent")
            if (!clip.isPositive() || !extent.isPositive() || !clip.inside(extent)) {
                invalid("patch clip must be inside its extent")
            }
            val res = entry["resolution"] as? List<*> ?: invalid("retained_field patch needs a resolution")
            val w = res.getOrNull(0) as? Long
            val h = res.getOrNull(1) as? Long
            if (res.size != 2 || w == null || h == null || w !in 1..MAX_STORED_PIXELS || h !in 1..MAX_STORED_PIXELS ||
                w * h > MAX_STORED_PIXELS
            ) invalid("invalid retained_field resolution")
            val rows = entry["pixels"] as? List<*> ?: invalid("retained_field patch needs pixels")
            if (rows.size.toLong() != h) invalid("retained_field pixels must match its resolution")
            val pixels = IntArray((w * h).toInt())
            rows.forEachIndexed { j, row ->
                val cells = row as? List<*> ?: invalid("retained_field pixels row must be an array")
                if (cells.size.toLong() != w) invalid("retained_field pixels must match its resolution")
                cells.forEachIndexed { i, cell ->
                    if (cell != null && cell !is String) invalid("invalid retained_field color")
                    pixels[j * w.toInt() + i] = packArgb(Rgba.fromHex(cell as String?))
                }
            }
            val offset = entry["offset"] as? List<*> ?: invalid("offset must contain four integers")
            if (offset.size != 4) invalid("offset must contain four integers")
            val offsets = offset.map { v ->
                (v as? Long)?.takeIf { it in -MAX_OFFSET..MAX_OFFSET } ?: invalid("invalid retained color offset")
            }
            return FieldPatch(
                clip,
                Frac.density(extent.l, extent.r, w),
                Frac.density(extent.t, extent.b, h),
                offsets,
                PatchSource.Raster(extent, w.toInt(), h.toInt(), pixels),
            )
        }

        // {
        //   責務: [bounds: 保存形式の [左, 上, 右, 下] の分数を読む]
        //   引数: [value: 読む値, missing: 形が不正な時のエラー文]
        //   戻り値: [分数の矩形]
        //   エラー: [形が不正なら ProjectFormatException]
        // }
        private fun bounds(value: Any?, missing: String): Box {
            val list = value as? List<*> ?: invalid(missing)
            if (list.size != 4) invalid(missing)
            val f = list.map { fraction(it) }
            return Box(f[0], f[1], f[2], f[3])
        }

        // {
        //   責務: [fraction: 保存形式の [分子, 分母] を検査して分数にする]
        //   引数: [value: 読む値]
        //   戻り値: [既約の分数（0≤分子≤分母、分母は 2^30 以下）]
        //   エラー: [形が不正なら ProjectFormatException]
        // }
        private fun fraction(value: Any?): Frac {
            val p = value as? List<*> ?: invalid("retained coordinate must be a fraction")
            val n = p.getOrNull(0) as? Long
            val d = p.getOrNull(1) as? Long
            if (p.size != 2 || n == null || d == null || d <= 0 || n < 0 || n > d || d > MAX_DENOMINATOR) {
                invalid("retained coordinate must be a fraction")
            }
            return Frac.of(n, d)
        }

        private fun invalid(message: String): Nothing = throw ProjectFormatException(message)
    }
}

// {
//   責務: [packArgb: 色をARGBの整数にする（画素配列の内部形式）]
//   引数: [c: 色]
//   戻り値: [ARGBの整数]
// }
internal fun packArgb(c: Rgba): Int = (c.a shl 24) or (c.r shl 16) or (c.g shl 8) or c.b

// {
//   責務: [unpackArgb: ARGBの整数を色にする]
//   引数: [v: ARGBの整数]
//   戻り値: [色]
// }
internal fun unpackArgb(v: Int): Rgba = Rgba((v shr 16) and 255, (v shr 8) and 255, v and 255, (v ushr 24) and 255)

// {
//   責務: [MAX_STORED_PIXELS: 保持細部が保存できる画素数の上限（Rust版と同じ）]
// }
internal const val MAX_STORED_PIXELS = 33_177_600L
