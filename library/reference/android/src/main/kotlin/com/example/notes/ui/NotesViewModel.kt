package com.example.notes.ui

import com.example.notes.data.NoteRepository
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import com.example.notes.util.DispatcherProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.mapLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * State holder of the notes list screen (an androidx ViewModel on the device).
 * The screen renders [uiState]; the framework calls [onCleared] when the screen is gone for good.
 */
@OptIn(ExperimentalCoroutinesApi::class)
class NotesViewModel(
    private val repository: NoteRepository,
    private val syncEngine: SyncEngine,
    private val savedState: SavedStateHandle,
    private val dispatchers: DispatcherProvider,
    autoSyncIntervalMs: Long = 0,
) {
    private val scope = CoroutineScope(SupervisorJob() + dispatchers.main)

    private val restoredQuery = savedState.get<String>(KEY_QUERY) ?: ""
    private val _uiState = MutableStateFlow(
        NotesUiState(query = restoredQuery, selectedNoteId = savedState.get<String>(KEY_SELECTED))
    )
    val uiState: StateFlow<NotesUiState> = _uiState.asStateFlow()

    /** The query the list is filtered by (debounced copy of the search box). */
    private val appliedQuery = MutableStateFlow(restoredQuery)
    private var debounceJob: Job? = null

    init {
        scope.launch {
            combine(repository.observeNotes(), appliedQuery) { _, q -> q }
                .mapLatest { q -> repository.search(q) }
                .collect { list -> _uiState.update { it.copy(notes = list) } }
        }
        scope.launch {
            syncEngine.isSyncing.collect { s -> _uiState.update { it.copy(isSyncing = s) } }
        }
        if (autoSyncIntervalMs > 0) {
            scope.launch {
                while (true) {
                    delay(autoSyncIntervalMs)
                    runSync()
                }
            }
        }
    }

    fun onQueryChanged(newQuery: String) {
        savedState[KEY_QUERY] = newQuery
        _uiState.update { it.copy(query = newQuery) }
        debounceJob?.cancel()
        if (newQuery.isBlank()) {
            appliedQuery.value = newQuery
        } else {
            debounceJob = scope.launch {
                delay(SEARCH_DEBOUNCE_MS)
                appliedQuery.value = newQuery
            }
        }
    }

    fun onNoteSelected(id: String?) {
        savedState[KEY_SELECTED] = id
        _uiState.update { it.copy(selectedNoteId = id) }
    }

    /** Starts a sync now (e.g. pull-to-refresh). */
    fun refresh() {
        scope.launch { runSync() }
    }

    private suspend fun runSync() {
        val r = syncEngine.sync()
        _uiState.update { it.copy(lastSyncError = (r as? SyncResult.Failure)?.message) }
    }

    fun onCleared() {
        scope.cancel()
    }

    companion object {
        const val KEY_QUERY = "query"
        const val KEY_SELECTED = "selectedNoteId"
        const val SEARCH_DEBOUNCE_MS = 300L
    }
}
