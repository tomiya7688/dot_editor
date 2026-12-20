package dot.editor.mobile

import dot.editor.embed.PixelCanvas
import java.io.ByteArrayOutputStream
import java.io.DataOutputStream
import java.util.zip.CRC32
import java.util.zip.Deflater

// {
//   責務: [PngWriter: 作品をRGBA8ビットのPNGにする。java.util.zipだけを使い、Androidでも動く]
//   補足: [dtEdチャンクは後続の単位]
// }
object PngWriter {
    // {
    //   責務: [encode: キャンバスをPNGのバイト列にする]
    //   引数: [canvas: 書き出す作品]
    //   戻り値: [PNGのバイト列]
    // }
    fun encode(canvas: PixelCanvas): ByteArray {
        val w = canvas.width
        val h = canvas.height
        val raw = ByteArray((w * 4 + 1) * h)
        var o = 0
        for (y in 0 until h) {
            raw[o++] = 0
            for (x in 0 until w) {
                val c = canvas.get(x, y)
                raw[o++] = c.r.toByte()
                raw[o++] = c.g.toByte()
                raw[o++] = c.b.toByte()
                raw[o++] = c.a.toByte()
            }
        }
        val out = ByteArrayOutputStream()
        out.write(byteArrayOf(0x89.toByte(), 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A))
        val head = ByteArrayOutputStream()
        DataOutputStream(head).apply {
            writeInt(w)
            writeInt(h)
            write(byteArrayOf(8, 6, 0, 0, 0))
        }
        chunk(out, "IHDR", head.toByteArray())
        chunk(out, "IDAT", deflate(raw))
        chunk(out, "IEND", ByteArray(0))
        return out.toByteArray()
    }

    private fun deflate(data: ByteArray): ByteArray {
        val d = Deflater()
        d.setInput(data)
        d.finish()
        val out = ByteArrayOutputStream()
        val buf = ByteArray(8192)
        while (!d.finished()) out.write(buf, 0, d.deflate(buf))
        d.end()
        return out.toByteArray()
    }

    private fun chunk(out: ByteArrayOutputStream, type: String, data: ByteArray) {
        val d = DataOutputStream(out)
        d.writeInt(data.size)
        val t = type.toByteArray(Charsets.US_ASCII)
        d.write(t)
        d.write(data)
        val crc = CRC32()
        crc.update(t)
        crc.update(data)
        d.writeInt(crc.value.toInt())
    }
}
