package com.example.notes.sync

import com.example.notes.data.LocalStore
import com.example.notes.json.JsonException
import com.example.notes.json.NoteJson
import com.example.notes.model.Note
import com.example.notes.remote.RemoteApi
import com.example.notes.util.DispatcherProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.IOException

data class SyncConfig(
    /** `limit` used for every pull request. */
    val pageSize: Int = 50,
    /** Retries after the first failed attempt of one request. */
    val maxRetries: Int = 4,
    /** Wait before the first retry; doubles for every further retry of the same request. */
    val initialBackoffMs: Long = 1_000,
)

sealed class SyncResult {
    /** [pushed] = notes sent in the push, [pulled] = changes received from the change feed. */
    data class Success(val pushed: Int, val pulled: Int) : SyncResult()
    data class Failure(val message: String) : SyncResult()
}

/**
 * Two-way sync: push pending local operations, then pull the server's change feed and merge it
 * into the local store with [ConflictResolver].
 */
class SyncEngine(
    private val store: LocalStore,
    private val api: RemoteApi,
    private val dispatchers: DispatcherProvider,
    private val config: SyncConfig = SyncConfig(),
) {
    private val mutex = Mutex()
    private val _isSyncing = MutableStateFlow(false)

    /** True while a sync() call is running. */
    val isSyncing: StateFlow<Boolean> = _isSyncing.asStateFlow()

    /** Runs one sync. Calls never overlap: a second caller waits for the running sync to finish. */
    suspend fun sync(): SyncResult = mutex.withLock {
        _isSyncing.value = true
        try {
            val pushed = push()
            val pulled = pull()
            SyncResult.Success(pushed, pulled)
        } catch (e: IOException) {
            SyncResult.Failure("network error: ${e.message}")
        } catch (e: JsonException) {
            SyncResult.Failure("bad server response: ${e.message}")
        } finally {
            _isSyncing.value = false
        }
    }

    /** Syncs every [intervalMs] in the background. */
    fun startPeriodic(intervalMs: Long): Job =
        CoroutineScope(SupervisorJob() + dispatchers.io).launch {
            while (isActive) {
                delay(intervalMs)
                sync()
            }
        }

    private suspend fun push(): Int {
        val ops = store.pendingOps()
        if (ops.isEmpty()) return 0
        val body = NoteJson.encodePush(ops.map { it.note })
        withRetry { api.push(body) }
        store.clearPending()
        return ops.size
    }

    private suspend fun pull(): Int {
        var cursor = store.getCursor()
        var received = 0
        while (true) {
            val body = withRetry { api.pull(cursor, config.pageSize) }
            val page = NoteJson.decodePage(body)
            for (change in page.changes) {
                apply(change.note)
                received++
            }
            if (page.changes.isNotEmpty()) {
                cursor = page.changes.last().seq + 1
                store.setCursor(cursor)
            }
            if (!page.hasMore) break
        }
        return received
    }

    private suspend fun apply(remote: Note) {
        val local = store.getNote(remote.id)
        if (ConflictResolver.wins(remote, local)) store.upsertNote(remote)
    }

    private suspend fun <T> withRetry(block: suspend () -> T): T {
        var attempt = 0
        while (true) {
            try {
                return block()
            } catch (e: IOException) {
                if (attempt >= config.maxRetries) throw e
                attempt++
                delay(config.initialBackoffMs * attempt)
            }
        }
    }
}
