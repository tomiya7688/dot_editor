package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

// {
//   責務: [ProjectJsonTest: 作品JSON v1/v2 の読み書きと不正入力の拒否を検証する]
// }
class ProjectJsonTest {
    private val layered = """{"version":2,"canvas_size":2,"resolution":[2,2],"active_layer":"b","layers":[
      {"name":"a","visible":true,"source":{"version":2,"canvas_size":2,"resolution":[2,2],
        "pixels":[["#FF0000",null],[null,"#00FF0080"]],"retained_field":[{"clip":[[0,1],[0,1],[1,1],[1,1]],"extent":[[0,1],[0,1],[1,1],[1,1]],"offset":[0,0,0,0],"resolution":[2,2],"pixels":[["#FF0000",null],[null,"#00FF0080"]]}],"retained_splits":[]}},
      {"name":"b","visible":false,"source":{"version":2,"canvas_size":2,"resolution":[2,2],
        "pixels":[[null,null],[null,"#0000FF"]],"retained_field":[{"clip":[[0,1],[0,1],[1,1],[1,1]],"extent":[[0,1],[0,1],[1,1],[1,1]],"offset":[0,0,0,0],"resolution":[2,2],"pixels":[[null,null],[null,"#0000FF"]]}],"retained_splits":[]}}]}"""

    @Test
    fun loadsLayeredV2() {
        val doc = ProjectJson.fromJson(layered)
        assertEquals(2, doc.layers.size)
        assertEquals("b", doc.activeLayer.name)
        assertEquals(false, doc.layers[1].visible)
        assertEquals(Rgba(255, 0, 0, 255), doc.layers[0].canvas.get(0, 0))
        assertEquals(Rgba(0, 255, 0, 128), doc.layers[0].canvas.get(1, 1))
    }

    @Test
    fun roundTripKeepsPixelsAndUnknownLayerFields() {
        val doc = ProjectJson.fromJson(layered)
        val back = ProjectJson.toJson(doc)
        val root = Json.parse(back) as Map<*, *>
        assertEquals(2L, root["version"])
        assertEquals(listOf(2L, 2L), root["resolution"])
        assertEquals("b", root["active_layer"])
        val again = ProjectJson.fromJson(back)
        assertEquals(doc.layers[0].canvas.get(1, 1), again.layers[0].canvas.get(1, 1))
        val src = ((root["layers"] as List<*>)[0] as Map<*, *>)["source"] as Map<*, *>
        // 読込んだ保持細部（全域を覆う1枚）は、そのまま保存される
        assertEquals(1, (src["retained_field"] as List<*>).size)
        assertEquals(listOf(listOf("#FF0000", null), listOf(null, "#00FF0080")), src["pixels"])
    }

    @Test
    fun editedPixelsAreWritten() {
        val doc = ProjectJson.fromJson(layered)
        doc.setActive(0)
        doc.activeLayer.paint(1, 0, Rgba(1, 2, 3, 255))
        val again = ProjectJson.fromJson(ProjectJson.toJson(doc))
        assertEquals(Rgba(1, 2, 3, 255), again.layers[0].canvas.get(1, 0))
    }

    @Test
    fun loadsSingleCanvasAsOneLayer() {
        val doc = ProjectJson.fromJson("""{"version":2,"canvas_size":1,"resolution":[1,1],"pixels":[["#010203"]]}""")
        assertEquals(1, doc.layers.size)
        assertEquals(Rgba(1, 2, 3, 255), doc.layers[0].canvas.get(0, 0))
    }

    @Test
    fun loadsVersionOneLayeredWithoutResolution() {
        val doc = ProjectJson.fromJson(
            """{"canvas_size":1,"layers":[{"name":"x","source":{"canvas_size":1,"pixels":[["#010203"]]}}]}"""
        )
        assertEquals(1, doc.width)
        assertEquals(true, doc.layers[0].visible)
    }

    @Test
    fun rejectsInvalidDocuments() {
        val bad = listOf(
            """{"version":3,"layers":[]}""",
            """{"version":2,"layers":[]}""",
            """{"layers":[{"name":" ","source":{"pixels":[[null]]}}]}""",
            """{"layers":[{"name":"a","source":{"pixels":[[null]]}},{"name":"a","source":{"pixels":[[null]]}}]}""",
            """{"layers":[{"name":"a","source":{"pixels":[[null]]}},{"name":"b","source":{"pixels":[[null,null]]}}]}""",
            """{"active_layer":"zz","layers":[{"name":"a","source":{"pixels":[[null]]}}]}""",
            """{"layers":[{"name":"a","visible":1,"source":{"pixels":[[null]]}}]}""",
            """{"layers":[{"name":"a","source":{"pixels":[["red"]]}}]}""",
            """{"layers":[{"name":"a","source":{"pixels":[[null],[null,null]]}}]}""",
            """{"version":2,"resolution":[2,1],"layers":[{"name":"a","source":{"pixels":[[null]]}}]}""",
        )
        for (text in bad) {
            assertFailsWith<ProjectFormatException>(text) { ProjectJson.fromJson(text) }
        }
    }

    @Test
    fun loadedDocumentHasNoHistory() {
        val doc = ProjectJson.fromJson(layered)
        assertTrue(!doc.layers[0].canvas.canUndo)
    }
}
