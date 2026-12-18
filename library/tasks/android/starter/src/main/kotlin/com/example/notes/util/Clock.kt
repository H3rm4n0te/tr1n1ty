package com.example.notes.util

/** Wall clock in milliseconds. Tests use the coroutine test scheduler's virtual time. */
fun interface Clock {
    fun now(): Long
}

object SystemClock : Clock {
    override fun now(): Long = System.currentTimeMillis()
}
