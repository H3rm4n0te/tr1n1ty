package com.example.notes.ui

/**
 * Minimal stand-in for androidx.lifecycle.SavedStateHandle: a key/value map that survives process
 * death. After a restore, a new view model is created with a handle holding the saved values.
 */
class SavedStateHandle(initial: Map<String, Any?> = emptyMap()) {
    private val values = HashMap<String, Any?>(initial)

    @Suppress("UNCHECKED_CAST")
    operator fun <T> get(key: String): T? = synchronized(values) { values[key] as T? }

    operator fun <T> set(key: String, value: T?) {
        synchronized(values) { values[key] = value }
    }

    fun contains(key: String): Boolean = synchronized(values) { key in values }

    fun keys(): Set<String> = synchronized(values) { values.keys.toSet() }

    /** What the system would persist on process death. */
    fun snapshot(): Map<String, Any?> = synchronized(values) { HashMap(values) }
}
