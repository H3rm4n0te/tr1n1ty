package com.example.notes.sync

import com.example.notes.model.Note

/**
 * Last-writer-wins conflict rule shared by the app and the server.
 *
 * A version A is newer than B if A.updatedAt > B.updatedAt, or the timestamps are equal and
 * A.updatedBy > B.updatedBy (String.compareTo). Versions with equal updatedAt and updatedBy are
 * the same write. Tombstones (deleted = true) follow the same rule as any other version.
 */
object ConflictResolver {
    /** True if [candidate] must replace [current] (always true when there is no current version). */
    fun wins(candidate: Note, current: Note?): Boolean {
        if (current == null) return true
        if (candidate.updatedAt != current.updatedAt) return candidate.updatedAt > current.updatedAt
        return candidate.updatedBy > current.updatedBy
    }

    /** The version that must be stored locally after receiving [remote]. */
    fun resolve(local: Note?, remote: Note): Note = if (wins(remote, local)) remote else local!!
}
