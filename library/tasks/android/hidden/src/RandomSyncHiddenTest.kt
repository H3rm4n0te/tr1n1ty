package hiddentests

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.NoteRepository
import com.example.notes.model.Note
import com.example.notes.sync.SyncConfig
import com.example.notes.sync.SyncEngine
import com.example.notes.sync.SyncResult
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import kotlin.random.Random

/**
 * Seeded random interleavings of local edits, writes by other devices, background syncs, latency
 * and network failures (virtual time). After the network is back and two final syncs, the local
 * store must equal the server and every local edit must have reached the server.
 */
class RandomSyncHiddenTest {
    @get:Rule val timeout: Timeout = Timeout.seconds(60)

    private val alphabet = listOf("a", "b", "Z", " ", "\\", "\"", "/", "\n", "\t", "é", "中", "😀",
        "{", "}", ",", ":", "\\u0041", "\\\\")

    private fun text(r: Random) = (0 until r.nextInt(0, 7)).joinToString("") { alphabet[r.nextInt(alphabet.size)] }

    private fun scenario(seed: Int, failures: Boolean): String? {
        var problem: String? = null
        runTest {
            val r = Random(seed * 7919 + if (failures) 1 else 0)
            val sr = Random(seed * 31 + 7)
            val store = InMemoryLocalStore()
            val server = HServer(testScheduler)
            var failRate = 0.0
            server.latency = { sr.nextLong(0, 120) }
            server.fail = {
                if (failures && sr.nextDouble() < failRate) (if (sr.nextBoolean()) Fail.BEFORE else Fail.AFTER) else Fail.NONE
            }
            val repo = NoteRepository(store, { testScheduler.currentTime }, "dev-m", ids("m"))
            val engine = SyncEngine(store, server, HDispatchers(testScheduler),
                SyncConfig(pageSize = 1 + r.nextInt(4), maxRetries = 2, initialBackoffMs = 50))
            val localWrites = ArrayList<Note>()
            val remoteIds = listOf("r1", "r2", "r3", "m1", "m2", "m3")
            repeat(80) {
                val x = r.nextInt(100)
                val live = store.getAllNotes().filter { !it.deleted }.sortedBy { it.id }
                when {
                    x < 20 -> localWrites += repo.create(text(r), text(r))
                    x < 40 -> if (live.isNotEmpty()) {
                        repo.update(live[r.nextInt(live.size)].id, text(r), text(r))?.let { localWrites += it }
                    }
                    x < 47 -> if (live.isNotEmpty()) {
                        val id = live[r.nextInt(live.size)].id
                        if (repo.delete(id)) localWrites += store.getNote(id)!!
                    }
                    x < 67 -> server.applyRemote(Note(remoteIds[r.nextInt(remoteIds.size)], text(r), text(r),
                        maxOf(0L, testScheduler.currentTime + r.nextInt(-2, 1)),
                        if (r.nextBoolean()) "dev-a" else "dev-z", r.nextInt(100) < 15))
                    x < 90 -> launch { engine.sync() }
                    else -> failRate = if (failRate > 0) 0.0 else 0.35
                }
                advanceTimeBy(r.nextLong(1, 150))
            }
            failRate = 0.0
            advanceUntilIdle()
            engine.sync()
            val last = engine.sync()
            problem = when {
                last !is SyncResult.Success -> "final sync failed: $last"
                store.pendingOps().isNotEmpty() -> "pending ops left after final sync: ${store.pendingOps().size}"
                else -> {
                    val ids = (server.notes.keys + store.getAllNotes().map { it.id }).sorted()
                    ids.firstNotNullOfOrNull { id ->
                        val l = store.getNote(id); val s = server.notes[id]
                        if (l != s) "note $id differs: local=$l server=$s" else null
                    } ?: localWrites.firstNotNullOfOrNull { w ->
                        if (newer(w, server.notes[w.id])) "local edit never reached the server: $w" else null
                    } ?: if (store.getCursor() != server.seq) "cursor ${store.getCursor()} != last seq ${server.seq}" else null
                }
            }
        }
        return problem
    }

    private fun runSeeds(failures: Boolean) {
        for (seed in 1..50) {
            val p = try { scenario(seed, failures) } catch (e: Throwable) { "exception: $e" }
            if (p != null) fail("seed $seed (failures=$failures): $p")
        }
    }

    @Test
    fun randomNoFailures() = runSeeds(false)

    @Test
    fun randomWithFailures() = runSeeds(true)
}
