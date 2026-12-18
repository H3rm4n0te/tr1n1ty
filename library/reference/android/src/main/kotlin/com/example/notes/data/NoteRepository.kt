package com.example.notes.data

import com.example.notes.model.Note
import com.example.notes.util.Clock
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

/**
 * Single entry point for note data. Local edits are written to the [LocalStore] first and queued
 * as pending operations; the SyncEngine pushes them later (offline-first).
 */
class NoteRepository(
    private val store: LocalStore,
    private val clock: Clock,
    private val deviceId: String,
    private val newId: () -> String,
) {
    /** Non-deleted notes in list order (updatedAt descending, then id). */
    fun observeNotes(): Flow<List<Note>> =
        store.observeNotes().map { all -> all.filter { !it.deleted }.sortedWith(InMemoryLocalStore.NOTE_ORDER) }

    suspend fun get(id: String): Note? = store.getNote(id)?.takeIf { !it.deleted }

    /** Matching rules: see [LocalStore.search]. */
    suspend fun search(query: String): List<Note> = store.search(query)

    suspend fun create(title: String, body: String): Note =
        write(Note(newId(), title, body, clock.now(), deviceId))

    /** Returns the new version, or null if the note does not exist or is deleted. */
    suspend fun update(id: String, title: String, body: String): Note? {
        val cur = get(id) ?: return null
        return write(cur.copy(title = title, body = body, updatedAt = nextTimestamp(cur), updatedBy = deviceId))
    }

    /** Writes a tombstone. Returns false if the note does not exist or is already deleted. */
    suspend fun delete(id: String): Boolean {
        val cur = get(id) ?: return false
        write(cur.copy(updatedAt = nextTimestamp(cur), updatedBy = deviceId, deleted = true))
        return true
    }

    /**
     * A local edit must supersede the version it is based on, even if that version came from a
     * device whose clock is ahead: updatedAt = max(now, base.updatedAt + 1).
     */
    private fun nextTimestamp(base: Note): Long = maxOf(clock.now(), base.updatedAt + 1)

    private suspend fun write(note: Note): Note {
        store.upsertNote(note)
        store.enqueue(note)
        return note
    }
}
