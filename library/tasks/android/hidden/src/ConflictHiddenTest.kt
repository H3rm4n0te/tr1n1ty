package hiddentests

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.ConflictResolver
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout

class ConflictHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(20)

    private fun n(t: Long, by: String, del: Boolean = false, title: String = "x") = Note("id", title, "", t, by, del)

    @Test
    fun tieBrokenByDevice() {
        assertTrue(ConflictResolver.wins(n(5, "dev-z"), n(5, "dev-a")))
        assertFalse(ConflictResolver.wins(n(5, "dev-a"), n(5, "dev-z")))
        assertFalse(ConflictResolver.wins(n(5, "dev-a"), n(5, "dev-a")))
        assertTrue(ConflictResolver.wins(n(6, "a"), n(5, "z")))
        assertFalse(ConflictResolver.wins(n(4, "z"), n(5, "a")))
        assertTrue(ConflictResolver.wins(n(5, "dev-b", del = true), n(5, "dev-a")))
        assertFalse(ConflictResolver.wins(n(5, "dev-a", del = true), n(5, "dev-b")))
        assertTrue(ConflictResolver.wins(n(1, "a"), null))
        assertEquals(n(9, "dev-m", title = "local"), ConflictResolver.resolve(n(9, "dev-m", title = "local"), n(9, "dev-c")))
        assertEquals(n(9, "dev-p"), ConflictResolver.resolve(n(9, "dev-m", title = "local"), n(9, "dev-p")))
        assertEquals(n(3, "a"), ConflictResolver.resolve(null, n(3, "a")))
    }

    @Test
    fun tieConvergesThroughSync() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler)
        val repo = NoteRepository(store, { testScheduler.currentTime }, "dev-m", ids())
        val engine = SyncEngine(store, server, HDispatchers(testScheduler))
        advanceTimeBy(100)
        val a = repo.create("mine", "")
        assertTrue(engine.sync() is SyncResult.Success)
        // Another device writes the same note in the same millisecond.
        assertTrue(server.applyRemote(Note(a.id, "theirs z", "", a.updatedAt, "dev-z")))
        assertFalse(server.applyRemote(Note(a.id, "theirs a", "", a.updatedAt, "dev-a")))
        assertTrue(engine.sync() is SyncResult.Success)
        assertEquals(server.notes[a.id], store.getNote(a.id))
        // Same millisecond, local device wins against "dev-c".
        val b = repo.create("b", "")
        server.applyRemote(Note(b.id, "theirs c", "", b.updatedAt, "dev-c"))
        assertTrue(engine.sync() is SyncResult.Success)
        assertEquals(b, server.notes[b.id])
        assertEquals(b, store.getNote(b.id))
    }
}
