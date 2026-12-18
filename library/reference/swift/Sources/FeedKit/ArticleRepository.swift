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
        try await withThrowingTaskGroup(of: (String, Data?).self) { group in
            for article in articles where article.imagePath != nil {
                group.addTask { (article.id, try await self.thumbnail(for: article)) }
            }
            var result: [String: Data] = [:]
            // The first error thrown here cancels the remaining children (the group is torn down).
            for try await (id, data) in group {
                if let data { result[id] = data }
            }
            try Task.checkCancellation()
            return result
        }
    }

    /// Prefetches images into the cache. See TASK.md ("New feature") for the exact contract.
    public func prefetchImages(_ paths: [String], maxConcurrent: Int) async throws -> [PrefetchResult] {
        let limit = max(1, maxConcurrent)
        var results = [PrefetchResult?](repeating: nil, count: paths.count)
        try await withThrowingTaskGroup(of: (Int, PrefetchResult).self) { group in
            var next = 0
            func addNext() {
                let index = next
                let path = paths[index]
                next += 1
                group.addTask {
                    do {
                        let data = try await self.image(path: path)
                        return (index, .loaded(path: path, bytes: data.count))
                    } catch let error as FeedError {
                        return (index, .failed(path: path, error: error))
                    } catch is CancellationError {
                        throw CancellationError()
                    } catch {
                        return (index, .failed(path: path, error: .transport(String(describing: error))))
                    }
                }
            }
            while next < paths.count && next < limit {
                addNext()
            }
            while let (index, result) = try await group.next() {
                results[index] = result
                try Task.checkCancellation()
                if next < paths.count {
                    addNext()
                }
            }
        }
        try Task.checkCancellation()
        return results.map { $0! }
    }
}
