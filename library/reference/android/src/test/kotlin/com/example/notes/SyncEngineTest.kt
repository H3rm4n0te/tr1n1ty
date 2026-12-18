package com.example.notes

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SyncEngineTest {
    @Test
    fun pushesLocalEditsAndPullsRemoteOnes() = runTest {
        val store = InMemoryLocalStore()
        val server = FakeRemoteApi()
        val repo = NoteRepository(store, VirtualClock(testScheduler), "dev-m", idSequence())
        val engine = SyncEngine(store, server, TestDispatchers(testScheduler))
        repo.create("Local", "from this phone")
        server.applyRemote(Note("r1", "Remote", "from the tablet", 5L, "dev-t"))

        assertEquals(SyncResult.Success(pushed = 1, pulled = 2), engine.sync())
        assertEquals(setOf("n1", "r1"), server.notes.keys)
        assertEquals(setOf("n1", "r1"), store.getAllNotes().map { it.id }.toSet())
        assertTrue(store.pendingOps().isEmpty())
    }

    @Test
    fun retriesAfterANetworkError() = runTest {
        val store = InMemoryLocalStore()
        val server = FakeRemoteApi()
        val repo = NoteRepository(store, VirtualClock(testScheduler), "dev-m", idSequence())
        val engine = SyncEngine(store, server, TestDispatchers(testScheduler))
        repo.create("Hello", "")
        server.failNext = 1
        assertTrue(engine.sync() is SyncResult.Success)
        assertEquals(1000L, testScheduler.currentTime)
        assertEquals(setOf("n1"), server.notes.keys)
    }
}
