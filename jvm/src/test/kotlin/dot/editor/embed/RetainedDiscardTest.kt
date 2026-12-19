package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

// {
//   責務: [RetainedDiscardTest: 画素編集の保持細部の規則（切り詰め・単色の追加・無変更・全域の1枚）をRust版の規則どおりに確かめる]
//   補足: [期待値は Rust 版の paint（Discard）・cropped・from_raster の処理から導いた値。画素の正解は RetainedParityTest が確かめる]
// }
class RetainedDiscardTest {
    private val red = Rgba(255, 0, 0, 255)

    // {
    //   責務: [fieldOf: 作品JSONの先頭レイヤーの retained_field を返す]
    //   引数: [doc: 作品]
    //   戻り値: [パッチのMapの並び]
    // }
    private fun fieldOf(doc: Document): List<Map<*, *>> {
        val root = Json.parse(ProjectJson.toJson(doc)) as Map<*, *>
        val source = ((root["layers"] as List<*>)[0] as Map<*, *>)["source"] as Map<*, *>
        return (source["retained_field"] as List<*>).map { it as Map<*, *> }
    }

    @Test
    fun discardCropsOverlappingPatchToRemainderStripsInRustOrder() {
        // 新規の2×2は全域の1枚のパッチ。(0,0) を塗ると、残りは下の帯・右の帯になり、単色のパッチが最後に並ぶ
        val doc = Document(2, 2)
        doc.paint(0, 0, red)
        val field = fieldOf(doc)
        assertEquals(
            listOf(
                listOf(listOf(0L, 1L), listOf(1L, 2L), listOf(1L, 1L), listOf(1L, 1L)),
                listOf(listOf(1L, 2L), listOf(0L, 1L), listOf(1L, 1L), listOf(1L, 2L)),
                listOf(listOf(0L, 1L), listOf(0L, 1L), listOf(1L, 2L), listOf(1L, 2L)),
            ),
            field.map { it["clip"] },
        )
        // 残りの帯は元の画像を切り抜いた寸法と範囲を持つ（下の帯は下の1行だけ）
        assertEquals(listOf(2L, 1L), field[0]["resolution"])
        assertEquals(listOf(listOf(0L, 1L), listOf(1L, 2L), listOf(1L, 1L), listOf(1L, 1L)), field[0]["extent"])
        // 単色のパッチは寸法 [1,1]、範囲は表示範囲と同じ
        assertEquals(listOf(1L, 1L), field[2]["resolution"])
        assertEquals(listOf(listOf("#FF0000")), field[2]["pixels"])
        assertEquals(listOf(0L, 0L, 0L, 0L), field[2]["offset"])
    }

    @Test
    fun sameColorOnCellWithoutDetailChangesNothing() {
        // 透明の画素を透明で消すのは、細部も無いので何も記録しない
        val doc = Document(2, 2)
        doc.erase(0, 0)
        assertFalse(doc.canUndo)
        assertEquals(1, fieldOf(doc).size)
    }

    @Test
    fun newDocumentWritesOneFullPatch() {
        val doc = Document(3, 2)
        val field = fieldOf(doc)
        assertEquals(1, field.size)
        assertEquals(listOf(3L, 2L), field[0]["resolution"])
        assertEquals(listOf(listOf(0L, 1L), listOf(0L, 1L), listOf(1L, 1L), listOf(1L, 1L)), field[0]["clip"])
    }

    @Test
    fun documentWithoutRetainedFieldGetsFullPatchFromPixels() {
        // 旧形式（retained_field が無い）は、画素から全域の1枚のパッチを作る
        val text = """{"version":1,"canvas_size":2,"pixels":[["#010203",null],[null,"#FF000080"]]}"""
        val doc = ProjectJson.fromJson(text)
        val field = fieldOf(doc)
        assertEquals(1, field.size)
        assertEquals(listOf(2L, 2L), field[0]["resolution"])
    }
}
