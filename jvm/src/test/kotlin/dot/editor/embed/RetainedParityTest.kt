package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

// {
//   責務: [RetainedParityTest: Rust Core（CLI）が書いた遷移の正解と、JVM版の保持細部の失効規則が一致することを確かめる]
//   補足: [正解は resources の retained_parity_rust.jsonl（1行に before・op・after）。discard 指定の paint・erase のみを含む]
// }
class RetainedParityTest {
    // {
    //   責務: [loadTransitions: 正解の遷移を読み込む]
    //   戻り値: [1行ごとの遷移（before・op・after を持つMap）]
    // }
    private fun loadTransitions(): List<Map<*, *>> {
        val stream = javaClass.getResourceAsStream("/dot/editor/embed/retained_parity_rust.jsonl")
            ?: error("正解ファイルが見つかりません")
        return stream.bufferedReader().useLines { lines ->
            lines.filter { it.isNotBlank() }.map { Json.parse(it) as Map<*, *> }.toList()
        }
    }

    // {
    //   責務: [retainedParts: 単一レイヤーの保持細部と画素を比べる形に取り出す]
    //   引数: [root: 作品のJSON（Map）]
    //   戻り値: [retained_field・retained_splits・refined_cells（無ければ空）・pixels の組]
    // }
    private fun retainedParts(root: Map<*, *>): List<Any?> {
        val layers = root["layers"] as List<*>
        val source = (layers[0] as Map<*, *>)["source"] as Map<*, *>
        return listOf(
            source["retained_field"] ?: emptyList<Any?>(),
            source["retained_splits"] ?: emptyList<Any?>(),
            source["refined_cells"] ?: emptyList<Any?>(),
            source["pixels"],
        )
    }

    @Test
    fun discardEditsMatchRustCliTransitions() {
        val transitions = loadTransitions()
        assertEquals(25, transitions.size)
        for ((index, t) in transitions.withIndex()) {
            val doc = ProjectJson.fromJson(Json.stringify(t["before"]))
            val op = t["op"] as Map<*, *>
            val x = (op["x"] as Long).toInt()
            val y = (op["y"] as Long).toInt()
            when (op["op"]) {
                "paint" -> doc.paint(x, y, Rgba.fromHex(op["color"] as String))
                "erase" -> doc.erase(x, y)
                else -> error("未対応の操作")
            }
            val actual = Json.parse(ProjectJson.toJson(doc)) as Map<*, *>
            val expected = retainedParts(t["after"] as Map<*, *>)
            assertEquals(expected, retainedParts(actual), "遷移 $index: $op")
        }
    }

    @Test
    fun resourceHasOnlyDiscardEdits() {
        for (t in loadTransitions()) {
            val op = t["op"] as Map<*, *>
            assertTrue(op["discard"] == true, "discard 指定の遷移だけを含みます: $op")
        }
    }
}
