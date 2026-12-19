package dot.editor.embed

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

// {
//   責務: [JsonTest: 厳格JSON解析と直列化の規則を検証する]
// }
class JsonTest {
    @Test
    fun parsesBasicValues() {
        val value = Json.parse("""{"a":[1,null,"x",true],"b":2.5}""") as Map<*, *>
        assertEquals(listOf<Any?>(1L, null, "x", true), value["a"])
        assertEquals(2.5, value["b"])
    }

    @Test
    fun rejectsDuplicateKeysIncludingEscapedForm() {
        for (text in listOf("""{"a":1,"a":2}""", """{"x":{"n":1,"n":2}}""", "{\"n\":1,\"\\u006e\":2}")) {
            val error = assertFailsWith<ProjectFormatException> { Json.parse(text) }
            assertTrue(error.message!!.contains("duplicate JSON key"))
        }
    }

    @Test
    fun rejectsNonStandardConstants() {
        for (c in listOf("NaN", "Infinity", "-Infinity")) {
            val error = assertFailsWith<ProjectFormatException> { Json.parse("""{"e":$c}""") }
            assertTrue(error.message!!.contains("non-standard JSON constant"))
        }
    }

    @Test
    fun rejectsDeepNesting() {
        val error = assertFailsWith<ProjectFormatException> { Json.parse("[".repeat(10000) + "0" + "]".repeat(10000)) }
        assertTrue(error.message!!.contains("nesting"))
    }

    @Test
    fun rejectsTrailingGarbage() {
        assertFailsWith<ProjectFormatException> { Json.parse("{} x") }
    }

    @Test
    fun roundTripsEscapes() {
        val text = Json.stringify(mapOf("k" to "a\"b\\c\n\u0001é"))
        assertEquals(mapOf("k" to "a\"b\\c\n\u0001é"), Json.parse(text))
    }
}
