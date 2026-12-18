package hiddentests

import com.example.notes.data.InMemoryLocalStore
import com.example.notes.data.LocalStore
import com.example.notes.model.Note
import com.example.notes.remote.RemoteApi
import com.example.notes.util.DispatcherProvider
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.onCompletion
import kotlinx.coroutines.flow.onStart
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestCoroutineScheduler
import org.junit.runner.Description
import org.junit.runner.JUnitCore
import org.junit.runner.notification.Failure
import org.junit.runner.notification.RunListener
import java.io.IOException
import kotlin.coroutines.ContinuationInterceptor

// ---------------------------------------------------------------- strict JSON (server side)
class HJsonError(msg: String) : Exception(msg)

object HJson {
    fun parse(s: String): Any? {
        val p = P(s); p.ws(); val v = p.value(); p.ws()
        if (p.i != s.length) throw HJsonError("trailing data")
        return v
    }

    fun write(v: Any?): String = StringBuilder().also { w(it, v) }.toString()

    private fun w(sb: StringBuilder, v: Any?) {
        when (v) {
            null -> sb.append("null")
            is String -> str(sb, v)
            is Boolean, is Int, is Long -> sb.append(v)
            is Map<*, *> -> {
                sb.append('{'); var f = true
                for ((k, x) in v) { if (!f) sb.append(','); f = false; str(sb, k as String); sb.append(':'); w(sb, x) }
                sb.append('}')
            }
            is List<*> -> { sb.append('['); v.forEachIndexed { i, x -> if (i > 0) sb.append(','); w(sb, x) }; sb.append(']') }
            else -> throw HJsonError("type")
        }
    }

    // Escapes like many production servers: non-ASCII as \uXXXX, '/' as \/.
    private fun str(sb: StringBuilder, s: String) {
        sb.append('"')
        for (c in s) when {
            c == '"' -> sb.append("\\\"")
            c == '\\' -> sb.append("\\\\")
            c == '/' -> sb.append("\\/")
            c == '\n' -> sb.append("\\n")
            c == '\t' -> sb.append("\\t")
            c.code < 0x20 || c.code > 0x7e -> sb.append("\\u").append(String.format("%04X", c.code))
            else -> sb.append(c)
        }
        sb.append('"')
    }

    private class P(val s: String) {
        var i = 0
        fun ws() { while (i < s.length && s[i] in " \t\r\n") i++ }
        fun ch(): Char = if (i < s.length) s[i] else throw HJsonError("eof")
        fun value(): Any? = when (ch()) {
            '{' -> { i++; val m = LinkedHashMap<String, Any?>(); ws()
                if (ch() == '}') { i++; m } else {
                    while (true) { ws(); val k = string(); ws(); if (ch() != ':') throw HJsonError(":"); i++; ws()
                        m[k] = value(); ws(); val c = ch(); i++
                        if (c == '}') break; if (c != ',') throw HJsonError(",") }
                    m } }
            '[' -> { i++; val l = ArrayList<Any?>(); ws()
                if (ch() == ']') { i++; l } else {
                    while (true) { ws(); l.add(value()); ws(); val c = ch(); i++
                        if (c == ']') break; if (c != ',') throw HJsonError(",") }
                    l } }
            '"' -> string()
            't' -> lit("true", true)
            'f' -> lit("false", false)
            'n' -> lit("null", null)
            else -> num()
        }
        fun lit(w: String, v: Any?): Any? { if (!s.startsWith(w, i)) throw HJsonError("lit"); i += w.length; return v }
        fun num(): Any {
            val st = i
            while (i < s.length && (s[i].isDigit() || s[i] in "+-.eE")) i++
            val t = s.substring(st, i)
            return t.toLongOrNull() ?: t.toDoubleOrNull() ?: throw HJsonError("num '$t'")
        }
        fun string(): String {
            if (ch() != '"') throw HJsonError("string expected"); i++
            val sb = StringBuilder()
            while (true) {
                val c = ch(); i++
                when {
                    c == '"' -> return sb.toString()
                    c.code < 0x20 -> throw HJsonError("raw control char")
                    c != '\\' -> sb.append(c)
                    else -> {
                        val e = ch(); i++
                        when (e) {
                            '"' -> sb.append('"'); '\\' -> sb.append('\\'); '/' -> sb.append('/')
                            'b' -> sb.append('\b'); 'f' -> sb.append('\u000C'); 'n' -> sb.append('\n')
                            'r' -> sb.append('\r'); 't' -> sb.append('\t')
                            'u' -> { if (i + 4 > s.length) throw HJsonError("\\u"); sb.append(s.substring(i, i + 4).toInt(16).toChar()); i += 4 }
                            else -> throw HJsonError("escape")
                        }
                    }
                }
            }
        }
    }
}

fun noteMap(n: Note): Map<String, Any?> = linkedMapOf("id" to n.id, "title" to n.title, "body" to n.body,
    "updatedAt" to n.updatedAt, "updatedBy" to n.updatedBy, "deleted" to n.deleted)

fun noteOf(m: Map<*, *>): Note = Note(
    m["id"] as String, m["title"] as String, m["body"] as String,
    (m["updatedAt"] as Number).toLong(), m["updatedBy"] as String, m["deleted"] as Boolean)

/** Last-writer-wins, independent of the code under test. */
fun newer(a: Note, b: Note?): Boolean =
    b == null || a.updatedAt > b.updatedAt || (a.updatedAt == b.updatedAt && a.updatedBy > b.updatedBy)

enum class Fail { NONE, BEFORE, AFTER }

class Call(val kind: String, val time: Long, val after: Long, val limit: Int, val interceptor: Any?)

/** Sync server with LWW, a change feed, latency and failure injection. */
class HServer(private val scheduler: TestCoroutineScheduler) : RemoteApi {
    val notes = LinkedHashMap<String, Note>()
    val feed = ArrayList<Pair<Long, Note>>()
    val calls = ArrayList<Call>()
    var latency: (String) -> Long = { 0L }
    var fail: (Call) -> Fail = { Fail.NONE }
    var seq = 0L
        private set

    fun applyRemote(n: Note): Boolean {
        if (!newer(n, notes[n.id])) return false
        notes[n.id] = n
        feed.add(++seq to n)
        return true
    }

    private suspend fun begin(kind: String, after: Long, limit: Int): Call {
        val c = Call(kind, scheduler.currentTime, after, limit, currentCoroutineContext()[ContinuationInterceptor])
        calls.add(c)
        val l = latency(kind)
        if (l > 0) delay(l)
        return c
    }

    override suspend fun push(body: String): String {
        val c = begin("push", -1, -1)
        val f = fail(c)
        if (f == Fail.BEFORE) throw IOException("connection reset")
        val root = try { HJson.parse(body) as Map<*, *> } catch (e: Exception) { throw IllegalStateException("server: bad push body: $e") }
        (root["changes"] as List<*>).forEach { applyRemote(noteOf(it as Map<*, *>)) }
        if (f == Fail.AFTER) throw IOException("response lost")
        return HJson.write(mapOf("ok" to true))
    }

    override suspend fun pull(after: Long, limit: Int): String {
        val c = begin("pull", after, limit)
        if (fail(c) != Fail.NONE) throw IOException("timeout")
        val newer = feed.filter { it.first > after }
        return HJson.write(mapOf(
            "changes" to newer.take(limit).map { mapOf("seq" to it.first, "note" to noteMap(it.second)) },
            "hasMore" to (newer.size > limit)))
    }

    fun pushCount() = calls.count { it.kind == "push" }
    fun pullCount() = calls.count { it.kind == "pull" }
}

class HDispatchers(scheduler: TestCoroutineScheduler) : DispatcherProvider {
    override val main: CoroutineDispatcher = StandardTestDispatcher(scheduler, name = "hidden-main")
    override val io: CoroutineDispatcher = StandardTestDispatcher(scheduler, name = "hidden-io")
}

/** LocalStore wrapper counting active observers and recording search calls; search can be slow. */
class CountingStore(val inner: InMemoryLocalStore = InMemoryLocalStore()) : LocalStore by inner {
    @Volatile var activeObservers = 0
    val searchStarted = ArrayList<String>()
    val searchCompleted = ArrayList<String>()
    var searchDelay: (String) -> Long = { 0L }

    override fun observeNotes(): Flow<List<Note>> =
        inner.observeNotes().onStart { activeObservers++ }.onCompletion { activeObservers-- }

    override suspend fun search(query: String): List<Note> {
        searchStarted.add(query)
        val d = searchDelay(query)
        if (d > 0) delay(d)
        val r = inner.search(query)
        searchCompleted.add(query)
        return r
    }
}

fun ids(prefix: String = "n"): () -> String { var i = 0; return { "$prefix${++i}" } }

// ---------------------------------------------------------------- runner
object HiddenRunner {
    @JvmStatic
    fun main(args: Array<String>) {
        val out = java.io.PrintWriter(java.io.FileWriter(args[0]), true)
        fun name(d: Description) = d.className.substringAfterLast('.') + "." + d.methodName
        val failed = HashSet<String>()
        val core = JUnitCore()
        core.addListener(object : RunListener() {
            override fun testFailure(f: Failure) {
                failed.add(name(f.description))
                val msg = (f.exception?.toString() ?: f.message ?: "").replace(Regex("\\s+"), " ").take(400)
                out.println("FAIL\t${name(f.description)}\t$msg")
            }
            override fun testFinished(d: Description) {
                if (name(d) !in failed) out.println("PASS\t${name(d)}")
            }
        })
        val classes = args.drop(1).mapNotNull { runCatching { Class.forName(it) }.getOrNull() }
        core.run(*classes.toTypedArray())
        out.flush()
        Runtime.getRuntime().halt(0)
    }
}
