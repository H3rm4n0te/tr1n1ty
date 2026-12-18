package com.example.notes.data

import com.example.notes.model.Note
import com.example.notes.model.PendingOp
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.map

class InMemoryLocalStore : LocalStore {
    private val lock = Any()
    private val notes = MutableStateFlow<Map<String, Note>>(emptyMap())
    private val ops = ArrayList<PendingOp>()
    private var nextOpId = 1L
    private var cursor = 0L

    override fun observeNotes(): Flow<List<Note>> = notes.map { it.values.toList() }

    override suspend fun getNote(id: String): Note? = notes.value[id]

    override suspend fun getAllNotes(): List<Note> = notes.value.values.toList()

    override suspend fun upsertNote(note: Note) {
        synchronized(lock) { notes.value = notes.value + (note.id to note) }
    }

    override suspend fun search(query: String): List<Note> {
        val q = query.trim()
        return notes.value.values
            .filter { !it.deleted }
            .filter { q.isEmpty() || it.title.contains(q, ignoreCase = true) || it.body.contains(q, ignoreCase = true) }
            .sortedWith(NOTE_ORDER)
    }

    override suspend fun enqueue(note: Note): Long = synchronized(lock) {
        val op = PendingOp(nextOpId++, note)
        ops.add(op)
        op.opId
    }

    override suspend fun pendingOps(): List<PendingOp> = synchronized(lock) { ops.toList() }

    override suspend fun removeOps(opIds: Collection<Long>) {
        val ids = opIds.toSet()
        synchronized(lock) { ops.removeAll { it.opId in ids } }
    }

    override suspend fun clearPending() {
        synchronized(lock) { ops.clear() }
    }

    override suspend fun getCursor(): Long = synchronized(lock) { cursor }

    override suspend fun setCursor(seq: Long) {
        synchronized(lock) { cursor = seq }
    }

    companion object {
        /** List order used everywhere in the app: newest first, then by id. */
        val NOTE_ORDER: Comparator<Note> = compareByDescending<Note> { it.updatedAt }.thenBy { it.id }
    }
}
