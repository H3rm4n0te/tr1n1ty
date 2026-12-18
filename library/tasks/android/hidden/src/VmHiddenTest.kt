package hiddentests

import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.SyncEngine
import com.example.notes.ui.NotesViewModel
import com.example.notes.ui.SavedStateHandle
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.TestCoroutineScheduler
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout

class VmHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(20)

    private class Env(scope: TestScope, saved: SavedStateHandle = SavedStateHandle()) {
        val store = CountingStore()
        val server = HServer(scope.testScheduler)
        val d = HDispatchers(scope.testScheduler)
        val repo = NoteRepository(store, { scope.testScheduler.currentTime }, "dev-m", ids("m"))
        val engine = SyncEngine(store, server, d)
        val saved = saved
        val vm by lazy { NotesViewModel(repo, engine, saved, d) }
    }

    // The two leak tests drive a bare scheduler instead of runTest: a leaked endless loop would make
    // runTest's final clean-up spin forever.
    private class Manual {
        val sch = TestCoroutineScheduler()
        val store = CountingStore()
        val server = HServer(sch)
        val d = HDispatchers(sch)
        val repo = NoteRepository(store, { sch.currentTime }, "dev-m", ids("m"))
        val vm = NotesViewModel(repo, SyncEngine(store, server, d), SavedStateHandle(), d, 60_000)
        fun advance(ms: Long) { sch.advanceTimeBy(ms); sch.runCurrent() }
    }

    @Test
    fun clearedStopsPeriodicSync() {
        val e = Manual()
        e.sch.runCurrent()
        e.advance(59_999)
        assertEquals("no sync before the first interval", 0, e.server.pullCount())
        e.advance(1)
        assertEquals("first periodic sync at 60 s", 1, e.server.pullCount())
        e.advance(60_000)
        assertEquals("second periodic sync at 120 s", 2, e.server.pullCount())
        e.vm.onCleared()
        e.sch.runCurrent()
        e.advance(600_000)
        assertEquals("sync must stop after onCleared", 2, e.server.pullCount())
        assertEquals(0, e.server.pushCount())
    }

    @Test
    fun clearedReleasesObservers() {
        val e = Manual()
        e.sch.runCurrent()
        assertTrue("view model should observe the store", e.store.activeObservers >= 1)
        e.vm.onCleared()
        e.sch.runCurrent()
        assertEquals("store observers left after onCleared", 0, e.store.activeObservers)
        val searches = e.store.searchStarted.size
        runBlocking { e.repo.create("after clear", "") }
        e.sch.runCurrent()
        e.advance(1_000)
        assertEquals(searches, e.store.searchStarted.size)
    }

    @Test
    fun restoreInitialState() = runTest {
        val saved = SavedStateHandle(mapOf(NotesViewModel.KEY_QUERY to "milk", NotesViewModel.KEY_SELECTED to "n2"))
        val e = Env(this, saved)
        val first = e.vm.uiState.value
        assertEquals("milk", first.query)
        assertEquals("n2", first.selectedNoteId)
        runCurrent()
        assertEquals("milk", e.vm.uiState.value.query)
        assertEquals("n2", e.vm.uiState.value.selectedNoteId)
        e.vm.onNoteSelected(null)
        assertNull(e.saved.get<String>(NotesViewModel.KEY_SELECTED))
        e.vm.onNoteSelected("n3")
        runCurrent()
        assertEquals("n3", e.vm.uiState.value.selectedNoteId)
        assertEquals("n3", e.saved.get<String>(NotesViewModel.KEY_SELECTED))
        e.vm.onCleared()
    }

    @Test
    fun restoreFiltersImmediately() = runTest {
        val e = Env(this, SavedStateHandle(mapOf(NotesViewModel.KEY_QUERY to "milk")))
        e.store.upsertNote(Note("n1", "Milk run", "", 30, "dev-a"))
        e.store.upsertNote(Note("n2", "Errands", "buy MILK", 20, "dev-a"))
        e.store.upsertNote(Note("n3", "Bank", "", 10, "dev-a"))
        e.store.upsertNote(Note("n4", "milk (old)", "", 40, "dev-a", deleted = true))
        e.vm
        runCurrent()
        assertEquals(listOf("n1", "n2"), e.vm.uiState.value.notes.map { it.id })
        e.vm.onCleared()
    }
}
