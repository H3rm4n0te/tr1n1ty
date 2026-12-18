package com.example.notes.data

import com.example.notes.model.Note
import com.example.notes.model.PendingOp
import kotlinx.coroutines.flow.Flow

/**
 * The app's local database (Room on the device; [InMemoryLocalStore] here).
 * All methods are safe to call from any thread.
 */
interface LocalStore {
    /** Emits the full list of stored notes (tombstones included) now and after every change. */
    fun observeNotes(): Flow<List<Note>>

    suspend fun getNote(id: String): Note?

    /** All stored notes, tombstones included. */
    suspend fun getAllNotes(): List<Note>

    /** Inserts or replaces the note with the same id. */
    suspend fun upsertNote(note: Note)

    /**
     * Notes that are not deleted and whose title or body contains [query], ignoring case, sorted by
     * updatedAt descending, then id ascending. A blank query matches every non-deleted note.
     */
    suspend fun search(query: String): List<Note>

    /** Appends a pending operation for [note]; returns its opId (1, 2, 3, ... in creation order). */
    suspend fun enqueue(note: Note): Long

    /** Pending operations in opId order. */
    suspend fun pendingOps(): List<PendingOp>

    /** Removes the pending operations with these opIds (unknown ids are ignored). */
    suspend fun removeOps(opIds: Collection<Long>)

    /** Removes every pending operation. */
    suspend fun clearPending()

    /** Last change-feed seq applied locally (0 = nothing pulled yet). */
    suspend fun getCursor(): Long

    suspend fun setCursor(seq: Long)
}
