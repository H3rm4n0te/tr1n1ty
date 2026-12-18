import Foundation
import Synchronization
import XCTest
@testable import FeedKit

/// A scripted HTTP client: `handler` decides the response for each request. Records every request
/// and how many are in progress at once.
final class FakeHTTPClient: HTTPClient {
    typealias Handler = @Sendable (HTTPRequest) async throws -> HTTPResponse

    private struct State {
        var requests: [HTTPRequest] = []
        var inProgress = 0
        var peakInProgress = 0
    }

    private let state = Mutex(State())
    private let handler: Handler

    init(handler: @escaping Handler) {
        self.handler = handler
    }

    /// Serves fixed responses by path; unknown paths get 404.
    convenience init(routes: [String: HTTPResponse]) {
        self.init { request in routes[request.path] ?? HTTPResponse(status: 404) }
    }

    var requests: [HTTPRequest] { state.withLock { $0.requests } }
    var requestCount: Int { state.withLock { $0.requests.count } }
    var peakInProgress: Int { state.withLock { $0.peakInProgress } }

    func send(_ request: HTTPRequest) async throws -> HTTPResponse {
        state.withLock {
            $0.requests.append(request)
            $0.inProgress += 1
            $0.peakInProgress = max($0.peakInProgress, $0.inProgress)
        }
        defer { state.withLock { $0.inProgress -= 1 } }
        try Task.checkCancellation()
        return try await handler(request)
    }
}

/// Manual test clock for retry delays: records every requested sleep and returns immediately
/// (throws `CancellationError` if the task is cancelled, like `Task.sleep`).
final class RecordingSleeper: Sleeper {
    private let recorded = Mutex<[Duration]>([])

    var sleeps: [Duration] { recorded.withLock { $0 } }

    func sleep(for duration: Duration) async throws {
        recorded.withLock { $0.append(duration) }
        try Task.checkCancellation()
    }
}

/// A one-shot gate: `wait()` suspends until `open()` is called (or the waiting task is cancelled,
/// then it throws `CancellationError`).
final class Gate: Sendable {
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
        for waiter in waiters { waiter.resume() }
    }

    func wait() async throws {
        let id = state.withLock { s -> Int in s.nextID += 1; return s.nextID }
        try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, any Error>) in
                let resumeNow: Bool = state.withLock { s in
                    if s.isOpen { return true }
                    if Task.isCancelled { return true }
                    s.waiters[id] = continuation
                    return false
                }
                if resumeNow {
                    if Task.isCancelled { continuation.resume(throwing: CancellationError()) } else { continuation.resume() }
                }
            }
        } onCancel: {
            let waiter = state.withLock { $0.waiters.removeValue(forKey: id) }
            waiter?.resume(throwing: CancellationError())
        }
    }
}

func json(_ text: String) -> HTTPResponse {
    HTTPResponse(status: 200, headers: ["Content-Type": "application/json"], body: Data(text.utf8))
}

func bytes(_ count: Int, _ fill: UInt8 = 7) -> Data {
    Data(repeating: fill, count: count)
}

func date(_ text: String) -> Date {
    let formatter = ISO8601DateFormatter()
    formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    return formatter.date(from: text)!
}
