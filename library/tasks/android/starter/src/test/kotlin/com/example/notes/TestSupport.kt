package com.example.notes

import com.example.notes.util.Clock
import com.example.notes.util.DispatcherProvider
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestCoroutineScheduler

/** Main and io dispatchers that run on the test's virtual-time scheduler. */
class TestDispatchers(scheduler: TestCoroutineScheduler) : DispatcherProvider {
    override val main: CoroutineDispatcher = StandardTestDispatcher(scheduler, name = "main")
    override val io: CoroutineDispatcher = StandardTestDispatcher(scheduler, name = "io")
}

/** Clock that reads the scheduler's virtual time. */
class VirtualClock(private val scheduler: TestCoroutineScheduler) : Clock {
    override fun now(): Long = scheduler.currentTime
}

fun idSequence(prefix: String = "n"): () -> String {
    var i = 0
    return { "$prefix${++i}" }
}
