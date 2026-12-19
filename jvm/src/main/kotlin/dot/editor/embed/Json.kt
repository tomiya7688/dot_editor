package dot.editor.embed

// {
//   責務: [ProjectFormatException: 作品データの形式・値が不正なときの失敗を表す]
//   フィールド: [message: 失敗理由（英語の固定文）]
// }
class ProjectFormatException(message: String) : Exception(message)

// {
//   責務: [Json: 依存なしの厳格なJSON解析と直列化を行う]
//   処理: [重複キー・非標準定数（NaN等）・過深ネスト・末尾ゴミを拒否する]
//   補足: [値の型は Map<String, Any?>・List<Any?>・String・Long・Double・Boolean・null]
// }
object Json {
    // {
    //   責務: [MAX_DEPTH: 許容する入れ子の最大数（Rust版と同じ128）]
    // }
    const val MAX_DEPTH = 128

    // {
    //   責務: [parse: JSON文字列を厳格に解析する]
    //   引数: [text: 解析対象の文字列]
    //   戻り値: [解析した値]
    //   エラー: [規則違反はProjectFormatException]
    // }
    fun parse(text: String): Any? {
        val parser = Parser(text)
        val value = parser.value(0)
        parser.skipSpace()
        if (!parser.atEnd()) throw ProjectFormatException("trailing characters after JSON value")
        return value
    }

    // {
    //   責務: [stringify: 値をコンパクトなJSON文字列にする]
    //   引数: [value: Map・List・String・数値・Boolean・null]
    //   戻り値: [JSON文字列]
    // }
    fun stringify(value: Any?): String = StringBuilder().also { write(it, value) }.toString()

    // {
    //   責務: [write: 1つの値をビルダーへ書き出す]
    //   引数: [out: 出力先, value: 書き出す値]
    //   エラー: [未対応の型や非有限の数値はIllegalArgumentException]
    // }
    private fun write(out: StringBuilder, value: Any?) {
        when (value) {
            null -> out.append("null")
            is Boolean -> out.append(value)
            is Int, is Long -> out.append(value.toString())
            is Double -> {
                require(value.isFinite()) { "non-finite number" }
                out.append(value.toString())
            }
            is String -> writeString(out, value)
            is Map<*, *> -> {
                out.append('{')
                var first = true
                for ((k, v) in value) {
                    if (!first) out.append(',')
                    first = false
                    writeString(out, k as String)
                    out.append(':')
                    write(out, v)
                }
                out.append('}')
            }
            is List<*> -> {
                out.append('[')
                value.forEachIndexed { i, v ->
                    if (i > 0) out.append(',')
                    write(out, v)
                }
                out.append(']')
            }
            else -> throw IllegalArgumentException("unsupported JSON value")
        }
    }

    // {
    //   責務: [writeString: 文字列をエスケープして書き出す]
    //   引数: [out: 出力先, s: 文字列]
    // }
    private fun writeString(out: StringBuilder, s: String) {
        out.append('"')
        for (c in s) {
            when {
                c == '"' -> out.append("\\\"")
                c == '\\' -> out.append("\\\\")
                c == '\n' -> out.append("\\n")
                c == '\r' -> out.append("\\r")
                c == '\t' -> out.append("\\t")
                c < ' ' -> out.append("\\u%04x".format(c.code))
                else -> out.append(c)
            }
        }
        out.append('"')
    }

    // {
    //   責務: [Parser: 再帰下降のJSON解析器]
    //   フィールド: [text: 入力, pos: 現在位置]
    // }
    private class Parser(private val text: String) {
        private var pos = 0

        fun atEnd() = pos >= text.length

        fun skipSpace() {
            while (pos < text.length && text[pos] in " \t\n\r") pos++
        }

        private fun fail(message: String): Nothing = throw ProjectFormatException(message)

        fun value(depth: Int): Any? {
            skipSpace()
            if (atEnd()) fail("unexpected end of JSON")
            return when (val c = text[pos]) {
                '{' -> obj(depth + 1)
                '[' -> arr(depth + 1)
                '"' -> str()
                't' -> literal("true", true)
                'f' -> literal("false", false)
                'n' -> literal("null", null)
                'N', 'I' -> fail("non-standard JSON constant")
                else -> if (c == '-' || c in '0'..'9') number() else fail("unexpected character in JSON")
            }
        }

        private fun literal(word: String, result: Any?): Any? {
            if (!text.startsWith(word, pos)) fail("invalid JSON literal")
            pos += word.length
            return result
        }

        private fun obj(depth: Int): Map<String, Any?> {
            if (depth > MAX_DEPTH) fail("JSON nesting is too deep")
            pos++
            val map = LinkedHashMap<String, Any?>()
            skipSpace()
            if (peek() == '}') { pos++; return map }
            while (true) {
                skipSpace()
                if (peek() != '"') fail("object key must be a string")
                val key = str()
                if (map.containsKey(key)) fail("duplicate JSON key: $key")
                skipSpace()
                if (peek() != ':') fail("expected ':' in object")
                pos++
                map[key] = value(depth)
                skipSpace()
                when (peek()) {
                    ',' -> pos++
                    '}' -> { pos++; return map }
                    else -> fail("expected ',' or '}' in object")
                }
            }
        }

        private fun arr(depth: Int): List<Any?> {
            if (depth > MAX_DEPTH) fail("JSON nesting is too deep")
            pos++
            val list = ArrayList<Any?>()
            skipSpace()
            if (peek() == ']') { pos++; return list }
            while (true) {
                list.add(value(depth))
                skipSpace()
                when (peek()) {
                    ',' -> pos++
                    ']' -> { pos++; return list }
                    else -> fail("expected ',' or ']' in array")
                }
            }
        }

        private fun peek(): Char = if (atEnd()) fail("unexpected end of JSON") else text[pos]

        private fun str(): String {
            pos++
            val sb = StringBuilder()
            while (true) {
                if (atEnd()) fail("unterminated JSON string")
                val c = text[pos++]
                when {
                    c == '"' -> return sb.toString()
                    c < ' ' -> fail("control character in JSON string")
                    c == '\\' -> {
                        if (atEnd()) fail("unterminated JSON string")
                        when (val e = text[pos++]) {
                            '"', '\\', '/' -> sb.append(e)
                            'b' -> sb.append('\b')
                            'f' -> sb.append('\u000c')
                            'n' -> sb.append('\n')
                            'r' -> sb.append('\r')
                            't' -> sb.append('\t')
                            'u' -> {
                                if (pos + 4 > text.length) fail("invalid unicode escape")
                                val code = text.substring(pos, pos + 4).toIntOrNull(16)
                                    ?: fail("invalid unicode escape")
                                sb.append(code.toChar())
                                pos += 4
                            }
                            else -> fail("invalid escape in JSON string")
                        }
                    }
                    else -> sb.append(c)
                }
            }
        }

        private fun number(): Any {
            val start = pos
            if (text[pos] == '-') {
                pos++
                if (text.startsWith("Infinity", pos)) fail("non-standard JSON constant")
            }
            while (pos < text.length && text[pos] in '0'..'9') pos++
            var integral = true
            if (pos < text.length && text[pos] == '.') {
                integral = false
                pos++
                while (pos < text.length && text[pos] in '0'..'9') pos++
            }
            if (pos < text.length && text[pos] in "eE") {
                integral = false
                pos++
                if (pos < text.length && text[pos] in "+-") pos++
                while (pos < text.length && text[pos] in '0'..'9') pos++
            }
            val token = text.substring(start, pos)
            if (integral) token.toLongOrNull()?.let { return it }
            val d = token.toDoubleOrNull() ?: fail("invalid JSON number")
            if (!d.isFinite()) fail("invalid JSON number")
            return d
        }
    }
}
