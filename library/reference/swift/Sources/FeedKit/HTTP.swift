import Foundation

/// A request to the News API (`https://api.news.example`). `path` is relative to the API root,
/// e.g. `/v1/articles` or `/img/a1.jpg`.
public struct HTTPRequest: Sendable, Hashable {
    public var method: String
    public var path: String
    public var query: [String: String]

    public init(method: String = "GET", path: String, query: [String: String] = [:]) {
        self.method = method
        self.path = path
        self.query = query
    }
}

public struct HTTPResponse: Sendable, Equatable {
    public var status: Int
    public var headers: [String: String]
    public var body: Data

    public init(status: Int, headers: [String: String] = [:], body: Data = Data()) {
        self.status = status
        self.headers = headers
        self.body = body
    }
}

/// The transport. The app uses a URLSession-backed implementation; tests use scripted fakes.
///
/// Contract for implementations:
/// - a network failure throws `FeedError.transport(_)`;
/// - if the calling task is cancelled, `send` throws `CancellationError` (possibly while the
///   request is in progress);
/// - any HTTP status (including 4xx/5xx) is returned as a response, not thrown.
public protocol HTTPClient: Sendable {
    func send(_ request: HTTPRequest) async throws -> HTTPResponse
}

public enum FeedError: Error, Sendable, Equatable {
    /// The request never produced an HTTP response (DNS, TLS, connection reset, ...).
    case transport(String)
    /// The server answered with a non-2xx status.
    case http(status: Int)
    /// The body could not be decoded as the expected JSON.
    case decoding(String)
}
