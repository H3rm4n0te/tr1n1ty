package com.example.notes.ui

import com.example.notes.model.Note

data class NotesUiState(
    /** Text currently in the search box. */
    val query: String = "",
    /** Notes shown in the list (already filtered by the search). */
    val notes: List<Note> = emptyList(),
    val selectedNoteId: String? = null,
    val isSyncing: Boolean = false,
    /** Message of the last failed sync, or null if the last sync succeeded (or none ran yet). */
    val lastSyncError: String? = null,
)
