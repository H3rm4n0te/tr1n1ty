package com.example.notes.util

import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers

/** Injectable dispatchers, so tests can replace them with test dispatchers that share one scheduler. */
interface DispatcherProvider {
    /** UI thread (Dispatchers.Main on Android). */
    val main: CoroutineDispatcher

    /** Blocking work: network calls, JSON encoding/decoding, disk. */
    val io: CoroutineDispatcher
}

object DefaultDispatchers : DispatcherProvider {
    // Plain JVM has no Android main looper; Dispatchers.Main is used on the device.
    override val main: CoroutineDispatcher = Dispatchers.Default
    override val io: CoroutineDispatcher = Dispatchers.IO
}
