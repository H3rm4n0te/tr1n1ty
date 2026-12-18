package com.example.notes.ui

import com.example.notes.data.NoteRepository
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import com.example.notes.util.DispatcherProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/**
 * State holder of the notes list screen (an androidx ViewModel on the device).
 * The screen renders [uiState]; the framework calls [onCleared] when the screen is gone for good.
 */
class NotesViewModel(
    private val repository: NoteRepository,
    private val syncEngine: SyncEngine,
    private val savedState: SavedStateHandle,
    private val dispatchers: DispatcherProvider,
    autoSyncIntervalMs: Long = 0,
) {
    private val scope = CoroutineScope(SupervisorJob() + dispatchers.main)

    private val query = MutableStateFlow(savedState.get<String>(KEY_QUERY) ?: "")
    private val selected = MutableStateFlow(savedState.get<String>("selected"))
    private val syncError = MutableStateFlow<String?>(null)
    private var refreshJob: Job? = null
    private var periodicJob: Job? = null

    val uiState: StateFlow<NotesUiState> =
        combine(repository.observeNotes(), query, selected, syncEngine.isSyncing, syncError) { notes, q, sel, syncing, err ->
            val shown = if (q.isBlank()) notes else notes.filter { it.title.contains(q.trim(), ignoreCase = true) }
            NotesUiState(query = q, notes = shown, selectedNoteId = sel, isSyncing = syncing, lastSyncError = err)
        }.stateIn(scope, SharingStarted.Eagerly, NotesUiState())

    init {
        if (autoSyncIntervalMs > 0) periodicJob = syncEngine.startPeriodic(autoSyncIntervalMs)
    }

    fun onQueryChanged(newQuery: String) {
        query.value = newQuery
        savedState[KEY_QUERY] = newQuery
    }

    fun onNoteSelected(id: String?) {
        selected.value = id
        savedState[KEY_SELECTED] = id
    }

    /** Starts a sync now (e.g. pull-to-refresh). */
    fun refresh() {
        refreshJob = scope.launch {
            val r = syncEngine.sync()
            syncError.value = (r as? SyncResult.Failure)?.message
        }
    }

    fun onCleared() {
        refreshJob?.cancel()
    }

    companion object {
        const val KEY_QUERY = "query"
        const val KEY_SELECTED = "selectedNoteId"
    }
}
