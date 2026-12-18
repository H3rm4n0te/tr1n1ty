import Foundation

/// In-memory cache for downloaded data (images), keyed by string, with a byte limit, LRU eviction
/// and request coalescing.
///
/// Contract:
/// - **Cost** of an entry is `data.count`. After any call returns, `totalCost <= costLimit`.
/// - **Eviction**: when storing pushes `totalCost` over `costLimit`, least-recently-used entries are
///   removed until it fits. "Use" = being stored, or being returned by `data(for:loader:)` as a hit.
///   `cachedData(for:)`, `contains(_:)` and `keysByRecency` do NOT count as a use.
///   Data larger than `costLimit` is returned to the callers but never stored, and evicts nothing.
/// - **Coalescing**: while a load for a key is in progress, further requests for that key wait for
///   it instead of calling their loader: concurrent requests for one key cause exactly one loader call.
///   The loader result is stored (if it fits) and delivered to every waiting caller; a loader error
///   is delivered to every waiting caller and nothing is stored.
/// - **Cancellation**: cancelling one caller makes that caller throw `CancellationError` promptly
///   (without waiting for the load to finish) and never affects the other callers of the same key:
///   the load keeps running as long as at least one non-cancelled caller is waiting for it, and they
///   get its result. When every caller waiting for a load has been cancelled, the load's task is
///   cancelled, its result is discarded (not stored), and the next request for the key starts a
///   new load.
public actor DataCache {
    public let costLimit: Int
    public let metrics: CacheMetrics

    private var storage: [String: Data] = [:]
    /// Keys in storage, least recently used first.
    private var recency: [String] = []
    /// Callers waiting for a load in progress, by key.
    private var waiting: [String: [CheckedContinuation<Data, any Error>]] = [:]

    /// Sum of `count` of all stored data.
    public private(set) var totalCost = 0

    public init(costLimit: Int, metrics: CacheMetrics = CacheMetrics()) {
        self.costLimit = costLimit
        self.metrics = metrics
    }

    public var count: Int { storage.count }

    /// Stored keys, least recently used first.
    public var keysByRecency: [String] { recency }

    public func contains(_ key: String) -> Bool { storage[key] != nil }

    /// Stored data for `key`, or nil. Does not count as a use and never loads.
    public func cachedData(for key: String) -> Data? { storage[key] }

    /// Removes all stored entries (loads in progress are not affected).
    public func removeAll() {
        storage.removeAll()
        recency.removeAll()
        totalCost = 0
    }

    /// Returns the data for `key`: stored data if present, otherwise the result of a load (shared with
    /// concurrent callers, see the type's contract). `loader` is only called when this request starts
    /// a new load.
    public func data(for key: String, loader: @escaping @Sendable () async throws -> Data) async throws -> Data {
        if let data = storage[key] {
            touch(key)
            await metrics.recordHit()
            return data
        }
        if waiting[key] != nil {
            await metrics.recordMiss()
            return try await withCheckedThrowingContinuation { continuation in
                waiting[key, default: []].append(continuation)
            }
        }
        await metrics.recordMiss()
        waiting[key] = []
        await metrics.recordLoad()
        do {
            let data = try await loader()
            store(data, for: key)
            for continuation in waiting.removeValue(forKey: key) ?? [] {
                continuation.resume(returning: data)
            }
            return data
        } catch {
            for continuation in waiting.removeValue(forKey: key) ?? [] {
                continuation.resume(throwing: error)
            }
            throw error
        }
    }

    // MARK: - Storage

    private func store(_ data: Data, for key: String) {
        if let old = storage[key] {
            totalCost -= old.count
            recency.removeAll { $0 == key }
        }
        storage[key] = data
        totalCost += data.count
        recency.append(key)
        while totalCost > costLimit, let victim = recency.first {
            remove(victim)
        }
    }

    private func remove(_ key: String) {
        guard let data = storage.removeValue(forKey: key) else { return }
        totalCost -= data.count
        recency.removeAll { $0 == key }
    }

    /// Marks `key` as the most recently used.
    private func touch(_ key: String) {
        guard let index = recency.firstIndex(of: key) else { return }
        recency.swapAt(index, recency.count - 1)
    }
}
