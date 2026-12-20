package dot.editor.embed

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.util.zip.CRC32
import java.util.zip.Deflater
import javax.imageio.ImageIO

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
//   責務: [PngCodec: PNGの書出し（dtEd付き）と、Java標準APIによる画像の読込。Python版・Rust版と同じ規則]
//   補足: [読込はImageIOが扱えるPNG・BMP・JPEG・GIFのみ。WebPは標準APIで読めないため未対応]
// }
object PngCodec {
    private val SIGNATURE = byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)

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
    //   責務: [decode: PNG・BMP・JPEG・GIFをJava標準のImageIOで読み、非乗算のRGBAにする]
    //   引数: [bytes: 画像のバイト列]
    //   戻り値: [画像。寸法が8K上限を超えるときや、読めない形式（WebP等）はIllegalArgumentException]
    // }
    fun decode(bytes: ByteArray): DecodedImage {
        val stream = ImageIO.createImageInputStream(ByteArrayInputStream(bytes))
        val reader = ImageIO.getImageReaders(stream).asSequence().firstOrNull()
            ?: throw IllegalArgumentException("unsupported image format")
        try {
            reader.input = stream
            val w = reader.getWidth(0)
            val h = reader.getHeight(0)
            require(w in 1..PixelCanvas.MAX_DIMENSION && h in 1..PixelCanvas.MAX_DIMENSION &&
                w.toLong() * h <= PixelCanvas.MAX_PIXELS) { "image exceeds size limit" }
            val img = reader.read(0)
            return DecodedImage(w, h, Array(w * h) {
                val v = img.getRGB(it % w, it / w)
                Rgba((v shr 16) and 255, (v shr 8) and 255, v and 255, (v ushr 24) and 255)
            })
        } catch (e: java.io.IOException) {
            throw IllegalArgumentException("image could not be read")
        } finally {
            reader.dispose()
        }
    }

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
