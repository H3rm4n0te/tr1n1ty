/// Counters for a `DataCache`, shared with the app's diagnostics screen.
public actor CacheMetrics {
    public struct Snapshot: Sendable, Equatable {
        /// Requests answered from stored data.
        public var hits = 0
        /// Requests that had to wait for a load (started a new one or joined one in progress).
        public var misses = 0
        /// Loader invocations.
        public var loads = 0
    }

    private var current = Snapshot()

    public init() {}

    public func recordHit() { current.hits += 1 }
    public func recordMiss() { current.misses += 1 }
    public func recordLoad() { current.loads += 1 }
    public func snapshot() -> Snapshot { current }
}
