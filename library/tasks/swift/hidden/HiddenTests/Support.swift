import Foundation
import Synchronization
import XCTest
import FeedKit

/// Scripted HTTP client recording requests, concurrency and cancellations.
final class ScriptClient: HTTPClient {
    typealias Handler = @Sendable (HTTPRequest) async throws -> HTTPResponse
    struct State {
        var requests: [HTTPRequest] = []
        var inProgress = 0
        var peak = 0
        var cancelled = 0
    }
    let state = Mutex(State())
    let handler: Handler

    init(_ handler: @escaping Handler) { self.handler = handler }

    var requestCount: Int { state.withLock { $0.requests.count } }
    var paths: [String] { state.withLock { $0.requests.map(\.path) } }
    var inProgress: Int { state.withLock { $0.inProgress } }
    var peak: Int { state.withLock { $0.peak } }
    var cancelled: Int { state.withLock { $0.cancelled } }

    func send(_ request: HTTPRequest) async throws -> HTTPResponse {
        state.withLock {
            $0.requests.append(request)
            $0.inProgress += 1
            $0.peak = max($0.peak, $0.inProgress)
        }
        defer { state.withLock { $0.inProgress -= 1 } }
        do {
            try Task.checkCancellation()
            return try await handler(request)
        } catch is CancellationError {
            state.withLock { $0.cancelled += 1 }
            throw CancellationError()
        }
    }
}

final class RecSleeper: Sleeper {
    let recorded = Mutex<[Duration]>([])
    var sleeps: [Duration] { recorded.withLock { $0 } }
    func sleep(for duration: Duration) async throws {
        recorded.withLock { $0.append(duration) }
        try Task.checkCancellation()
    }
}

/// One-shot gate; `wait()` throws CancellationError if the waiting task is cancelled.
final class HGate: Sendable {
    private struct State {
        var isOpen = false
        var waiters: [Int: CheckedContinuation<Void, any Error>] = [:]
        var nextID = 0
    }
    private let state = Mutex(State())

    func open() {
        let waiters = state.withLock { s -> [CheckedContinuation<Void, any Error>] in
            s.isOpen = true
            defer { s.waiters.removeAll() }
            return Array(s.waiters.values)
        }
        for w in waiters { w.resume() }
    }

    func wait() async throws {
        let id = state.withLock { s -> Int in s.nextID += 1; return s.nextID }
        try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (c: CheckedContinuation<Void, any Error>) in
                let now: Bool = state.withLock { s in
                    if s.isOpen || Task.isCancelled { return true }
                    s.waiters[id] = c
                    return false
                }
                if now {
                    if Task.isCancelled { c.resume(throwing: CancellationError()) } else { c.resume() }
                }
            }
        } onCancel: {
            let w = state.withLock { $0.waiters.removeValue(forKey: id) }
            w?.resume(throwing: CancellationError())
        }
    }
}

final class Counter: Sendable {
    private let m = Mutex(0)
    @discardableResult func inc() -> Int { m.withLock { $0 += 1; return $0 } }
    var value: Int { m.withLock { $0 } }
}

final class Flag: Sendable {
    private let m = Mutex(false)
    func set() { m.withLock { $0 = true } }
    var value: Bool { m.withLock { $0 } }
}

private final class Once<V: Sendable>: Sendable {
    private let m = Mutex<CheckedContinuation<V, Never>?>(nil)
    func set(_ c: CheckedContinuation<V, Never>) { m.withLock { $0 = c } }
    func resume(_ v: V) {
        let c = m.withLock { s -> CheckedContinuation<V, Never>? in defer { s = nil }; return s }
        c?.resume(returning: v)
    }
}

/// The task's result, or nil if it does not finish within `limit`.
func outcome<T: Sendable>(of task: Task<T, any Error>, within limit: Duration = .seconds(3)) async -> Result<T, any Error>? {
    let once = Once<Result<T, any Error>?>()
    return await withCheckedContinuation { c in
        once.set(c)
        Task { once.resume(await task.result) }
        Task { try? await Task.sleep(for: limit); once.resume(nil) }
    }
}

/// Polls `condition` until it holds or `limit` passes.
func waitUntil(_ limit: Duration = .seconds(3), _ condition: @Sendable () async -> Bool) async -> Bool {
    let clock = ContinuousClock()
    let deadline = clock.now + limit
    while clock.now < deadline {
        if await condition() { return true }
        try? await Task.sleep(for: .milliseconds(5))
    }
    return await condition()
}

func isCancellation<T>(_ r: Result<T, any Error>?) -> Bool {
    if case .failure(let e)? = r { return e is CancellationError }
    return false
}

func json(_ text: String) -> HTTPResponse {
    HTTPResponse(status: 200, headers: ["Content-Type": "application/json"], body: Data(text.utf8))
}

func bytes(_ count: Int, _ fill: UInt8 = 7) -> Data { Data(repeating: fill, count: count) }

func api(_ client: any HTTPClient, _ policy: RetryPolicy = .default) -> FeedAPI {
    FeedAPI(client: client, retryPolicy: policy, sleeper: RecSleeper())
}

struct SplitMix: RandomNumberGenerator {
    var state: UInt64
    init(seed: UInt64) { state = seed }
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}
