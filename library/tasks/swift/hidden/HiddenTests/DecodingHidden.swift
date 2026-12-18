import Foundation
import XCTest
import FeedKit

private func t(_ s: String) -> Double { 1_772_366_400 + (Double(s) ?? 0) }  // offset from 2026-03-01T12:00:00Z

final class DecodingHidden: XCTestCase {
    func testTimestampFormats() throws {
        let cases: [(String, Double)] = [
            ("2026-03-01T12:00:00Z", t("0")),
            ("2026-03-01T12:00:00.000Z", t("0")),
            ("2026-03-01T12:00:00.7Z", t("0.7")),
            ("2026-03-01T12:00:00.123456Z", t("0.123")),
            ("2026-03-01T14:00:00+02:00", t("0")),
            ("2026-03-01T07:30:05.25-04:30", t("5.25")),
            ("2026-03-01T12:00:01+00:00", t("1")),
        ]
        var articles: [String] = []
        for (i, (text, _)) in cases.enumerated() {
            articles.append("""
            {"id": "a\(i)", "title": "T", "published_at": "\(text)", "updated_at": "\(text)", "category": "news", "tags": []}
            """)
        }
        let body = "{\"articles\": [\(articles.joined(separator: ","))], \"next_cursor\": \"x\"}"
        let page = try FeedDecoding.makeDecoder().decode(FeedPage.self, from: Data(body.utf8))
        XCTAssertEqual(page.articles.count, cases.count)
        for (article, (text, want)) in zip(page.articles, cases) {
            XCTAssertEqual(article.publishedAt.timeIntervalSince1970, want, accuracy: 0.0011, text)
            XCTAssertEqual(article.updatedAt?.timeIntervalSince1970 ?? -1, want, accuracy: 0.0011, text)
        }
        for (text, want) in cases {
            XCTAssertEqual(FeedDecoding.parseTimestamp(text)?.timeIntervalSince1970 ?? -1, want, accuracy: 0.0011, text)
        }
        for bad in ["2026-03-01", "yesterday", "", "2026-03-01 12:00:00Z"] {
            XCTAssertNil(FeedDecoding.parseTimestamp(bad), bad)
        }
    }

    func testUnknownCategory() async throws {
        let body = """
        {"articles": [
          {"id": "a1", "title": "T", "published_at": "2026-03-01T12:00:00.000Z", "category": "podcast", "tags": []},
          {"id": "a2", "title": "T", "published_at": "2026-03-01T12:00:00.100Z", "category": "sports", "tags": []},
          {"id": "a3", "title": "T", "published_at": "2026-03-01T12:00:00.100Z", "category": "", "tags": []},
          {"id": "a4", "title": "T", "published_at": "2026-03-01T12:00:00.100Z", "category": "culture", "tags": []}
        ], "next_cursor": "c9"}
        """
        let client = ScriptClient { _ in json(body) }
        let page = try await api(client).fetchPage()
        XCTAssertEqual(page.articles.map(\.category), [.unknown, .sports, .unknown, .culture])
        XCTAssertEqual(page.nextCursor, "c9")
    }

    func testMissingOptionalFields() async throws {
        let lastPage = """
        {"articles": [{"id": "z1", "title": "Bare", "published_at": "2026-03-01T12:00:00.500Z", "category": "news"},
                      {"id": "z2", "title": "Null", "author": null, "updated_at": null, "image_url": null,
                       "published_at": "2026-03-01T12:00:00.500Z", "category": "tech", "tags": ["a"]}]}
        """
        let nullCursor = """
        {"articles": [], "next_cursor": null}
        """
        let client = ScriptClient { request in json(request.query["cursor"] == nil ? lastPage : nullCursor) }
        let feed = api(client)
        let page = try await feed.fetchPage()
        XCTAssertNil(page.nextCursor)
        XCTAssertEqual(page.articles.map(\.id), ["z1", "z2"])
        XCTAssertEqual(page.articles[0].tags, [])
        XCTAssertEqual(page.articles[1].tags, ["a"])
        XCTAssertNil(page.articles[0].author)
        XCTAssertNil(page.articles[0].updatedAt)
        XCTAssertNil(page.articles[0].imagePath)
        let empty = try await feed.fetchPage(cursor: "c2")
        XCTAssertEqual(empty, FeedPage(articles: [], nextCursor: nil))
    }
}
