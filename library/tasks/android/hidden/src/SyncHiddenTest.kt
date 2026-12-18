package hiddentests

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.SyncConfig
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import com.example.notes.ui.NotesViewModel
import com.example.notes.ui.SavedStateHandle
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout

class SyncHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(20)

    @Test
    fun editDuringPushIsKept() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler).apply { latency = { if (it == "push") 1000 else 0 } }
        val repo = NoteRepository(store, { testScheduler.currentTime }, "dev-m", ids())
        val engine = SyncEngine(store, server, HDispatchers(testScheduler))
        val a = repo.create("A", "first")
        val job = launch { engine.sync() }
        advanceTimeBy(500)
        runCurrent()
        assertEquals("push should be in flight", 1, server.pushCount())
        val a2 = repo.update(a.id, "A", "second")!!
        val b = repo.create("B", "made during the sync")
        job.join()
        assertEquals("edits made during the push must stay queued", listOf(a2, b), store.pendingOps().map { it.note })
        assertEquals(a2, store.getNote(a.id))
        assertTrue(engine.sync() is SyncResult.Success)
        assertEquals(a2, server.notes[a.id])
        assertEquals(b, server.notes[b.id])
        assertTrue(store.pendingOps().isEmpty())
    }

    @Test
    fun paginationNoGaps() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler)
        for (i in 1..7) server.applyRemote(Note("r$i", "remote $i", "", i * 10L, "dev-a"))
        val engine = SyncEngine(store, server, HDispatchers(testScheduler), SyncConfig(pageSize = 2))
        assertEquals(SyncResult.Success(pushed = 0, pulled = 7), engine.sync())
        assertEquals((1..7).map { "r$it" }.toSet(), store.getAllNotes().map { it.id }.toSet())
        assertEquals(7L, store.getCursor())
        assertEquals(listOf(0L, 2L, 4L, 6L), server.calls.filter { it.kind == "pull" }.map { it.after })
        assertTrue(server.calls.all { it.kind != "pull" || it.limit == 2 })
        server.applyRemote(Note("r8", "remote 8", "", 80L, "dev-a"))
        server.calls.clear()
        assertEquals(SyncResult.Success(pushed = 0, pulled = 1), engine.sync())
        assertEquals(listOf(7L), server.calls.map { it.after })
        assertEquals(8, store.getAllNotes().size)
    }

    @Test
    fun cursorResumeAfterFailure() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler)
        for (i in 1..5) server.applyRemote(Note("r$i", "remote $i", "", i * 10L, "dev-a"))
        var broken = true
        server.fail = { c -> if (broken && c.kind == "pull" && c.after >= 2) Fail.BEFORE else Fail.NONE }
        val engine = SyncEngine(store, server, HDispatchers(testScheduler),
            SyncConfig(pageSize = 2, maxRetries = 1, initialBackoffMs = 100))
        assertTrue(engine.sync() is SyncResult.Failure)
        assertEquals(2L, store.getCursor())
        assertEquals(setOf("r1", "r2"), store.getAllNotes().map { it.id }.toSet())
        broken = false
        server.calls.clear()
        assertEquals(SyncResult.Success(pushed = 0, pulled = 3), engine.sync())
        assertEquals(2L, server.calls.first().after)
        assertEquals(5, store.getAllNotes().size)
        assertEquals(5L, store.getCursor())
    }

    @Test
    fun backoffSchedule() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler).apply { fail = { Fail.BEFORE } }
        val d = HDispatchers(testScheduler)
        val repo = NoteRepository(store, { testScheduler.currentTime }, "dev-m", ids())
        val engine = SyncEngine(store, server, d)
        repo.create("offline", "")
        var t0 = testScheduler.currentTime
        assertTrue(engine.sync() is SyncResult.Failure)
        assertEquals(listOf(0L, 1000L, 3000L, 7000L, 15000L), server.calls.map { it.time - t0 })
        assertEquals(1, store.pendingOps().size)

        server.calls.clear()
        t0 = testScheduler.currentTime
        val e2 = SyncEngine(store, server, d, SyncConfig(maxRetries = 2, initialBackoffMs = 250))
        assertTrue(e2.sync() is SyncResult.Failure)
        assertEquals(listOf(0L, 250L, 750L), server.calls.map { it.time - t0 })

        server.calls.clear()
        var n = 0
        server.fail = { if (n++ < 2) Fail.BEFORE else Fail.NONE }
        t0 = testScheduler.currentTime
        assertEquals(SyncResult.Success(pushed = 1, pulled = 1), engine.sync())
        assertEquals(listOf("push" to 0L, "push" to 1000L, "push" to 3000L, "pull" to 3000L),
            server.calls.map { it.kind to it.time - t0 })
        assertTrue(store.pendingOps().isEmpty())
    }

    @Test
    fun remoteCallsOnIo() = runTest {
        val store = InMemoryLocalStore()
        val server = HServer(testScheduler)
        val d = HDispatchers(testScheduler)
        val repo = NoteRepository(store, { testScheduler.currentTime }, "dev-m", ids())
        val engine = SyncEngine(store, server, d, SyncConfig(pageSize = 1))
        repo.create("a", "")
        server.applyRemote(Note("r1", "r", "", 1, "dev-a"))
        assertTrue(engine.sync() is SyncResult.Success)
        val vm = NotesViewModel(repo, engine, SavedStateHandle(), d)
        repo.create("b", "")
        vm.refresh()
        advanceTimeBy(10_000)
        runCurrent()
        vm.onCleared()
        assertTrue("expected >= 5 calls, got ${server.calls.size}", server.calls.size >= 5)
        server.calls.forEach { assertTrue("${it.kind} ran on ${it.interceptor}", it.interceptor === d.io) }
    }
}
