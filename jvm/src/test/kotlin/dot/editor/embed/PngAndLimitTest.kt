package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

// {
//   責務: [PngAndLimitTest: 8K上限、比率プリセット、dtEd付きPNGの書出しと読込を検証する]
// }
class PngAndLimitTest {
    private val red = Rgba(255, 0, 0, 255)

    @Test
    fun limitsAre8k() {
        assertEquals(33_177_600L, PixelCanvas.MAX_PIXELS)
        assertEquals(8192, PixelCanvas.MAX_DIMENSION)
        assertFailsWith<IllegalArgumentException> { PixelCanvas(8193, 1) }
        assertFailsWith<IllegalArgumentException> { PixelCanvas(7681, 4321) }
        PixelCanvas(7680, 4320)
    }

    @Test
    fun presetsFitLimits() {
        assertEquals(5, RatioPreset.ALL.size)
        for (p in RatioPreset.ALL) {
            assertTrue(p.width <= 8192 && p.height <= 8192 && p.pixels <= 33_177_600L, p.name)
        }
        assertEquals(7053, RatioPreset.find("3:2")!!.width)
        assertNull(RatioPreset.find("4:3"))
    }

    @Test
    fun pngRoundTripWithDotArt() {
        val doc = Document(3, 2)
        doc.paint(0, 0, red)
        doc.paint(2, 1, Rgba(0, 0, 255, 128))
        val bytes = PngCodec.exportDotArt(doc, DotArtMeta(scale = 4, author = "Tomiya"))
        val info = assertNotNull(PngCodec.readDotArt(bytes).info)
        assertEquals(4, info.scale)
        assertEquals("Tomiya", info.author)
        assertEquals(3, info.palette.size)
        val img = PngCodec.decode(bytes)
        assertEquals(3, img.width)
        assertEquals(red, img.pixels[0])
        assertEquals(Rgba(0, 0, 255, 128), img.pixels[5])
    }

    @Test
    fun overPaletteLimitDropsDtEd() {
        val big = Array(256 * 257) { Rgba(it % 256, (it / 256) % 256, 0, if (it >= 65536) 7 else 255) }
        val bytes = PngCodec.encodeDotArt(big, 256, 257, DotArtMeta())
        assertNull(PngCodec.readDotArt(bytes).info)
        assertEquals(256, PngCodec.decode(bytes).width)
    }

    @Test
    fun metaRangeChecked() {
        val doc = Document(1, 1)
        assertFailsWith<IllegalArgumentException> { PngCodec.exportDotArt(doc, DotArtMeta(scale = 0)) }
        assertFailsWith<IllegalArgumentException> { PngCodec.exportDotArt(doc, DotArtMeta(scale = 1025)) }
    }

    @Test
    fun decodeRejectsGarbage() {
        assertFailsWith<IllegalArgumentException> { PngCodec.decode(byteArrayOf(1, 2, 3)) }
    }

    @Test
    fun importAsDocumentAndNewFromPreset() {
        val doc = Document(2, 1)
        doc.paint(1, 0, red)
        val imported = PngCodec.toDocument(PngCodec.decode(PngCodec.exportPng(doc)))
        assertEquals(red, imported.activeLayer.canvas.get(1, 0))
        val back = ProjectJson.fromJson(ProjectJson.toJson(imported))
        assertEquals(red, back.activeLayer.canvas.get(1, 0))
        val p = RatioPreset.find("1:1")!!
        assertEquals(5760, Document(p.width, p.height).width)
    }
}
