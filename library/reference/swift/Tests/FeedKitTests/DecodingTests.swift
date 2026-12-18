import Foundation
import XCTest
@testable import FeedKit

final class DecodingTests: XCTestCase {
    func testDecodesFullPage() throws {
        let body = """
        {"articles": [{"id": "a1", "title": "Hello", "author": "R. Writer",
                       "published_at": "2026-03-01T12:00:00.250Z", "updated_at": "2026-03-02T08:30:00.000Z",
                       "category": "tech", "image_url": "/img/a1.jpg", "tags": ["swift", "ios"]}],
         "next_cursor": "c2"}
        """
        let page = try FeedDecoding.makeDecoder().decode(FeedPage.self, from: Data(body.utf8))
        XCTAssertEqual(page.nextCursor, "c2")
        XCTAssertEqual(page.articles.count, 1)
        let article = page.articles[0]
        XCTAssertEqual(article.id, "a1")
        XCTAssertEqual(article.author, "R. Writer")
        XCTAssertEqual(article.category, .tech)
        XCTAssertEqual(article.imagePath, "/img/a1.jpg")
        XCTAssertEqual(article.tags, ["swift", "ios"])
        XCTAssertEqual(article.publishedAt.timeIntervalSince1970,
                       date("2026-03-01T12:00:00.250Z").timeIntervalSince1970, accuracy: 0.001)
    }

    func testNullAuthorAndMissingImage() throws {
        let body = """
        {"id": "a2", "title": "No author", "author": null, "published_at": "2026-03-01T12:00:00.5Z",
         "category": "news", "tags": []}
        """
        let article = try FeedDecoding.makeDecoder().decode(Article.self, from: Data(body.utf8))
        XCTAssertNil(article.author)
        XCTAssertNil(article.imagePath)
        XCTAssertNil(article.updatedAt)
    }
}
