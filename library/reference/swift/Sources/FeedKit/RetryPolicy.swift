/// Exponential-backoff retry policy used by `FeedAPI` for every request.
public struct RetryPolicy: Sendable, Equatable {
    /// Total number of attempts, including the first one. Values < 1 behave like 1.
    public var maxAttempts: Int
    /// Delay before the first retry.
    public var baseDelay: Duration
    /// Upper bound for any single delay.
    public var maxDelay: Duration

    public init(maxAttempts: Int = 4, baseDelay: Duration = .milliseconds(200), maxDelay: Duration = .seconds(5)) {
        self.maxAttempts = maxAttempts
        self.baseDelay = baseDelay
        self.maxDelay = maxDelay
    }

    public static let `default` = RetryPolicy()
    public static let noRetries = RetryPolicy(maxAttempts: 1)

    /// The delay before retry number `retry` (1 = the first retry, i.e. before the second attempt):
    /// `baseDelay * 2^(retry - 1)`, capped at `maxDelay`. Must not trap for any `retry >= 1`
    /// (e.g. `delay(beforeRetry: 500)` is simply `maxDelay`).
    public func delay(beforeRetry retry: Int) -> Duration {
        guard retry > 1 else { return min(baseDelay, maxDelay) }
        var delay = baseDelay
        for _ in 1..<retry {
            if delay >= maxDelay { break }
            delay = delay * 2
        }
        return min(delay, maxDelay)
    }

    /// Whether a failed attempt may be retried.
    ///
    /// Retryable: `FeedError.transport`, and `FeedError.http` with status 408, 429, or 500...599
    /// except 501. Everything else is final: other statuses (400, 401, 403, 404, 501, ...),
    /// `FeedError.decoding`, `CancellationError`, and any other error type.
    public func shouldRetry(_ error: any Error) -> Bool {
        guard let feedError = error as? FeedError else { return false }
        switch feedError {
        case .transport:
            return true
        case .http(let status):
            return status == 408 || status == 429 || (500...599).contains(status) && status != 501
        case .decoding:
            return false
        }
    }
}
