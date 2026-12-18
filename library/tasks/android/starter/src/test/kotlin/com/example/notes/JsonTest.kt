package com.example.notes

import com.example.notes.json.Json
import com.example.notes.json.NoteJson
import com.example.notes.model.Note
import org.junit.Assert.assertEquals
import org.junit.Test

class JsonTest {
    @Test
    fun parsesNestedValues() {
        val v = Json.parse("""{"a":[1,2.5,true,null],"b":{"c":"d"}}""")
        assertEquals(mapOf("a" to listOf(1L, 2.5, true, null), "b" to mapOf("c" to "d")), v)
    }

    @Test
    fun roundTripsEscapes() {
        val s = "line1\nline2 \"quoted\" tab\t café"
        assertEquals(s, Json.parse(Json.write(s)))
    }

    @Test
    fun noteRoundTrip() {
        val n = Note("n1", "Title", "Body", 42L, "dev-a", deleted = true)
        assertEquals(listOf(n), NoteJson.decodePush(NoteJson.encodePush(listOf(n))))
    }
}
