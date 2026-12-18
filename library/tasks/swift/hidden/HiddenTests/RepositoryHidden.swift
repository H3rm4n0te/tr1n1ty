import Foundation
import XCTest
import FeedKit

private let now = Date(timeIntervalSince1970: 1_772_366_400)
private func art(_ id: String, _ path: String?) -> Article {
    Article(id: id, title: id, publishedAt: now, imagePath: path)
}

final class RepositoryHidden: XCTestCase {
    func testThumbnailsCancellationReachesDownloads() async throws {
        let gate = HGate()
        let client = ScriptClient { _ in try await gate.wait(); return HTTPResponse(status: 200, body: bytes(5)) }
        let repo = ArticleRepository(api: api(client), images: DataCache(costLimit: 1_000))
        let articles = [art("a1", "/img/1"), art("a2", nil), art("a3", "/img/3"), art("a4", "/img/4"), art("a5", "/img/5")]
        let task = Task { try await repo.thumbnails(for: articles) }
        let started = await waitUntil { client.inProgress == 4 }
        XCTAssertTrue(started, "expected 4 concurrent downloads, saw \(client.inProgress)")
        task.cancel()
        let r = await outcome(of: task, within: .seconds(2))
        XCTAssertTrue(isCancellation(r), "thumbnails must throw CancellationError promptly, got \(String(describing: r))")
        let allCancelled = await waitUntil(.seconds(2)) { client.cancelled == 4 }
        XCTAssertTrue(allCancelled, "every download must see the cancellation (saw \(client.cancelled)/4)")
        gate.open()
    }

    func testThumbnailsFailureCancelsTheRest() async throws {
        let gate = HGate()
        let client = ScriptClient { request in
            if request.path == "/img/bad" { return HTTPResponse(status: 404) }
            try await gate.wait()
            return HTTPResponse(status: 200, body: bytes(5))
        }
        let repo = ArticleRepository(api: api(client, .noRetries), images: DataCache(costLimit: 1_000))
        let articles = [art("a1", "/img/1"), art("a2", "/img/2"), art("a3", "/img/3")]
        let task = Task { try await repo.thumbnails(for: articles) }
        _ = await waitUntil { client.inProgress == 3 }
        let bad = Task { try await repo.thumbnails(for: [art("b0", "/img/9"), art("b1", "/img/bad"), art("b2", "/img/8")]) }
        let r = await outcome(of: bad, within: .seconds(2))
        if case .failure(let e)? = r {
            XCTAssertEqual(e as? FeedError, .http(status: 404))
        } else {
            XCTFail("expected the 404 to be thrown promptly, got \(String(describing: r))")
        }
        let siblingsCancelled = await waitUntil(.seconds(2)) { client.cancelled == 2 }
        XCTAssertTrue(siblingsCancelled, "the other downloads of the failed call must be cancelled (saw \(client.cancelled))")
        gate.open()
        let ok = await outcome(of: task)
        XCTAssertEqual(try ok?.get().count, 3)
    }
}
