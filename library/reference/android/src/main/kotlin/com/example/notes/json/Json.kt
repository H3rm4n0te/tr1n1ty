package com.example.notes.json

/** Thrown for malformed JSON. */
class JsonException(message: String) : RuntimeException(message)

/**
 * Tiny JSON reader/writer (no dependencies).
 *
 * [parse] maps JSON to Kotlin values: object -> Map<String, Any?> (insertion ordered),
 * array -> List<Any?>, string -> String, integer number -> Long, other number -> Double,
 * true/false -> Boolean, null -> null. [write] does the reverse (Int/Long/Double/Boolean/String/
 * Map/List/null). Strings follow RFC 8259: escapes \" \\ \/ \b \f \n \r \t and \uXXXX
 * (including surrogate pairs).
 */
object Json {
    fun parse(text: String): Any? {
        val p = Parser(text)
        p.skipWs()
        val v = p.value()
        p.skipWs()
        if (p.pos != text.length) throw JsonException("trailing data at ${p.pos}")
        return v
    }

    fun write(value: Any?): String = StringBuilder().also { writeTo(it, value) }.toString()

    private fun writeTo(sb: StringBuilder, v: Any?) {
        when (v) {
            null -> sb.append("null")
            is String -> writeString(sb, v)
            is Boolean -> sb.append(v)
            is Int, is Long -> sb.append(v)
            is Double -> {
                if (v.isNaN() || v.isInfinite()) throw JsonException("cannot encode $v")
                sb.append(v)
            }
            is Map<*, *> -> {
                sb.append('{')
                var first = true
                for ((k, x) in v) {
                    if (!first) sb.append(',')
                    first = false
                    writeString(sb, k as? String ?: throw JsonException("non-string key $k"))
                    sb.append(':')
                    writeTo(sb, x)
                }
                sb.append('}')
            }
            is List<*> -> {
                sb.append('[')
                v.forEachIndexed { i, x ->
                    if (i > 0) sb.append(',')
                    writeTo(sb, x)
                }
                sb.append(']')
            }
            else -> throw JsonException("cannot encode ${v::class.simpleName}")
        }
    }

    private fun writeString(sb: StringBuilder, s: String) {
        sb.append('"')
        for (ch in s) {
            when (ch) {
                '"' -> sb.append("\\\"")
                '\\' -> sb.append("\\\\")
                '\n' -> sb.append("\\n")
                '\r' -> sb.append("\\r")
                '\t' -> sb.append("\\t")
                '\b' -> sb.append("\\b")
                '\u000C' -> sb.append("\\f")
                else -> if (ch < ' ') sb.append("\\u%04x".format(ch.code)) else sb.append(ch)
            }
        }
        sb.append('"')
    }

    private class Parser(val s: String) {
        var pos = 0

        fun skipWs() {
            while (pos < s.length && s[pos] in " \t\r\n") pos++
        }

        fun value(): Any? {
            if (pos >= s.length) throw JsonException("unexpected end")
            return when (val c = s[pos]) {
                '{' -> obj()
                '[' -> arr()
                '"' -> string()
                't' -> literal("true", true)
                'f' -> literal("false", false)
                'n' -> literal("null", null)
                else -> if (c == '-' || c.isDigit()) number() else throw JsonException("unexpected '$c' at $pos")
            }
        }

        private fun literal(word: String, v: Any?): Any? {
            if (!s.startsWith(word, pos)) throw JsonException("bad literal at $pos")
            pos += word.length
            return v
        }

        private fun obj(): Map<String, Any?> {
            val m = LinkedHashMap<String, Any?>()
            pos++
            skipWs()
            if (peek() == '}') { pos++; return m }
            while (true) {
                skipWs()
                if (peek() != '"') throw JsonException("expected key at $pos")
                val k = string()
                skipWs()
                expect(':')
                skipWs()
                m[k] = value()
                skipWs()
                when (peek()) {
                    ',' -> pos++
                    '}' -> { pos++; return m }
                    else -> throw JsonException("expected , or } at $pos")
                }
            }
        }

        private fun arr(): List<Any?> {
            val l = ArrayList<Any?>()
            pos++
            skipWs()
            if (peek() == ']') { pos++; return l }
            while (true) {
                skipWs()
                l.add(value())
                skipWs()
                when (peek()) {
                    ',' -> pos++
                    ']' -> { pos++; return l }
                    else -> throw JsonException("expected , or ] at $pos")
                }
            }
        }

        private fun peek(): Char = if (pos < s.length) s[pos] else throw JsonException("unexpected end")

        private fun expect(c: Char) {
            if (peek() != c) throw JsonException("expected '$c' at $pos")
            pos++
        }

        private fun number(): Any {
            val start = pos
            if (s[pos] == '-') pos++
            while (pos < s.length && s[pos].isDigit()) pos++
            var isInt = true
            if (pos < s.length && s[pos] == '.') {
                isInt = false
                pos++
                while (pos < s.length && s[pos].isDigit()) pos++
            }
            if (pos < s.length && (s[pos] == 'e' || s[pos] == 'E')) {
                isInt = false
                pos++
                if (pos < s.length && (s[pos] == '+' || s[pos] == '-')) pos++
                while (pos < s.length && s[pos].isDigit()) pos++
            }
            val t = s.substring(start, pos)
            return try {
                if (isInt) t.toLong() else t.toDouble()
            } catch (e: NumberFormatException) {
                throw JsonException("bad number '$t' at $start")
            }
        }

        // Scans to the closing quote, skipping over escape sequences.
        private fun string(): String {
            pos++ // opening quote
            val start = pos
            while (true) {
                if (pos >= s.length) throw JsonException("unterminated string")
                val c = s[pos]
                if (c == '"') break
                pos += if (c == '\\') 2 else 1
            }
            val raw = s.substring(start, pos)
            pos++
            return unescape(raw)
        }

        private fun unescape(raw: String): String {
            if ('\\' !in raw) {
                if (raw.any { it < ' ' }) throw JsonException("control character in string")
                return raw
            }
            val sb = StringBuilder(raw.length)
            var i = 0
            while (i < raw.length) {
                val c = raw[i]
                if (c < ' ') throw JsonException("control character in string")
                if (c != '\\') { sb.append(c); i++; continue }
                if (i + 1 >= raw.length) throw JsonException("bad escape")
                when (val e = raw[i + 1]) {
                    '"' -> sb.append('"')
                    '\\' -> sb.append('\\')
                    '/' -> sb.append('/')
                    'b' -> sb.append('\b')
                    'f' -> sb.append('\u000C')
                    'n' -> sb.append('\n')
                    'r' -> sb.append('\r')
                    't' -> sb.append('\t')
                    'u' -> {
                        if (i + 6 > raw.length) throw JsonException("bad \\u escape")
                        val hex = raw.substring(i + 2, i + 6)
                        sb.append(hex.toIntOrNull(16)?.toChar() ?: throw JsonException("bad \\u escape"))
                        i += 4
                    }
                    else -> throw JsonException("bad escape \\$e")
                }
                i += 2
            }
            return sb.toString()
        }
    }
}
