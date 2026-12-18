import Foundation
import Synchronization
import XCTest
@testable import FeedKit

final class CacheTests: XCTestCase {
    func testHitDoesNotCallLoader() async throws {
        let cache = DataCache(costLimit: 100)
        let loads = Mutex(0)
        for _ in 0..<3 {
            let data = try await cache.data(for: "k") {
                loads.withLock { $0 += 1 }
                return bytes(10)
            }
            XCTAssertEqual(data.count, 10)
        }
        XCTAssertEqual(loads.withLock { $0 }, 1)
        let totalCost = await cache.totalCost
        XCTAssertEqual(totalCost, 10)
    }

    func testEvictsOldestWhenFull() async throws {
        let cache = DataCache(costLimit: 30)
        for key in ["a", "b", "c", "d"] {
            _ = try await cache.data(for: key) { bytes(10) }
        }
        let keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["b", "c", "d"])
        let totalCost = await cache.totalCost
        XCTAssertEqual(totalCost, 30)
    }

    func testLoaderErrorIsThrownAndNotStored() async throws {
        let cache = DataCache(costLimit: 100)
        do {
            _ = try await cache.data(for: "k") { throw FeedError.http(status: 500) }
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? FeedError, .http(status: 500))
        }
        let contains = await cache.contains("k")
        XCTAssertFalse(contains)
    }
}
