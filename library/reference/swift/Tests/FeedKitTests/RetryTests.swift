import Foundation
import XCTest
@testable import FeedKit

final class RetryTests: XCTestCase {
    func testRetriesServerErrorThenSucceeds() async throws {
        let calls = Mutex(0)
        let client = FakeHTTPClient { _ in
            let n = calls.withLock { $0 += 1; return $0 }
            return n < 3 ? HTTPResponse(status: 503) : HTTPResponse(status: 200, body: bytes(4))
        }
        let sleeper = RecordingSleeper()
        let api = FeedAPI(client: client, sleeper: sleeper)
        let data = try await api.fetchImage(path: "/img/x.jpg")
        XCTAssertEqual(data.count, 4)
        XCTAssertEqual(client.requestCount, 3)
        XCTAssertEqual(sleeper.sleeps.count, 2)
    }

    func testDecodingErrorIsNotRetried() async throws {
        let client = FakeHTTPClient(routes: ["/v1/articles/a1": json("{not json")])
        let sleeper = RecordingSleeper()
        let api = FeedAPI(client: client, sleeper: sleeper)
        do {
            _ = try await api.fetchArticle(id: "a1")
            XCTFail("expected an error")
        } catch let error as FeedError {
            guard case .decoding = error else { return XCTFail("got \(error)") }
        }
        XCTAssertEqual(client.requestCount, 1)
        XCTAssertEqual(sleeper.sleeps, [])
    }
}

import Synchronization
