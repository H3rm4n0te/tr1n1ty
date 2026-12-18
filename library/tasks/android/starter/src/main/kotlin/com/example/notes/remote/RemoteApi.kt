package com.example.notes.remote

/**
 * The sync server (https://api.notes.example/v1). Bodies are JSON strings (see NoteJson).
 * Implementations perform blocking network I/O; every method may throw [java.io.IOException]
 * when the network fails (the request may or may not have reached the server).
 */
interface RemoteApi {
    /**
     * POST /changes with body {"changes":[note, ...]}. Returns {"ok":true}.
     * The server applies each note with the same last-writer-wins rule as the client
     * (ConflictResolver), so pushing the same note twice is harmless.
     */
    suspend fun push(body: String): String

    /**
     * GET /changes?after=[after]&limit=[limit]. Returns
     * {"changes":[{"seq":S,"note":{...}}, ...],"hasMore":B}: the changes with seq > [after], in
     * increasing seq order, at most [limit] of them; hasMore is true if more changes with a higher
     * seq exist. Every accepted write gets a new seq.
     */
    suspend fun pull(after: Long, limit: Int): String
}
