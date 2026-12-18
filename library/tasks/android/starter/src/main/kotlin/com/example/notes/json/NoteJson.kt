package com.example.notes.json

import com.example.notes.model.ChangePage
import com.example.notes.model.Note
import com.example.notes.model.RemoteChange

/** Wire format of the sync API (see RemoteApi). */
object NoteJson {
    fun noteToMap(n: Note): Map<String, Any?> = linkedMapOf(
        "id" to n.id,
        "title" to n.title,
        "body" to n.body,
        "updatedAt" to n.updatedAt,
        "updatedBy" to n.updatedBy,
        "deleted" to n.deleted,
    )

    fun noteFromMap(m: Map<*, *>): Note = Note(
        id = m["id"] as? String ?: throw JsonException("note.id missing"),
        title = m["title"] as? String ?: "",
        body = m["body"] as? String ?: "",
        updatedAt = (m["updatedAt"] as? Number)?.toLong() ?: throw JsonException("note.updatedAt missing"),
        updatedBy = m["updatedBy"] as? String ?: throw JsonException("note.updatedBy missing"),
        deleted = m["deleted"] as? Boolean ?: false,
    )

    /** Body of a push request: {"changes":[note, ...]}. */
    fun encodePush(notes: List<Note>): String = Json.write(mapOf("changes" to notes.map(::noteToMap)))

    /** Body of a pull response: {"changes":[{"seq":1,"note":{...}}, ...],"hasMore":false}. */
    fun decodePage(body: String): ChangePage {
        val root = Json.parse(body) as? Map<*, *> ?: throw JsonException("page: object expected")
        val changes = (root["changes"] as? List<*> ?: throw JsonException("page.changes missing")).map { c ->
            val m = c as? Map<*, *> ?: throw JsonException("change: object expected")
            val seq = (m["seq"] as? Number)?.toLong() ?: throw JsonException("change.seq missing")
            val note = m["note"] as? Map<*, *> ?: throw JsonException("change.note missing")
            RemoteChange(seq, noteFromMap(note))
        }
        return ChangePage(changes, root["hasMore"] as? Boolean ?: false)
    }

    fun encodePage(page: ChangePage): String = Json.write(
        mapOf(
            "changes" to page.changes.map { mapOf("seq" to it.seq, "note" to noteToMap(it.note)) },
            "hasMore" to page.hasMore,
        )
    )

    fun decodePush(body: String): List<Note> {
        val root = Json.parse(body) as? Map<*, *> ?: throw JsonException("push: object expected")
        return (root["changes"] as? List<*> ?: throw JsonException("push.changes missing"))
            .map { noteFromMap(it as? Map<*, *> ?: throw JsonException("note: object expected")) }
    }
}
