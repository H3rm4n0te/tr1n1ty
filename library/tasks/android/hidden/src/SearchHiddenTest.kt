package hiddentests

import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.SyncEngine
import com.example.notes.ui.NotesViewModel
import com.example.notes.ui.SavedStateHandle
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout

class SearchHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(20)

    private class Env(scope: TestScope) {
        val store = CountingStore()
        val saved = SavedStateHandle()
        val d = HDispatchers(scope.testScheduler)
        val repo = NoteRepository(store, { scope.testScheduler.currentTime }, "dev-m", ids("m"))
        val vm: NotesViewModel

        init {
            kotlinx.coroutines.runBlocking {
                store.upsertNote(Note("n1", "apple", "", 3, "dev-a"))
                store.upsertNote(Note("n2", "apricot", "", 2, "dev-a"))
                store.upsertNote(Note("n3", "banana", "", 1, "dev-a"))
            }
            vm = NotesViewModel(repo, SyncEngine(store, HServer(scope.testScheduler), d), saved, d)
        }

        fun shown() = vm.uiState.value.notes.map { it.id }
        fun nonBlankSearches() = store.searchStarted.filter { it.isNotBlank() }
    }

    private val all = listOf("n1", "n2", "n3")

    @Test
    fun queryShownImmediately() = runTest {
        val e = Env(this)
        runCurrent()
        assertEquals(all, e.shown())
        e.vm.onQueryChanged("ap")
        assertEquals("ap", e.vm.uiState.value.query)
        assertEquals("ap", e.saved.get<String>(NotesViewModel.KEY_QUERY))
        e.vm.onQueryChanged("apr")
        assertEquals("apr", e.vm.uiState.value.query)
        assertEquals("apr", e.saved.get<String>(NotesViewModel.KEY_QUERY))
        e.vm.onCleared()
    }

    @Test
    fun debounce300() = runTest {
        val e = Env(this)
        runCurrent()
        e.vm.onQueryChanged("a")
        advanceTimeBy(100); runCurrent()
        e.vm.onQueryChanged("ap")
        advanceTimeBy(100); runCurrent()
        e.vm.onQueryChanged("apr")
        advanceTimeBy(299); runCurrent()
        assertEquals("list must not change before 300 ms of quiet", all, e.shown())
        assertEquals(emptyList<String>(), e.nonBlankSearches())
        advanceTimeBy(1); runCurrent()
        assertEquals(listOf("n2"), e.shown())
        assertEquals(listOf("apr"), e.nonBlankSearches())
        e.vm.onQueryChanged("B")
        advanceTimeBy(300); runCurrent()
        assertEquals(listOf("n3"), e.shown())
        assertEquals(listOf("apr", "B"), e.nonBlankSearches())
        e.vm.onCleared()
    }

    @Test
    fun blankAppliesImmediately() = runTest {
        val e = Env(this)
        runCurrent()
        e.vm.onQueryChanged("ban")
        advanceTimeBy(300); runCurrent()
        assertEquals(listOf("n3"), e.shown())
        e.vm.onQueryChanged("")
        runCurrent()
        assertEquals("blank query must apply without waiting", all, e.shown())
        e.vm.onQueryChanged("zz")
        advanceTimeBy(100); runCurrent()
        assertEquals(all, e.shown())
        e.vm.onQueryChanged("  ")
        runCurrent()
        assertEquals(all, e.shown())
        advanceTimeBy(1000); runCurrent()
        assertEquals("pending query must be cancelled by the blank one", all, e.shown())
        assertEquals(listOf("ban"), e.nonBlankSearches())
        e.vm.onCleared()
    }

    @Test
    fun staleResultNeverShown() = runTest {
        val e = Env(this)
        e.store.searchDelay = { if (it.isBlank()) 0L else 500L }
        val seen = ArrayList<List<String>>()
        backgroundScope.launch(UnconfinedTestDispatcher(testScheduler)) {
            e.vm.uiState.collect { s -> seen.add(s.notes.map { it.id }) }
        }
        runCurrent()
        assertEquals(all, e.shown())
        e.vm.onQueryChanged("ap")          // applied at 300, its search would finish at 800
        advanceTimeBy(400); runCurrent()
        e.vm.onQueryChanged("ban")         // applied at 700 -> the "ap" search must be cancelled
        advanceTimeBy(450); runCurrent()   // t = 850
        assertEquals(all, e.shown())
        assertFalse("search for 'ap' must have been cancelled", "ap" in e.store.searchCompleted)
        advanceTimeBy(350); runCurrent()   // t = 1200
        assertEquals(listOf("n3"), e.shown())
        assertFalse("stale result shown: $seen", seen.any { it == listOf("n1", "n2") })
        e.vm.onCleared()
    }

    @Test
    fun storeChangeResearch() = runTest {
        val e = Env(this)
        runCurrent()
        e.vm.onQueryChanged("ap")
        advanceTimeBy(300); runCurrent()
        assertEquals(listOf("n1", "n2"), e.shown())
        val pie = e.repo.create("Shopping", "APple pie")
        runCurrent()
        assertEquals(listOf(pie.id, "n1", "n2"), e.shown())
        e.repo.delete("n1")
        runCurrent()
        assertEquals(listOf(pie.id, "n2"), e.shown())
        val split = e.repo.update("n3", "banana", "with apple")!!
        runCurrent()
        assertEquals("tie on updatedAt -> id order", 300L, split.updatedAt)
        assertEquals(listOf(pie.id, "n3", "n2"), e.shown())
        e.vm.onCleared()
    }
}
