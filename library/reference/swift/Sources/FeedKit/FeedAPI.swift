import Foundation

/// Typed access to the News API. All requests go through `send(_:)`, which applies the retry policy.
public struct FeedAPI: Sendable {
    public let client: any HTTPClient
    public let retryPolicy: RetryPolicy
    public let sleeper: any Sleeper

    public init(client: any HTTPClient, retryPolicy: RetryPolicy = .default, sleeper: any Sleeper = TaskSleeper()) {
        self.client = client
        self.retryPolicy = retryPolicy
        self.sleeper = sleeper
    }

    /// `GET /v1/articles?limit=<limit>[&cursor=<cursor>]`
    public func fetchPage(cursor: String? = nil, limit: Int = 20) async throws -> FeedPage {
        var query = ["limit": String(limit)]
        if let cursor { query["cursor"] = cursor }
        let body = try await send(HTTPRequest(path: "/v1/articles", query: query))
        return try decode(FeedPage.self, from: body)
    }

    /// `GET /v1/articles/<id>`
    public func fetchArticle(id: String) async throws -> Article {
        let body = try await send(HTTPRequest(path: "/v1/articles/\(id)"))
        return try decode(Article.self, from: body)
    }

    /// `GET <path>` (an article's `imagePath`); returns the raw bytes.
    public func fetchImage(path: String) async throws -> Data {
        try await send(HTTPRequest(path: path))
    }

    /// Sends `request`, retrying per `retryPolicy`: after a failed attempt `n` (1-based) that
    /// `shouldRetry` accepts, and if `n < maxAttempts`, waits `delay(beforeRetry: n)` on the sleeper
    /// and tries again. A non-2xx response counts as a failed attempt with `FeedError.http(status:)`.
    /// The error of the last attempt is thrown unchanged.
    func send(_ request: HTTPRequest) async throws -> Data {
        var attempt = 1
        while true {
            do {
                let response = try await client.send(request)
                guard (200..<300).contains(response.status) else {
                    throw FeedError.http(status: response.status)
                }
                return response.body
            } catch {
                guard attempt < retryPolicy.maxAttempts, retryPolicy.shouldRetry(error) else { throw error }
                try await sleeper.sleep(for: retryPolicy.delay(beforeRetry: attempt))
                attempt += 1
            }
        }
    }

    private func decode<T: Decodable>(_ type: T.Type, from body: Data) throws -> T {
        do {
            return try FeedDecoding.makeDecoder().decode(type, from: body)
        } catch {
            throw FeedError.decoding(String(describing: error))
        }
    }
}
