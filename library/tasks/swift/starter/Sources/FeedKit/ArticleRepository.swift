import Foundation

/// Outcome of prefetching one image path, see `ArticleRepository.prefetchImages(_:maxConcurrent:)`.
public enum PrefetchResult: Sendable, Equatable {
    case loaded(path: String, bytes: Int)
    case failed(path: String, error: FeedError)
}

/// Combines the API and the image cache for the feed screens.
public struct ArticleRepository: Sendable {
    public let api: FeedAPI
    public let images: DataCache

    public init(api: FeedAPI, images: DataCache) {
        self.api = api
        self.images = images
    }

    public func firstPage() async throws -> FeedPage {
        try await api.fetchPage(cursor: nil)
    }

    public func page(after cursor: String) async throws -> FeedPage {
        try await api.fetchPage(cursor: cursor)
    }

    /// The image at `path`, through the image cache (cache key = `path`).
    public func image(path: String) async throws -> Data {
        let api = self.api
        return try await images.data(for: path) {
            try await api.fetchImage(path: path)
        }
    }

    /// The article's image, or nil if it has no `imagePath`.
    public func thumbnail(for article: Article) async throws -> Data? {
        guard let path = article.imagePath else { return nil }
        return try await image(path: path)
    }

    /// Loads the thumbnails of `articles` concurrently. Returns `[article.id: data]` for every article
    /// that has an `imagePath`.
    ///
    /// If any download fails, the other downloads still in progress are cancelled and the error is
    /// thrown. If the calling task is cancelled, all downloads still in progress are cancelled and
    /// `CancellationError` is thrown.
    public func thumbnails(for articles: [Article]) async throws -> [String: Data] {
        var tasks: [(String, Task<Data?, any Error>)] = []
        for article in articles where article.imagePath != nil {
            tasks.append((article.id, Task { try await self.thumbnail(for: article) }))
        }
        var result: [String: Data] = [:]
        for (id, task) in tasks {
            if let data = try await task.value {
                result[id] = data
            }
        }
        return result
    }

    /// Prefetches images into the cache. See TASK.md ("New feature") for the exact contract.
    public func prefetchImages(_ paths: [String], maxConcurrent: Int) async throws -> [PrefetchResult] {
        // TODO: implement
        return []
    }
}
