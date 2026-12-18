import Foundation
import XCTest
import FeedKit

private func page(_ ids: [String], cursor: String?) -> String {
    let items = ids.map { #"{"id": "\#($0)", "title": "T", "published_at": "2026-03-01T12:00:00.000Z", "category": "news", "tags": []}"# }
    let c = cursor.map { "\"\($0)\"" } ?? "null"
    return #"{"articles": [\#(items.joined(separator: ","))], "next_cursor": \#(c)}"#
}

@MainActor
final class ViewModelHidden: XCTestCase {
    func testLatestRefreshWins() async throws {
        let gate = HGate()
        let calls = Counter()
        let client = ScriptClient { _ in
            let n = calls.inc()
            if n == 1 { try await gate.wait(); return json(page(["old1", "old2"], cursor: "old")) }
            if n == 3 { try await gate.wait(); return HTTPResponse(status: 500) }
            return json(page(["new1", "new2", "new3"], cursor: "c2"))
        }
        let model = FeedViewModel(repository: ArticleRepository(api: api(client, .noRetries), images: DataCache(costLimit: 100)))
        let slow = Task { await model.refresh() }
        _ = await waitUntil { calls.value == 1 }
        await model.refresh()
        XCTAssertEqual(model.articles.map(\.id), ["new1", "new2", "new3"])
        gate.open()
        await slow.value
        XCTAssertEqual(model.articles.map(\.id), ["new1", "new2", "new3"], "an older refresh must not overwrite a newer one")
        XCTAssertEqual(model.nextCursor, "c2")
        XCTAssertEqual(model.phase, .loaded)

        // an older refresh that FAILS after a newer one succeeded must not change the phase either
        let gate2 = HGate()
        let calls2 = Counter()
        let client2 = ScriptClient { _ in
            if calls2.inc() == 1 { try await gate2.wait(); return HTTPResponse(status: 500) }
            return json(page(["x"], cursor: nil))
        }
        let model2 = FeedViewModel(repository: ArticleRepository(api: api(client2, .noRetries), images: DataCache(costLimit: 100)))
        let slow2 = Task { await model2.refresh() }
        _ = await waitUntil { calls2.value == 1 }
        await model2.refresh()
        gate2.open()
        await slow2.value
        XCTAssertEqual(model2.phase, .loaded)
        XCTAssertEqual(model2.articles.map(\.id), ["x"])
    }

    func testNoDuplicateIds() async throws {
        let client = ScriptClient { request in
            switch request.query["cursor"] {
            case nil: return json(page(["a1", "a2", "a1"], cursor: "c2"))
            case "c2": return json(page(["a2", "a3", "a4", "a3"], cursor: "c3"))
            default: return json(page(["a1", "a5"], cursor: nil))
            }
        }
        let model = FeedViewModel(repository: ArticleRepository(api: api(client), images: DataCache(costLimit: 100)))
        await model.refresh()
        XCTAssertEqual(model.articles.map(\.id), ["a1", "a2"])
        await model.loadMore()
        XCTAssertEqual(model.articles.map(\.id), ["a1", "a2", "a3", "a4"])
        await model.loadMore()
        XCTAssertEqual(model.articles.map(\.id), ["a1", "a2", "a3", "a4", "a5"])
        XCTAssertFalse(model.hasMore)
    }
}
