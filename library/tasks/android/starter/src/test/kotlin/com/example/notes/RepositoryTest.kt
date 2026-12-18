package com.example.notes

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

class RepositoryTest {
    @Test
    fun editsAreStoredAndQueued() = runTest {
        val store = InMemoryLocalStore()
        val repo = NoteRepository(store, VirtualClock(testScheduler), "dev-m", idSequence())
        val a = repo.create("Groceries", "milk")
        advanceTimeBy(10)
        val b = repo.create("Work", "report")
        advanceTimeBy(10)
        repo.update(a.id, "Groceries", "milk, eggs")
        assertEquals(listOf("n1", "n2"), repo.observeNotes().first().map { it.id })
        assertEquals(listOf(1L, 2L, 3L), store.pendingOps().map { it.opId })
        assertEquals(20L, store.getNote("n1")!!.updatedAt)
        repo.delete(b.id)
        assertEquals(listOf("n1"), repo.observeNotes().first().map { it.id })
        assertNull(repo.get(b.id))
        assertFalse(repo.delete(b.id))
    }
}
