package hiddentests

import com.example.notes.json.Json
import com.example.notes.json.NoteJson
import com.example.notes.model.Note
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.random.Random

class JsonHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(20)

    @Test
    fun backslashBeforeQuote() {
        assertEquals("C:\\temp\\", Json.parse("\"C:\\\\temp\\\\\""))
        assertEquals(
            mapOf("a" to "x\\", "b" to "\\\\", "c" to listOf("\\\"", 1L), "d" to ""),
            Json.parse("""{"a":"x\\","b":"\\\\","c":["\\\"",1],"d":""}"""),
        )
        val n = Note("n1", "path", "C:\\Users\\", 7L, "dev-a")
        val body = HJson.write(mapOf("changes" to listOf(mapOf("seq" to 1L, "note" to noteMap(n)),
            mapOf("seq" to 2L, "note" to noteMap(n.copy(id = "n2", title = "\\")))), "hasMore" to false))
        val page = NoteJson.decodePage(body)
        assertEquals(listOf(n, n.copy(id = "n2", title = "\\")), page.changes.map { it.note })
    }

    @Test
    fun escapesRoundTrip() {
        val alphabet = listOf("a", "Z", " ", "\\", "\"", "/", "\n", "\t", "\r", "\b", "\u000C", "\u0001", "\u001F",
            "\u00e9", "\u4e2d", "\uD83D\uDE00", "\\u0041", "{", "]", ",", ":", "\\\\", "\\\"")
        val r = Random(42)
        repeat(400) {
            val s = (0 until r.nextInt(0, 12)).joinToString("") { alphabet[r.nextInt(alphabet.size)] }
            assertEquals("own round trip of ${HJson.write(s)}", s, Json.parse(Json.write(s)))
            assertEquals("parse of server text ${HJson.write(s)}", s, Json.parse(HJson.write(s)))
            assertEquals("server parse of ${Json.write(s)}", s, HJson.parse(Json.write(s)))
            assertEquals(listOf(s, mapOf("k" to s)), Json.parse(HJson.write(listOf(s, mapOf("k" to s)))))
        }
    }
}
