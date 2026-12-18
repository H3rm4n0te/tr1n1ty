/// Abstracts waiting so retry delays can be tested without real time passing.
public protocol Sleeper: Sendable {
    /// Waits for `duration`. Throws `CancellationError` if the calling task is cancelled.
    func sleep(for duration: Duration) async throws
}

/// The production sleeper.
public struct TaskSleeper: Sleeper {
    public init() {}

    public func sleep(for duration: Duration) async throws {
        try await Task.sleep(for: duration)
    }
}
