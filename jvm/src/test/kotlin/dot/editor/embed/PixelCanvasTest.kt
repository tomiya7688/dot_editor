package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

// {
//   責務: [PixelCanvasTest: 描画・消去・塗りつぶし・取り消し・やり直し・合成を検証する]
// }
class PixelCanvasTest {
    private val red = Rgba(255, 0, 0, 255)
    private val blue = Rgba(0, 0, 255, 255)

    @Test
    fun paintAndErase() {
        val canvas = PixelCanvas(4, 4)
        assertEquals(Rgba.TRANSPARENT, canvas.get(1, 1))
        canvas.paint(1, 1, red)
        assertEquals(red, canvas.get(1, 1))
        canvas.erase(1, 1)
        assertEquals(Rgba.TRANSPARENT, canvas.get(1, 1))
    }

    @Test
    fun outOfRangeIsRejected() {
        val canvas = PixelCanvas(2, 2)
        assertFailsWith<IllegalArgumentException> { canvas.paint(2, 0, red) }
        assertFailsWith<IllegalArgumentException> { canvas.get(0, -1) }
    }

    @Test
    fun undoRedo() {
        val canvas = PixelCanvas(3, 3)
        canvas.paint(0, 0, red)
        canvas.paint(0, 0, blue)
        assertTrue(canvas.undo())
        assertEquals(red, canvas.get(0, 0))
        assertTrue(canvas.undo())
        assertEquals(Rgba.TRANSPARENT, canvas.get(0, 0))
        assertFalse(canvas.undo())
        assertTrue(canvas.redo())
        assertEquals(red, canvas.get(0, 0))
        canvas.paint(1, 1, blue)
        assertFalse(canvas.redo())
    }

    @Test
    fun unchangedPaintDoesNotRecordHistory() {
        val canvas = PixelCanvas(2, 2)
        canvas.paint(0, 0, Rgba.TRANSPARENT)
        assertFalse(canvas.canUndo)
    }

    @Test
    fun fillIsOneUndoStep() {
        val canvas = PixelCanvas(3, 3)
        canvas.paint(1, 0, blue)
        canvas.paint(1, 1, blue)
        canvas.paint(1, 2, blue)
        canvas.undo(); canvas.undo(); canvas.undo()
        canvas.paint(1, 0, blue); canvas.paint(1, 1, blue); canvas.paint(1, 2, blue)
        val changed = canvas.fill(0, 0, red)
        assertEquals(3, changed)
        assertEquals(red, canvas.get(0, 2))
        assertEquals(blue, canvas.get(1, 1))
        assertEquals(Rgba.TRANSPARENT, canvas.get(2, 0))
        canvas.undo()
        assertEquals(Rgba.TRANSPARENT, canvas.get(0, 0))
        assertEquals(blue, canvas.get(1, 1))
    }

    @Test
    fun compositeOverMatchesReferenceArithmetic() {
        // 半透明の赤を不透明の青の上に重ねた値（Pillow互換の整数演算）
        val half = Rgba(255, 0, 0, 128)
        val out = Rgba.over(half, blue)
        assertEquals(255, out.a)
        assertEquals(128, out.r)
        assertEquals(127, out.b)
        assertEquals(blue, Rgba.over(Rgba.TRANSPARENT, blue))
        assertEquals(red, Rgba.over(red, blue))
    }

    @Test
    fun documentCompositesVisibleLayersOnly() {
        val doc = Document(2, 2)
        doc.addLayer("top")
        doc.activeLayer.paint(0, 0, red)
        doc.setActive(0)
        doc.activeLayer.paint(0, 0, blue)
        assertEquals(red, doc.composite().get(0, 0))
        doc.layers[1].visible = false
        assertEquals(blue, doc.composite().get(0, 0))
    }

    @Test
    fun documentRejectsDuplicateLayerNames() {
        val doc = Document(2, 2)
        assertFailsWith<IllegalArgumentException> { doc.addLayer("Layer 1") }
    }
}
