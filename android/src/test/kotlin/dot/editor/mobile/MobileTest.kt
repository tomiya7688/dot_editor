package dot.editor.mobile

import dot.editor.embed.PixelCanvas
import dot.editor.embed.Rgba
import java.io.ByteArrayInputStream
import javax.imageio.ImageIO
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue

// {
//   責務: [MobileTest: 座標変換・ストローク・PNG書き出しの振る舞いを確かめる]
// }
class MobileTest {
    private val red = Rgba(255, 0, 0, 255)

    @Test
    fun viewportMapsScreenToPixel() {
        val v = Viewport(scale = 10f, originX = 5f, originY = 5f)
        assertEquals(0 to 0, v.toPixel(5f, 5f, 4, 4))
        assertEquals(3 to 3, v.toPixel(44f, 44f, 4, 4))
        assertNull(v.toPixel(45f, 10f, 4, 4))
        assertNull(v.toPixel(0f, 0f, 4, 4))
    }

    @Test
    fun fitScaleIsLargestInteger() {
        assertEquals(6f, Viewport.fit(100, 100, 16, 16).scale)
        assertEquals(1f, Viewport.fit(10, 10, 16, 16).scale)
    }

    @Test
    fun dragInterpolatesWithoutGaps() {
        val c = PixelCanvas(8, 8)
        val s = StrokeTracker(c, Viewport(1f, 0f, 0f))
        s.down(0, 0.5f, 0.5f, red)
        s.move(0, 7.5f, 3.5f)
        s.up(0)
        assertEquals(red, c.get(0, 0))
        assertEquals(red, c.get(7, 3))
        for (x in 0..7) assertTrue((0..3).any { c.get(x, it) == red }, "gap at $x")
    }

    @Test
    fun strokeIsOneUndoStep() {
        val c = PixelCanvas(8, 8)
        val s = StrokeTracker(c, Viewport(1f, 0f, 0f))
        s.down(0, 0.5f, 0.5f, red)
        s.move(0, 5.5f, 0.5f)
        s.up(0)
        assertTrue(s.undoStroke())
        assertEquals(Rgba.TRANSPARENT, c.get(3, 0))
        assertEquals(Rgba.TRANSPARENT, c.get(0, 0))
        assertFalse(c.canUndo)
        assertFalse(s.undoStroke())
    }

    @Test
    fun secondFingerStopsDrawingButKeepsLine() {
        val c = PixelCanvas(8, 8)
        val s = StrokeTracker(c, Viewport(1f, 0f, 0f))
        s.down(0, 0.5f, 0.5f, red)
        s.move(0, 2.5f, 0.5f)
        s.down(1, 6.5f, 6.5f, red)
        s.move(0, 5.5f, 0.5f)
        assertEquals(red, c.get(2, 0))
        assertEquals(Rgba.TRANSPARENT, c.get(5, 0))
        assertEquals(Rgba.TRANSPARENT, c.get(6, 6))
    }

    @Test
    fun outOfRangeIsIgnored() {
        val c = PixelCanvas(4, 4)
        val s = StrokeTracker(c, Viewport(1f, 0f, 0f))
        s.down(0, -5f, -5f, red)
        s.move(0, 100f, 100f)
        s.up(0)
        assertFalse(c.canUndo)
    }

    @Test
    fun eraserClearsPixel() {
        val c = PixelCanvas(4, 4)
        c.paint(1, 1, red)
        val s = StrokeTracker(c, Viewport(1f, 0f, 0f))
        s.down(0, 1.5f, 1.5f, Rgba.TRANSPARENT)
        s.up(0)
        assertEquals(Rgba.TRANSPARENT, c.get(1, 1))
    }

    @Test
    fun pngRoundTrips() {
        val c = PixelCanvas(3, 2)
        c.paint(0, 0, red)
        c.paint(2, 1, Rgba(0, 0, 255, 128))
        val bytes = PngWriter.encode(c)
        val img = ImageIO.read(ByteArrayInputStream(bytes))
        assertEquals(3, img.width)
        assertEquals(2, img.height)
        assertEquals(0xFFFF0000.toInt(), img.getRGB(0, 0))
        assertEquals(0x800000FF.toInt(), img.getRGB(2, 1))
        assertEquals(0, img.getRGB(1, 0))
    }
}
