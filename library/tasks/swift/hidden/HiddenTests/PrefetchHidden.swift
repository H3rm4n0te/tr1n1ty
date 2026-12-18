import Foundation
import XCTest
import FeedKit

final class PrefetchHidden: XCTestCase {
    func testOrderAndDuplicates() async throws {
        let client = ScriptClient { request in
            let n = request.path.count
            for _ in 0..<(37 * n % 11) { await Task.yield() }
            return HTTPResponse(status: 200, body: bytes(n))
        }
        let repo = ArticleRepository(api: api(client), images: DataCache(costLimit: 10_000))
        let paths = ["/img/ccc", "/img/a", "/img/bb", "/img/a", "/img/ccc", "/img/dddd", "/img/eeeee"]
        let results = try await repo.prefetchImages(paths, maxConcurrent: 2)
        XCTAssertEqual(results, paths.map { .loaded(path: $0, bytes: $0.count) })
        XCTAssertEqual(client.requestCount, 5, "each distinct path is downloaded once")
        XCTAssertEqual(Set(client.paths), Set(paths))
        for p in paths {
            let cached = await repo.images.contains(p)
            XCTAssertTrue(cached, p)
        }
        let empty = try await repo.prefetchImages([], maxConcurrent: 3)
        XCTAssertEqual(empty, [])
    }

    private func peak(paths: Int, maxConcurrent: Int, target: Int) async throws -> (Int, [PrefetchResult]) {
        let live = Counter()
        let left = Counter()
        let client = ScriptClient { request in
            // Hold each request until `target` are in progress (or 400 ms pass), so a correct
            // implementation reaches exactly `target` and a sequential one is caught.
            live.inc()
            defer { left.inc() }
            let clock = ContinuousClock()
            let deadline = clock.now + .milliseconds(400)
            while clock.now < deadline, live.value - left.value < target {
                try await Task.sleep(for: .milliseconds(2))
            }
            try await Task.sleep(for: .milliseconds(20))
            return HTTPResponse(status: 200, body: bytes(request.path.count))
        }
        let repo = ArticleRepository(api: api(client), images: DataCache(costLimit: 10_000))
        let list = (0..<paths).map { "/img/p\($0)" }
        let results = try await repo.prefetchImages(list, maxConcurrent: maxConcurrent)
        XCTAssertEqual(client.requestCount, paths)
        return (client.peak, results)
    }

    func testConcurrencyLimit() async throws {
        let (p3, r3) = try await peak(paths: 9, maxConcurrent: 3, target: 3)
        XCTAssertEqual(p3, 3, "exactly maxConcurrent downloads must run at once")
        XCTAssertEqual(r3, (0..<9).map { .loaded(path: "/img/p\($0)", bytes: "/img/p\($0)".count) })
        let (p5, _) = try await peak(paths: 4, maxConcurrent: 5, target: 4)
        XCTAssertEqual(p5, 4)
        let (p0, r0) = try await peak(paths: 3, maxConcurrent: 0, target: 1)
        XCTAssertEqual(p0, 1, "maxConcurrent < 1 behaves like 1")
        XCTAssertEqual(r0.count, 3)
    }

    func testFailuresAndCachedPaths() async throws {
        let client = ScriptClient { request in
            switch request.path {
            case "/img/bad": return HTTPResponse(status: 500)
            case "/img/missing": return HTTPResponse(status: 404)
            case "/img/down": throw FeedError.transport("offline")
            default: return HTTPResponse(status: 200, body: bytes(request.path.count))
            }
        }
        let repo = ArticleRepository(api: api(client, .noRetries), images: DataCache(costLimit: 10_000))
        _ = try await repo.image(path: "/img/c")
        XCTAssertEqual(client.requestCount, 1)
        let results = try await repo.prefetchImages(["/img/a", "/img/bad", "/img/c", "/img/missing", "/img/down", "/img/e"],
                                                    maxConcurrent: 2)
        XCTAssertEqual(results, [
            .loaded(path: "/img/a", bytes: 6),
            .failed(path: "/img/bad", error: .http(status: 500)),
            .loaded(path: "/img/c", bytes: 6),
            .failed(path: "/img/missing", error: .http(status: 404)),
            .failed(path: "/img/down", error: .transport("offline")),
            .loaded(path: "/img/e", bytes: 6),
        ])
        XCTAssertEqual(client.requestCount, 6, "/img/c was cached: no request")
    }

    func testCancellation() async throws {
        let gate = HGate()
        let client = ScriptClient { _ in try await gate.wait(); return HTTPResponse(status: 200, body: bytes(1)) }
        let repo = ArticleRepository(api: api(client), images: DataCache(costLimit: 10_000))
        let task = Task { try await repo.prefetchImages((0..<6).map { "/img/\($0)" }, maxConcurrent: 2) }
        let started = await waitUntil { client.inProgress == 2 }
        XCTAssertTrue(started)
        task.cancel()
        let r = await outcome(of: task, within: .seconds(2))
        XCTAssertTrue(isCancellation(r), "prefetchImages must throw CancellationError, got \(String(describing: r))")
        let cancelled = await waitUntil(.seconds(2)) { client.cancelled == 2 }
        XCTAssertTrue(cancelled, "in-progress downloads must be cancelled (saw \(client.cancelled))")
        try await Task.sleep(for: .milliseconds(200))
        XCTAssertEqual(client.requestCount, 2, "no new downloads after cancellation")
        gate.open()
    }
}

