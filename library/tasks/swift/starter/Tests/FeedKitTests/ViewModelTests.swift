import Foundation
import XCTest
@testable import FeedKit

private let page1 = """
{"articles": [{"id": "a1", "title": "One", "published_at": "2026-03-01T12:00:00.000Z", "category": "news", "tags": []},
              {"id": "a2", "title": "Two", "published_at": "2026-03-01T11:00:00.000Z", "category": "tech", "tags": []}],
 "next_cursor": "c2"}
"""
private let page2 = """
{"articles": [{"id": "a3", "title": "Three", "published_at": "2026-03-01T10:00:00.000Z", "category": "news", "tags": []}],
 "next_cursor": null}
"""

@MainActor
final class ViewModelTests: XCTestCase {
    func testRefreshThenLoadMore() async throws {
        let client = FakeHTTPClient { request in
            json(request.query["cursor"] == "c2" ? page2 : page1)
        }
        let model = FeedViewModel(repository: ArticleRepository(api: FeedAPI(client: client, sleeper: RecordingSleeper()),
                                                                images: DataCache(costLimit: 1_000)))
        await model.refresh()
        XCTAssertEqual(model.phase, .loaded)
        XCTAssertEqual(model.articles.map(\.id), ["a1", "a2"])
        XCTAssertTrue(model.hasMore)
        await model.loadMore()
        XCTAssertEqual(model.articles.map(\.id), ["a1", "a2", "a3"])
        XCTAssertFalse(model.hasMore)
        await model.loadMore()
        XCTAssertEqual(client.requestCount, 2)
    }

    func testRefreshFailureSetsPhase() async throws {
        let client = FakeHTTPClient { _ in HTTPResponse(status: 404) }
        let model = FeedViewModel(repository: ArticleRepository(api: FeedAPI(client: client, sleeper: RecordingSleeper()),
                                                                images: DataCache(costLimit: 1_000)))
        await model.refresh()
        XCTAssertEqual(model.phase, .failed(.http(status: 404)))
    }
}
