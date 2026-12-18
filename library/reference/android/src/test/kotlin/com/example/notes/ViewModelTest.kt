package com.example.notes

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import com.example.notes.sync.SyncConfig
import com.example.notes.sync.SyncEngine
import com.example.notes.ui.NotesViewModel
import com.example.notes.ui.SavedStateHandle
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

class ViewModelTest {
    @Test
    fun showsNotesAndRemembersSelection() = runTest {
        val store = InMemoryLocalStore()
        val repo = NoteRepository(store, VirtualClock(testScheduler), "dev-m", idSequence())
        val dispatchers = TestDispatchers(testScheduler)
        val saved = SavedStateHandle()
        val vm = NotesViewModel(repo, SyncEngine(store, FakeRemoteApi(), dispatchers), saved, dispatchers)
        repo.create("Alpha", "")
        runCurrent()
        assertEquals(listOf("Alpha"), vm.uiState.value.notes.map { it.title })
        vm.onNoteSelected("n1")
        runCurrent()
        assertEquals("n1", vm.uiState.value.selectedNoteId)
        assertEquals("n1", saved.get<String>(NotesViewModel.KEY_SELECTED))
        vm.onCleared()
    }

    @Test
    fun reportsSyncFailure() = runTest {
        val store = InMemoryLocalStore()
        val server = FakeRemoteApi().apply { failNext = 1 }
        val dispatchers = TestDispatchers(testScheduler)
        val repo = NoteRepository(store, VirtualClock(testScheduler), "dev-m", idSequence())
        val engine = SyncEngine(store, server, dispatchers, SyncConfig(maxRetries = 0))
        val vm = NotesViewModel(repo, engine, SavedStateHandle(), dispatchers)
        repo.create("Alpha", "")
        vm.refresh()
        runCurrent()
        assertNotNull(vm.uiState.value.lastSyncError)
        vm.onCleared()
    }
}
