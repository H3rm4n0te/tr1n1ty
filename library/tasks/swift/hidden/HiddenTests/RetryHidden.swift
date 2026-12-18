import Foundation
import XCTest
import FeedKit

private struct OtherError: Error {}

final class RetryHidden: XCTestCase {
    func testDelaySchedule() {
        let d = RetryPolicy.default
        XCTAssertEqual(d.delay(beforeRetry: 1), .milliseconds(200))
        XCTAssertEqual(d.delay(beforeRetry: 2), .milliseconds(400))
        XCTAssertEqual(d.delay(beforeRetry: 3), .milliseconds(800))
        XCTAssertEqual(d.delay(beforeRetry: 5), .milliseconds(3200))
        XCTAssertEqual(d.delay(beforeRetry: 6), .seconds(5))
        let p = RetryPolicy(maxAttempts: 10, baseDelay: .milliseconds(150), maxDelay: .seconds(1))
        XCTAssertEqual((1...6).map { p.delay(beforeRetry: $0) },
                       [.milliseconds(150), .milliseconds(300), .milliseconds(600), .seconds(1), .seconds(1), .seconds(1)])
        XCTAssertEqual(p.delay(beforeRetry: 64), .seconds(1))
        XCTAssertEqual(p.delay(beforeRetry: 500), .seconds(1))
        XCTAssertEqual(RetryPolicy(baseDelay: .seconds(2), maxDelay: .seconds(30)).delay(beforeRetry: 4), .seconds(16))
    }

    func testFinalErrorsAreNotRetried() async throws {
        let p = RetryPolicy.default
        for status in [408, 429, 500, 502, 503, 599] {
            XCTAssertTrue(p.shouldRetry(FeedError.http(status: status)), "\(status)")
        }
        XCTAssertTrue(p.shouldRetry(FeedError.transport("reset")))
        for status in [400, 401, 403, 404, 409, 422, 501] {
            XCTAssertFalse(p.shouldRetry(FeedError.http(status: status)), "\(status)")
        }
        XCTAssertFalse(p.shouldRetry(FeedError.decoding("x")))
        XCTAssertFalse(p.shouldRetry(CancellationError()))
        XCTAssertFalse(p.shouldRetry(OtherError()))

        for status in [400, 401, 404, 501] {
            let client = ScriptClient { _ in HTTPResponse(status: status) }
            let sleeper = RecSleeper()
            let feed = FeedAPI(client: client, sleeper: sleeper)
            do {
                _ = try await feed.fetchArticle(id: "a1")
                XCTFail("expected an error for \(status)")
            } catch {
                XCTAssertEqual(error as? FeedError, .http(status: status))
            }
            XCTAssertEqual(client.requestCount, 1, "\(status)")
            XCTAssertEqual(sleeper.sleeps, [], "\(status)")
        }
    }

    func testRetrySequence() async throws {
        let client = ScriptClient { _ in HTTPResponse(status: 503) }
        let sleeper = RecSleeper()
        do {
            _ = try await FeedAPI(client: client, sleeper: sleeper).fetchImage(path: "/img/a.jpg")
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? FeedError, .http(status: 503))
        }
        XCTAssertEqual(client.requestCount, 4)
        XCTAssertEqual(sleeper.sleeps, [.milliseconds(200), .milliseconds(400), .milliseconds(800)])

        let calls = Counter()
        let flaky = ScriptClient { _ in
            if calls.inc() <= 2 { throw FeedError.transport("connection reset") }
            return HTTPResponse(status: 200, body: bytes(3))
        }
        let sleeper2 = RecSleeper()
        let data = try await FeedAPI(client: flaky, sleeper: sleeper2).fetchImage(path: "/img/b.jpg")
        XCTAssertEqual(data.count, 3)
        XCTAssertEqual(sleeper2.sleeps, [.milliseconds(200), .milliseconds(400)])

        let one = ScriptClient { _ in HTTPResponse(status: 500) }
        let sleeper3 = RecSleeper()
        _ = try? await FeedAPI(client: one, retryPolicy: .noRetries, sleeper: sleeper3).fetchImage(path: "/x")
        XCTAssertEqual(one.requestCount, 1)
        XCTAssertEqual(sleeper3.sleeps, [])
    }

    func testCancellationIsNotRetried() async throws {
        let client = ScriptClient { _ in throw CancellationError() }
        let sleeper = RecSleeper()
        do {
            _ = try await FeedAPI(client: client, sleeper: sleeper).fetchImage(path: "/img/a.jpg")
            XCTFail("expected an error")
        } catch {
            XCTAssertTrue(error is CancellationError, "got \(error)")
        }
        XCTAssertEqual(client.requestCount, 1)
        XCTAssertEqual(sleeper.sleeps, [])
    }
}
