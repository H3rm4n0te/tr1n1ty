package com.example.notes.model

/**
 * A note as stored locally and on the server.
 *
 * [updatedAt] (milliseconds) and [updatedBy] (device id) identify the write that produced this
 * version. Deleted notes are kept as tombstones (`deleted = true`) so that deletions sync like
 * any other write.
 */
data class Note(
    val id: String,
    val title: String,
    val body: String,
    val updatedAt: Long,
    val updatedBy: String,
    val deleted: Boolean = false,
)

/** A local write that has not been confirmed by the server yet. [opId]s increase in creation order. */
data class PendingOp(val opId: Long, val note: Note)

/** One entry of the server's change feed. [seq] values are unique and increase. */
data class RemoteChange(val seq: Long, val note: Note)

/** One page of the server's change feed. */
data class ChangePage(val changes: List<RemoteChange>, val hasMore: Boolean)
