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

    /// A load in progress: its task and the callers waiting for it.
    private struct Load {
        let id: Int
        var task: Task<Void, Never>?
        var waiters: [Int: CheckedContinuation<Data, any Error>] = [:]
    }

    private var loads: [String: Load] = [:]
    private var nextID = 0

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
        // Register synchronously (no suspension between the checks above and here).
        let startsLoad = loads[key] == nil
        if startsLoad {
            let id = nextID
            nextID += 1
            loads[key] = Load(id: id)
            loads[key]?.task = Task {
                let result: Result<Data, any Error>
                do {
                    result = .success(try await loader())
                } catch {
                    result = .failure(error)
                }
                self.finishLoad(key: key, id: id, result: result)
            }
        }
        let token = nextID
        nextID += 1
        let loadID = loads[key]!.id
        let result: Data
        do {
            result = try await withTaskCancellationHandler {
                try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Data, any Error>) in
                    loads[key]?.waiters[token] = continuation
                    if Task.isCancelled {
                        cancelWaiter(key: key, loadID: loadID, token: token)
                    }
                }
            } onCancel: {
                Task { await self.cancelWaiter(key: key, loadID: loadID, token: token) }
            }
        } catch {
            await metrics.recordMiss()
            throw error
        }
        await metrics.recordMiss()
        if startsLoad { await metrics.recordLoad() }
        return result
    }

    private func cancelWaiter(key: String, loadID: Int, token: Int) {
        guard var load = loads[key], load.id == loadID,
              let continuation = load.waiters.removeValue(forKey: token) else { return }
        continuation.resume(throwing: CancellationError())
        if load.waiters.isEmpty {
            load.task?.cancel()
            loads[key] = nil
        } else {
            loads[key] = load
        }
    }

    private func finishLoad(key: String, id: Int, result: Result<Data, any Error>) {
        guard let load = loads[key], load.id == id else { return }  // abandoned: every caller was cancelled
        loads[key] = nil
        if case .success(let data) = result {
            store(data, for: key)
        }
        for continuation in load.waiters.values {
            continuation.resume(with: result)
        }
    }

    // MARK: - Storage

    private func store(_ data: Data, for key: String) {
        if storage[key] != nil {
            remove(key)
        }
        // Too large to ever fit: the callers get it, the cache keeps what it has.
        guard data.count <= costLimit else { return }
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
        recency.remove(at: index)
        recency.append(key)
    }
}
