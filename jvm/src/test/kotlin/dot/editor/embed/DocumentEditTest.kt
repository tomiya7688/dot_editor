package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertTrue

// {
//   責務: [DocumentEditTest: 保持細部の失効規則、作品単位の履歴、レイヤー操作、解像度変更を検証する]
// }
class DocumentEditTest {
    private val red = Rgba(255, 0, 0, 255)

    private fun patch(l: Int, t: Int, r: Int, b: Int, d: Int) =
        """{"clip":[[$l,$d],[$t,$d],[$r,$d],[$b,$d]],"extent":[[$l,$d],[$t,$d],[$r,$d],[$b,$d]],""" +
            """"resolution":[1,1],"pixels":[["#112233"]],"offset":[0,0,0,0]}"""

    private fun split(w: Int, x: Int, y: Int, base: String?) =
        """{"resolution":[$w,$w],"x":$x,"y":$y,"base":${if (base == null) "null" else "\"$base\""},"expanded":false}"""

    private val retainedProject = """{"version":2,"canvas_size":2,"resolution":[2,2],
      "pixels":[["#010101","#020202"],["#030303","#040404"]],
      "retained_field":[${patch(0, 0, 1, 1, 2)},${patch(1, 0, 2, 1, 2)},${patch(0, 1, 1, 2, 2)},${patch(1, 1, 2, 2, 2)}],
      "retained_splits":[${split(2, 0, 0, "#AAAAAA")},${split(2, 1, 1, "#BBBBBB")},${split(4, 0, 0, "#CCCCCC")},${split(1, 0, 0, "#DDDDDD")}],
      "refined_cells":[{"x":0,"y":0,"expanded":false,"children":[[null,null],[null,null]]},
                       {"x":1,"y":1,"expanded":false,"children":[[null,null],[null,null]]}]}"""

    private fun root(doc: Document) = Json.parse(ProjectJson.toJson(doc)) as Map<*, *>

    private fun source(doc: Document, i: Int = 0) =
        ((root(doc)["layers"] as List<*>)[i] as Map<*, *>)["source"] as Map<*, *>

    @Test
    fun paintDropsOverlappingDetailAndKeepsOthers() {
        val doc = ProjectJson.fromJson(retainedProject)
        doc.paint(0, 0, red)
        val src = source(doc)
        // 重なった元のパッチは消え、単色のパッチが並びの最後に足される（Rust版と同じ）
        assertEquals(4, (src["retained_field"] as List<*>).size)
        val splits = (src["retained_splits"] as List<*>).map { it as Map<*, *> }
        // 2x2の(0,0)と、その内側の4x4の(0,0)は消え、2x2の(1,1)は残る。1x1の親は中心が対象外なので変わらず残る
        assertEquals(listOf(listOf(2L, 2L), listOf(1L, 1L)), splits.map { it["resolution"] })
        assertEquals(listOf(1L, 0L), splits.map { it["x"] }.map { it as Long })
        assertEquals("#DDDDDD", splits[1]["base"])
        val cells = src["refined_cells"] as List<*>
        assertEquals(1, cells.size)
        assertEquals(1L, (cells[0] as Map<*, *>)["x"])
    }

    @Test
    fun paintReplacesBaseOfLargerSplitWhoseCenterIsInsideTarget() {
        val doc = ProjectJson.fromJson(retainedProject)
        doc.paint(1, 1, red)
        val splits = (source(doc)["retained_splits"] as List<*>).map { it as Map<*, *> }
        val big = splits.single { (it["resolution"] as List<*>)[0] == 1L }
        assertEquals("#FF0000", big["base"])
    }

    @Test
    fun undoRestoresPixelsAndDetail() {
        val doc = ProjectJson.fromJson(retainedProject)
        val before = ProjectJson.toJson(doc)
        doc.paint(0, 0, red)
        assertTrue(doc.undo())
        assertEquals(before, ProjectJson.toJson(doc))
        assertTrue(doc.redo())
        assertEquals(red, doc.activeLayer.canvas.get(0, 0))
        assertEquals(4, (source(doc)["retained_field"] as List<*>).size)
    }

    // {
    //   責務: [paintOnCellReplacesItsPatchWithSolidPatch: セルと同じ範囲の元のパッチを消し、単色のパッチを足すことを確かめる]
    //   引数: []
    //   戻り値: [なし。検証に失敗すればテストが失敗する]
    // }
    @Test
    fun paintOnCellReplacesItsPatchWithSolidPatch() {
        val doc = ProjectJson.fromJson(retainedProject)
        doc.paint(0, 1, red)
        val src = source(doc)
        // 左下のセルのパッチ（セルと同じ範囲）は消え、単色のパッチが足される
        assertEquals(4, (src["retained_field"] as List<*>).size)
        assertEquals(2, (src["refined_cells"] as List<*>).size)
    }

    @Test
    fun fillDiscardsDetailInRegionAsOneStep() {
        // 3画素を同色にして、つながる領域を塗る
        val d2 = ProjectJson.fromJson(retainedProject.replace("#020202", "#010101").replace("#030303", "#010101"))
        assertEquals(3, d2.fill(0, 0, red))
        // 塗ったセルの元のパッチ（左上・右上・左下）は消え、右下は残る。3セルの単色のパッチが足される
        assertEquals(4, (source(d2)["retained_field"] as List<*>).size)
        assertTrue(d2.undo())
        assertEquals(4, (source(d2)["retained_field"] as List<*>).size)
    }

    @Test
    fun malformedRetainedDetailIsRejected() {
        val bad = listOf(
            retainedProject.replace("\"retained_field\":[", "\"retained_field\":[{\"clip\":[[1,0]]},"),
            retainedProject.replace("\"retained_field\"", "\"retained_field\":{},\"x\""),
            retainedProject.replace("\"expanded\":false,\"children\":[[null,null],[null,null]]}]", "\"expanded\":false}]"),
        )
        for (text in bad) assertFailsWith<ProjectFormatException> { ProjectJson.fromJson(text) }
    }

    @Test
    fun layerOperationsAreUndoable() {
        val doc = Document(2, 2)
        doc.addLayer("b")
        assertEquals(2, doc.layers.size)
        assertTrue(doc.undo())
        assertEquals(1, doc.layers.size)
        assertTrue(doc.redo())
        assertEquals("b", doc.activeLayer.name)
        assertTrue(doc.setLayerVisibility(false))
        assertFalse(doc.setLayerVisibility(false))
        assertFalse(doc.activeLayer.visible)
        doc.undo()
        assertTrue(doc.layers[1].visible)
    }

    @Test
    fun removeLayerKeepsAtLeastOneAndReselectsFirst() {
        val doc = Document(2, 2)
        assertFailsWith<IllegalStateException> { doc.removeLayer() }
        doc.addLayer("b")
        doc.removeLayer()
        assertEquals("Layer 1", doc.activeLayer.name)
        assertFailsWith<NoSuchElementException> { doc.removeLayer("zz") }
        doc.undo()
        assertEquals(2, doc.layers.size)
        assertEquals("b", doc.activeLayer.name)
    }

    @Test
    fun upscaleReplicatesPixelsAndKeepsSplitsButDropsRefinedCells() {
        val doc = ProjectJson.fromJson(retainedProject)
        assertTrue(doc.upscale())
        assertEquals(4, doc.width)
        assertEquals(4, doc.height)
        assertEquals(doc.layers[0].canvas.get(0, 0), doc.layers[0].canvas.get(1, 1))
        assertEquals(Rgba(4, 4, 4, 255), doc.layers[0].canvas.get(3, 3))
        val src = source(doc)
        assertEquals(4, (src["retained_splits"] as List<*>).size)
        assertEquals(4, (src["retained_field"] as List<*>).size)
        assertTrue(src["refined_cells"] == null)
        doc.undo()
        assertEquals(2, doc.width)
        assertEquals(2, (source(doc)["refined_cells"] as List<*>).size)
    }

    @Test
    fun halveAndDiscardResolution() {
        val doc = ProjectJson.fromJson(retainedProject)
        assertTrue(doc.halve())
        assertEquals(1, doc.width)
        assertFalse(doc.halve())
        assertTrue(doc.setResolution(2, 2, DetailPolicy.DISCARD))
        // 破棄は画素から全域の1枚のパッチを作る（Rust版の from_raster と同じ）
        val field = source(doc)["retained_field"] as List<*>
        assertEquals(1, field.size)
        assertEquals(listOf(2L, 2L), (field[0] as Map<*, *>)["resolution"])
        assertEquals(0, (source(doc)["retained_splits"] as List<*>).size)
    }

    @Test
    fun preserveSameResolutionIsNoOpAndLimitIsEnforced() {
        val doc = Document(2, 2)
        assertFalse(doc.setResolution(2, 2))
        assertFalse(doc.canUndo)
        assertFailsWith<IllegalArgumentException> { doc.setResolution(1 shl 20, 1 shl 20) }
        assertFailsWith<IllegalArgumentException> { doc.setResolution(0, 1) }
        assertEquals(2, doc.width)
    }

    @Test
    fun twoLayersOf4096SquareAreWithinWorkBudget() {
        // 作品全体の上限（1,090,519,040画素）は単一キャンバスの上限より大きく、4096×4096の2層（33,554,432画素）を許す
        val doc = Document(4096, 4096)
        doc.addLayer("Layer 2")
        assertEquals(2, doc.layers.size)
        assertEquals(4096, doc.width)
    }
}
