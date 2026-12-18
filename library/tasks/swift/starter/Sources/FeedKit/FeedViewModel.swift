import Foundation

/// State holder for the feed screen (the SwiftUI view observes it through a thin wrapper).
///
/// - `refresh()` loads the first page and replaces `articles`.
/// - `loadMore()` appends the next page; it does nothing (no request) unless `phase == .loaded`,
///   `hasMore` is true and no other `loadMore()` is running.
@MainActor
public final class FeedViewModel {
    public enum Phase: Sendable, Equatable {
        case idle
        case loading
        case loaded
        case failed(FeedError)
    }

    public private(set) var phase: Phase = .idle
    public private(set) var articles: [Article] = []
    public private(set) var nextCursor: String?
    public private(set) var isLoadingMore = false

    public var hasMore: Bool { nextCursor != nil }

    private let repository: ArticleRepository

    public init(repository: ArticleRepository) {
        self.repository = repository
    }

    public func refresh() async {
        phase = .loading
        do {
            let page = try await repository.firstPage()
            articles = page.articles
            nextCursor = page.nextCursor
            phase = .loaded
        } catch {
            phase = .failed(Self.feedError(error))
        }
    }

    public func loadMore() async {
        guard phase == .loaded, let cursor = nextCursor, !isLoadingMore else { return }
        isLoadingMore = true
        defer { isLoadingMore = false }
        do {
            let page = try await repository.page(after: cursor)
            articles += page.articles
            nextCursor = page.nextCursor
        } catch {
            // Keep what we have; the user can scroll again to retry.
        }
    }

    private static func feedError(_ error: any Error) -> FeedError {
        if let feedError = error as? FeedError { return feedError }
        return .transport(String(describing: error))
    }
}
