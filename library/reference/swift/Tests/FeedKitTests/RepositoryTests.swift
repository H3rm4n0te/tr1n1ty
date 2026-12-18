import Foundation
import XCTest
@testable import FeedKit

final class RepositoryTests: XCTestCase {
    func testThumbnailsLoadsEveryImage() async throws {
        let client = FakeHTTPClient { request in HTTPResponse(status: 200, body: bytes(request.path.count)) }
        let repository = ArticleRepository(api: FeedAPI(client: client, sleeper: RecordingSleeper()),
                                           images: DataCache(costLimit: 1_000))
        let now = Date(timeIntervalSince1970: 1_772_366_400)
        let articles = [
            Article(id: "a1", title: "One", publishedAt: now, imagePath: "/img/1.jpg"),
            Article(id: "a2", title: "Two", publishedAt: now),
            Article(id: "a3", title: "Three", publishedAt: now, imagePath: "/img/333.jpg"),
        ]
        let thumbnails = try await repository.thumbnails(for: articles)
        XCTAssertEqual(thumbnails.keys.sorted(), ["a1", "a3"])
        XCTAssertEqual(thumbnails["a3"]?.count, "/img/333.jpg".count)
        XCTAssertEqual(client.requestCount, 2)
    }
}
