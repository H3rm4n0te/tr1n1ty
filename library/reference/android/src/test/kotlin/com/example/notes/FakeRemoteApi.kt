package com.example.notes

import com.example.notes.json.Json
import com.example.notes.json.NoteJson
import com.example.notes.model.ChangePage
import com.example.notes.model.Note
import com.example.notes.model.RemoteChange
import com.example.notes.remote.RemoteApi
import kotlinx.coroutines.delay
import java.io.IOException

/**
 * In-memory sync server for tests. Applies pushes with last-writer-wins and keeps a change feed.
 * [failNext] makes the next N requests throw IOException; [latencyMs] delays every request
 * (virtual time under runTest).
 */
class FakeRemoteApi(var latencyMs: Long = 0) : RemoteApi {
    val notes = LinkedHashMap<String, Note>()
    val feed = ArrayList<RemoteChange>()
    var failNext = 0
    var pushCalls = 0
    var pullCalls = 0
    private var seq = 0L

    /** A write made by another device, applied directly on the server. */
    fun applyRemote(note: Note): Boolean {
        val cur = notes[note.id]
        if (cur == note || (cur != null && !newer(note, cur))) return false
        notes[note.id] = note
        feed.add(RemoteChange(++seq, note))
        return true
    }

    private fun newer(a: Note, b: Note) =
        a.updatedAt > b.updatedAt || (a.updatedAt == b.updatedAt && a.updatedBy > b.updatedBy)

    override suspend fun push(body: String): String {
        pushCalls++
        if (latencyMs > 0) delay(latencyMs)
        if (failNext > 0) { failNext--; throw IOException("connection reset") }
        NoteJson.decodePush(body).forEach { applyRemote(it) }
        return Json.write(mapOf("ok" to true))
    }

    override suspend fun pull(after: Long, limit: Int): String {
        pullCalls++
        if (latencyMs > 0) delay(latencyMs)
        if (failNext > 0) { failNext--; throw IOException("timeout") }
        val newer = feed.filter { it.seq > after }
        return NoteJson.encodePage(ChangePage(newer.take(limit), newer.size > limit))
    }
}
