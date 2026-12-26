package dot.editor.embed

import java.io.ByteArrayOutputStream
import java.util.zip.CRC32
import java.util.zip.DataFormatException
import java.util.zip.Deflater
import java.util.zip.Inflater
import kotlin.math.pow
import kotlin.math.roundToInt

// {
//   責務: [DotArtMeta: dtEdに書く、ドット1つの大きさと作者表記]
//   フィールド: [scale: 1..1024（既定1）, author: UTF-8で256バイト以下。nullなら省く]
// }
data class DotArtMeta(val scale: Int = 1, val author: String? = null) {
    companion object {
        const val MAX_SCALE = 1024
        const val MAX_AUTHOR_BYTES = 256
        const val MAX_PALETTE = 65536
    }
}

// {
//   責務: [DotArtInfo: 読んだdtEdの中身]
//   フィールド: [formatVersion: 形式の版, scale: 拡大率, palette: 色の一覧, author: 作者表記]
// }
class DotArtInfo(val formatVersion: Long, val scale: Int, val palette: List<Rgba>, val author: String?)

// {
//   責務: [DotArtFile: PNGの寸法とdtEd（無ければnull）]
// }
class DotArtFile(val width: Int, val height: Int, val info: DotArtInfo?)

// {
//   責務: [DecodedImage: 読み込んだ画像。pixelsは行優先]
// }
class DecodedImage(val width: Int, val height: Int, val pixels: Array<Rgba>)

// {
//   責務: [PngHeader: 復号に使うIHDRの内容]
//   フィールド: [width/height: 寸法, depth: ビット深度, type: 色の種類, interlaced: Adam7かどうか]
// }
private class PngHeader(val width: Int, val height: Int, val depth: Int, val type: Int, val interlaced: Boolean)

// {
//   責務: [PngCodec: PNGの書出し（dtEd付き）と読込。Python版・Rust版と同じ規則]
//   補足: [Androidでも動くようjava.util.zipだけを使う。読込はPNGのみ（BMP・JPEG・GIF・WebPは未対応）]
// }
object PngCodec {
    private val SIGNATURE = byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)
    private const val BROKEN = "image could not be read"

    // Adam7の各走査の開始x・開始y・間隔x・間隔y
    private val ADAM7 = listOf(
        intArrayOf(0, 0, 8, 8), intArrayOf(4, 0, 8, 8), intArrayOf(0, 4, 4, 8), intArrayOf(2, 0, 4, 4),
        intArrayOf(0, 2, 2, 4), intArrayOf(1, 0, 2, 2), intArrayOf(0, 1, 1, 2),
    )

    // {
    //   責務: [countColors: 異なる色の数を数える]
    // }
    fun countColors(pixels: Array<Rgba>): Int = pixels.toHashSet().size

    private fun flat(doc: Document): Array<Rgba> {
        val c = doc.composite()
        return Array(doc.width * doc.height) { c.get(it % doc.width, it / doc.width) }
    }

    // {
    //   責務: [exportPng: 表示中レイヤーを合成した通常のPNGを作る]
    //   戻り値: [PNGのバイト列]
    // }
    fun exportPng(doc: Document): ByteArray = encode(flat(doc), doc.width, doc.height, null)

    // {
    //   責務: [exportDotArt: 合成してdtEd付きPNGを作る。色数が65536を超えるときはdtEdなし]
    //   引数: [doc: 作品, meta: 大きさと作者表記]
    //   エラー: [metaが範囲外ならIllegalArgumentException]
    // }
    fun exportDotArt(doc: Document, meta: DotArtMeta = DotArtMeta()): ByteArray =
        encodeDotArt(flat(doc), doc.width, doc.height, meta)

    // {
    //   責務: [encodeDotArt: 画素列からdtEd付きPNGを作る。色数超過ならdtEdを付けない]
    //   引数: [pixels: 行優先の画素列, width/height: 寸法, meta: 大きさと作者表記]
    //   戻り値: [PNGのバイト列]
    //   エラー: [metaの範囲外・寸法の不一致はIllegalArgumentException]
    // }
    fun encodeDotArt(pixels: Array<Rgba>, width: Int, height: Int, meta: DotArtMeta): ByteArray {
        require(width in 1..PixelCanvas.MAX_DIMENSION && height in 1..PixelCanvas.MAX_DIMENSION &&
            width.toLong() * height <= PixelCanvas.MAX_PIXELS) { "resolution dimensions are outside the limit" }
        require(meta.scale in 1..DotArtMeta.MAX_SCALE) { "invalid scale" }
        require(meta.author == null || meta.author.toByteArray().size <= DotArtMeta.MAX_AUTHOR_BYTES) { "invalid author" }
        val palette = pixels.toHashSet().sortedWith(compareBy({ it.r }, { it.g }, { it.b }, { it.a }))
        if (palette.size > DotArtMeta.MAX_PALETTE) return encode(pixels, width, height, null)
        val sb = StringBuilder("{")
        if (meta.author != null) sb.append("\"author\":").append(Json.stringify(meta.author)).append(',')
        sb.append("\"format_version\":1,\"height\":").append(height).append(",\"palette\":[")
        palette.forEachIndexed { i, c ->
            if (i > 0) sb.append(',')
            sb.append('[').append(c.r).append(',').append(c.g).append(',').append(c.b).append(',').append(c.a).append(']')
        }
        sb.append("],\"scale\":").append(meta.scale).append(",\"width\":").append(width).append('}')
        return encode(pixels, width, height, sb.toString().toByteArray())
    }

    // {
    //   責務: [encode: RGBA8のPNGを作り、IHDRの直後にdtEdを1つ置く（bodyがnullなら置かない）]
    //   引数: [pixels: 行優先の画素列, width/height: 寸法, dtEd: dtEdの本体]
    //   エラー: [画素数が寸法と合わなければIllegalArgumentException]
    // }
    fun encode(pixels: Array<Rgba>, width: Int, height: Int, dtEd: ByteArray?): ByteArray {
        require(width > 0 && height > 0 && pixels.size.toLong() == width.toLong() * height) { "pixel count does not match size" }
        val raw = ByteArray((width * 4 + 1) * height)
        var p = 0
        for (y in 0 until height) {
            raw[p++] = 0
            for (x in 0 until width) {
                val c = pixels[y * width + x]
                raw[p++] = c.r.toByte(); raw[p++] = c.g.toByte(); raw[p++] = c.b.toByte(); raw[p++] = c.a.toByte()
            }
        }
        val deflater = Deflater()
        deflater.setInput(raw)
        deflater.finish()
        val z = ByteArrayOutputStream()
        val buf = ByteArray(65536)
        while (!deflater.finished()) z.write(buf, 0, deflater.deflate(buf))
        deflater.end()
        val out = ByteArrayOutputStream()
        out.write(SIGNATURE)
        val ihdr = ByteArray(13)
        putInt(ihdr, 0, width); putInt(ihdr, 4, height); ihdr[8] = 8; ihdr[9] = 6
        chunk(out, "IHDR", ihdr)
        if (dtEd != null) chunk(out, "dtEd", dtEd)
        chunk(out, "IDAT", z.toByteArray())
        chunk(out, "IEND", ByteArray(0))
        return out.toByteArray()
    }

    private fun putInt(b: ByteArray, at: Int, v: Int) {
        for (i in 0..3) b[at + i] = (v ushr (24 - 8 * i)).toByte()
    }

    private fun chunk(out: ByteArrayOutputStream, type: String, body: ByteArray) {
        val len = ByteArray(4)
        putInt(len, 0, body.size)
        out.write(len)
        val t = type.toByteArray(Charsets.US_ASCII)
        out.write(t)
        out.write(body)
        val crc = CRC32()
        crc.update(t)
        crc.update(body)
        putInt(len, 0, crc.value.toInt())
        out.write(len)
    }

    private fun beInt(b: ByteArray, at: Int): Long =
        (0..3).fold(0L) { acc, i -> (acc shl 8) or (b[at + i].toLong() and 0xFF) }

    // {
    //   責務: [readDotArt: PNGのチャンクを検査し、寸法とdtEdを返す（画素は復号しない）]
    //   処理: [署名・長さ・CRC・並び（IHDR先頭、IEND最後）を検査し、dtEdがあればJSONの各項目を検査する]
    //   戻り値: [寸法とdtEd。dtEdが無ければinfoはnull]
    //   エラー: [壊れた入力はIllegalArgumentException]
    // }
    fun readDotArt(bytes: ByteArray): DotArtFile {
        require(bytes.size >= 8 && (0..7).all { bytes[it] == SIGNATURE[it] }) { "not_png" }
        var pos = 8
        var header: ByteArray? = null
        var dot: ByteArray? = null
        var idat = false
        var ended = false
        while (pos < bytes.size) {
            require(!ended && pos + 12 <= bytes.size) { "corrupt" }
            val len = beInt(bytes, pos)
            val end = pos + 8L + len
            require(len <= Int.MAX_VALUE && end + 4 <= bytes.size) { "corrupt" }
            val crc = CRC32()
            crc.update(bytes, pos + 4, 4 + len.toInt())
            require(crc.value == beInt(bytes, end.toInt())) { "corrupt" }
            val kind = String(bytes, pos + 4, 4, Charsets.ISO_8859_1)
            val data = bytes.copyOfRange(pos + 8, end.toInt())
            require(header != null || kind == "IHDR") { "corrupt" }
            when (kind) {
                "IHDR" -> { require(header == null) { "corrupt" }; require(data.size == 13) { "invalid_header" }; header = data }
                "IDAT" -> idat = true
                "IEND" -> ended = true
                "dtEd" -> { require(dot == null) { "corrupt" }; dot = data }
            }
            pos = end.toInt() + 4
        }
        require(header != null && ended && idat) { "corrupt" }
        val w = beInt(header, 0)
        val h = beInt(header, 4)
        require(w in 1..Int.MAX_VALUE && h in 1..Int.MAX_VALUE) { "invalid_header" }
        if (dot == null) return DotArtFile(w.toInt(), h.toInt(), null)
        require(header[8].toInt() == 8 && header[9].toInt() == 6 && header[10].toInt() == 0 &&
            header[11].toInt() == 0 && header[12].toInt() == 0) { "invalid_header" }
        return DotArtFile(w.toInt(), h.toInt(), parseInfo(dot, w.toInt(), h.toInt()))
    }

    private fun parseInfo(data: ByteArray, width: Int, height: Int): DotArtInfo {
        require(data.size <= 2 * 1024 * 1024) { "invalid_field: size" }
        val obj = try {
            val text = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(data)).toString()
            Json.parse(text) as? Map<*, *>
        } catch (e: Exception) {
            null
        } ?: throw IllegalArgumentException("invalid_json")
        fun int(name: String): Long = (obj[name] as? Long)?.takeIf { it >= 0 } ?: throw IllegalArgumentException("invalid_field: $name")
        val version = int("format_version")
        require(version == 1L) { "unknown_version: $version" }
        require(int("width") == width.toLong() && int("height") == height.toLong()) { "resolution_mismatch" }
        require(width <= PixelCanvas.MAX_DIMENSION && height <= PixelCanvas.MAX_DIMENSION &&
            width.toLong() * height <= PixelCanvas.MAX_PIXELS) { "invalid_field: width" }
        val scale = int("scale")
        require(scale in 1..DotArtMeta.MAX_SCALE) { "invalid_field: scale" }
        val entries = obj["palette"] as? List<*>
        require(entries != null && entries.size <= DotArtMeta.MAX_PALETTE && entries.size <= width.toLong() * height) { "invalid_field: palette" }
        val palette = entries.map { e ->
            val parts = e as? List<*>
            require(parts != null && parts.size == 4 && parts.all { it is Long && it in 0..255 }) { "invalid_field: palette" }
            Rgba((parts[0] as Long).toInt(), (parts[1] as Long).toInt(), (parts[2] as Long).toInt(), (parts[3] as Long).toInt())
        }
        val author = obj["author"]
        require(author == null || (author is String && author.toByteArray().size <= DotArtMeta.MAX_AUTHOR_BYTES)) { "invalid_field: author" }
        return DotArtInfo(version, scale.toInt(), palette, author as String?)
    }

    // {
    //   責務: [decode: PNGを読み、非乗算のRGBAにする]
    //   処理: [色の種類0・2・3・4・6、深度1〜16、tRNS、Adam7に対応する。CRCは検査しない。
    //         以前のImageIOによる読込と同じ画素になるよう、グレースケール（PNGの深度8以上、またはtRNS付き）は
    //         線形の値としてsRGBへ変換し、16ビットは四捨五入で8ビットにする]
    //   引数: [bytes: PNGのバイト列]
    //   戻り値: [画像。寸法が8K上限を超えるときや、PNGでない・壊れた入力はIllegalArgumentException]
    // }
    fun decode(bytes: ByteArray): DecodedImage {
        require(bytes.size >= 8 && (0..7).all { bytes[it] == SIGNATURE[it] }) { "unsupported image format" }
        var header: PngHeader? = null
        var palette: ByteArray? = null
        var trns: ByteArray? = null
        val idat = ArrayList<Pair<Int, Int>>()
        var pos = 8
        while (pos + 8 <= bytes.size) {
            val len = beInt(bytes, pos)
            val kind = String(bytes, pos + 4, 4, Charsets.ISO_8859_1)
            val start = pos + 8
            if (kind == "IEND") break
            require(len <= bytes.size - start) { BROKEN }
            val n = len.toInt()
            require(header != null || kind == "IHDR") { BROKEN }
            when (kind) {
                "IHDR" -> { require(header == null && n == 13) { BROKEN }; header = parseHeader(bytes, start) }
                "PLTE" -> palette = bytes.copyOfRange(start, start + n)
                "tRNS" -> trns = bytes.copyOfRange(start, start + n)
                "IDAT" -> idat.add(start to n)
            }
            pos = start + n + 4
        }
        val head = header ?: throw IllegalArgumentException(BROKEN)
        require(idat.isNotEmpty()) { BROKEN }
        return DecodedImage(head.width, head.height, readPixels(bytes, idat, head, palette, trns))
    }

    // {
    //   責務: [parseHeader: IHDRを検査して寸法と形式を返す]
    //   引数: [b: PNGのバイト列, at: IHDR本体の開始位置]
    //   戻り値: [寸法・深度・色の種類・インターレースの有無]
    // }
    private fun parseHeader(b: ByteArray, at: Int): PngHeader {
        val w = beInt(b, at)
        val h = beInt(b, at + 4)
        require(w >= 1 && h >= 1) { BROKEN }
        require(w <= PixelCanvas.MAX_DIMENSION && h <= PixelCanvas.MAX_DIMENSION &&
            w * h <= PixelCanvas.MAX_PIXELS) { "image exceeds size limit" }
        val depth = b[at + 8].toInt()
        val type = b[at + 9].toInt()
        val allowed = when (type) {
            0 -> listOf(1, 2, 4, 8, 16)
            3 -> listOf(1, 2, 4, 8)
            2, 4, 6 -> listOf(8, 16)
            else -> emptyList()
        }
        require(depth in allowed && b[at + 10].toInt() == 0 && b[at + 11].toInt() == 0 && b[at + 12].toInt() in 0..1) { BROKEN }
        return PngHeader(w.toInt(), h.toInt(), depth, type, b[at + 12].toInt() == 1)
    }

    // {
    //   責務: [readPixels: IDATを展開し、行のフィルタを戻して画素列にする]
    //   処理: [Adam7なら7回の走査に分けて配置する]
    //   引数: [bytes: PNGのバイト列, idat: IDAT本体の（開始位置, 長さ）, head: IHDR, palette: PLTE, trns: tRNS]
    //   戻り値: [行優先の画素列]
    //   エラー: [データ不足・不正なフィルタ・パレット欠落はIllegalArgumentException]
    // }
    private fun readPixels(
        bytes: ByteArray, idat: List<Pair<Int, Int>>, head: PngHeader, palette: ByteArray?, trns: ByteArray?,
    ): Array<Rgba> {
        val channels = when (head.type) { 2 -> 3; 4 -> 2; 6 -> 4; else -> 1 }
        val toPixel = converter(head, palette, trns)
        val pixels = Array(head.width * head.height) { Rgba.TRANSPARENT }
        val passes = if (head.interlaced) ADAM7 else listOf(intArrayOf(0, 0, 1, 1))
        val inflater = Inflater()
        var next = 0

        // {
        //   責務: [fill: 展開した内容で配列を埋める。入力が足りなければ次のIDATを渡す]
        //   引数: [target: 埋める配列]
        // }
        fun fill(target: ByteArray) {
            var done = 0
            while (done < target.size) {
                val got = inflater.inflate(target, done, target.size - done)
                done += got
                if (got == 0) {
                    require(inflater.needsInput() && next < idat.size) { BROKEN }
                    val (start, len) = idat[next++]
                    inflater.setInput(bytes, start, len)
                }
            }
        }

        try {
            val bpp = maxOf(1, channels * head.depth / 8)
            val samples = IntArray(channels)
            val filter = ByteArray(1)
            for ((x0, y0, dx, dy) in passes) {
                val w = (head.width - x0 + dx - 1) / dx
                val h = (head.height - y0 + dy - 1) / dy
                if (w <= 0 || h <= 0) continue
                val rowSize = (w * channels * head.depth + 7) / 8
                var row = ByteArray(rowSize)
                var prior = ByteArray(rowSize)
                for (y in 0 until h) {
                    fill(filter)
                    fill(row)
                    unfilter(filter[0].toInt(), row, prior, bpp)
                    for (x in 0 until w) {
                        for (c in 0 until channels) samples[c] = sample(row, x * channels + c, head.depth)
                        pixels[(y0 + y * dy) * head.width + x0 + x * dx] = toPixel(samples)
                    }
                    row = prior.also { prior = row }
                }
            }
        } catch (e: DataFormatException) {
            throw IllegalArgumentException(BROKEN)
        } finally {
            inflater.end()
        }
        return pixels
    }

    // {
    //   責務: [unfilter: 1行のPNGフィルタを戻す（配列を書き換える）]
    //   引数: [filter: 0..4, row: 対象の行, prior: 復元済みの前の行, bpp: 1画素のバイト数（最小1）]
    //   エラー: [フィルタが0..4以外ならIllegalArgumentException]
    // }
    private fun unfilter(filter: Int, row: ByteArray, prior: ByteArray, bpp: Int) {
        require(filter in 0..4) { BROKEN }
        if (filter == 0) return
        for (i in row.indices) {
            val a = if (i >= bpp) row[i - bpp].toInt() and 255 else 0
            val b = prior[i].toInt() and 255
            val c = if (i >= bpp) prior[i - bpp].toInt() and 255 else 0
            val add = when (filter) {
                1 -> a
                2 -> b
                3 -> (a + b) / 2
                else -> {
                    val pa = kotlin.math.abs(b - c)
                    val pb = kotlin.math.abs(a - c)
                    val pc = kotlin.math.abs(a + b - 2 * c)
                    if (pa <= pb && pa <= pc) a else if (pb <= pc) b else c
                }
            }
            row[i] = (row[i] + add).toByte()
        }
    }

    // {
    //   責務: [sample: 行からindex番目の値を取り出す]
    //   引数: [row: 復元済みの行, index: 値の番号, depth: 1・2・4・8・16]
    //   戻り値: [拡大していない値]
    // }
    private fun sample(row: ByteArray, index: Int, depth: Int): Int = when (depth) {
        8 -> row[index].toInt() and 255
        16 -> ((row[2 * index].toInt() and 255) shl 8) or (row[2 * index + 1].toInt() and 255)
        else -> {
            val bit = index * depth
            (row[bit / 8].toInt() shr (8 - depth - bit % 8)) and ((1 shl depth) - 1)
        }
    }

    // {
    //   責務: [converter: 1画素ぶんの値をRGBAにする関数を作る]
    //   引数: [head: IHDR, palette: PLTE, trns: tRNS]
    //   戻り値: [値の配列を受けて色を返す関数]
    //   エラー: [パレット形式でPLTEが無ければIllegalArgumentException]
    // }
    private fun converter(head: PngHeader, palette: ByteArray?, trns: ByteArray?): (IntArray) -> Rgba {
        val depth = head.depth
        // 8ビットへ直す（16ビットは四捨五入）
        fun narrow(v: Int): Int = if (depth == 16) (v + 128) / 257 else v
        // tRNSの透明色（16ビットの値の並び）
        fun key(i: Int): Int = ((trns!![2 * i].toInt() and 255) shl 8) or (trns[2 * i + 1].toInt() and 255)
        return when (head.type) {
            0 -> {
                val max = (1 shl depth) - 1
                // 深度8未満でtRNSが無い場合だけは、ガンマ変換せず等間隔に広げる（ImageIOと同じ）
                val linear = depth >= 8 || trns != null
                val table = IntArray(max + 1) { if (linear) toSrgb(it.toDouble() / max) else it * 255 / max }
                val transparent = if (trns != null && trns.size >= 2) key(0) else -1
                // 深度8未満の透明色は、ImageIOと同じく8ビットへ広げた値と比べる
                ({ s -> val v = table[s[0]]
                    val compared = if (depth < 8) s[0] * 255 / max else s[0]
                    Rgba(v, v, v, if (compared == transparent) 0 else 255) })
            }
            4 -> {
                val max = (1 shl depth) - 1
                val table = IntArray(max + 1) { toSrgb(it.toDouble() / max) }
                ({ s -> val v = table[s[0]]; Rgba(v, v, v, narrow(s[1])) })
            }
            2 -> {
                val transparent = if (trns != null && trns.size >= 6) IntArray(3) { key(it) } else null
                ({ s ->
                    val clear = transparent != null && s[0] == transparent[0] && s[1] == transparent[1] && s[2] == transparent[2]
                    Rgba(narrow(s[0]), narrow(s[1]), narrow(s[2]), if (clear) 0 else 255) })
            }
            3 -> {
                require(palette != null && palette.size >= 3) { BROKEN }
                val colors = Array(palette.size / 3) { i ->
                    Rgba(palette[3 * i].toInt() and 255, palette[3 * i + 1].toInt() and 255, palette[3 * i + 2].toInt() and 255,
                        if (trns != null && i < trns.size) trns[i].toInt() and 255 else 255)
                }
                // 範囲外の番号は最後の色にする
                ({ s -> colors[minOf(s[0], colors.size - 1)] })
            }
            else -> ({ s -> Rgba(narrow(s[0]), narrow(s[1]), narrow(s[2]), narrow(s[3])) })
        }
    }

    // {
    //   責務: [toSrgb: 線形の明るさをsRGBの8ビット値にする]
    //   引数: [x: 0.0..1.0]
    //   戻り値: [0..255]
    // }
    private fun toSrgb(x: Double): Int =
        ((if (x <= 0.0031308) 12.92 * x else 1.055 * x.pow(1 / 2.4) - 0.055) * 255).roundToInt()

    // {
    //   責務: [toDocument: 読み込んだ画像を1レイヤーの作品にする]
    //   戻り値: [履歴のない作品]
    // }
    fun toDocument(image: DecodedImage): Document {
        val doc = Document(image.width, image.height)
        val canvas = doc.activeLayer.canvas
        for (y in 0 until image.height) for (x in 0 until image.width) {
            val c = image.pixels[y * image.width + x]
            if (c != Rgba.TRANSPARENT) canvas.loadPixel(x, y, c)
        }
        // 画素を直接設定したので、保持細部を画素から作り直す
        canvas.retained = Retained.fromRaster(image.width, image.height, canvas.rawPixels())
        return doc
    }
}
