import Foundation
import XCTest
import FeedKit

final class CacheHidden: XCTestCase {
    func testLRUOrderAfterHits() async throws {
        let cache = DataCache(costLimit: 30)
        for key in ["a", "b", "c"] { _ = try await cache.data(for: key) { bytes(10) } }
        _ = try await cache.data(for: "a") { XCTFail("a is cached"); return bytes(10) }
        var keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["b", "c", "a"])
        _ = try await cache.data(for: "d") { bytes(10) }
        keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["c", "a", "d"], "b was least recently used")
        // peeking is not a use
        _ = await cache.cachedData(for: "c")
        _ = await cache.contains("c")
        _ = try await cache.data(for: "a") { bytes(10) }
        _ = try await cache.data(for: "e") { bytes(10) }
        keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["d", "a", "e"], "c was least recently used")
        let cost = await cache.totalCost
        XCTAssertEqual(cost, 30)
        // a hit on the middle entry, then two inserts
        _ = try await cache.data(for: "a") { bytes(10) }
        _ = try await cache.data(for: "f") { bytes(5) }
        _ = try await cache.data(for: "g") { bytes(5) }
        keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["e", "a", "f", "g"])
    }

    func testOversizedDataIsNotStored() async throws {
        let cache = DataCache(costLimit: 30)
        _ = try await cache.data(for: "a") { bytes(10) }
        _ = try await cache.data(for: "b") { bytes(15) }
        let loads = Counter()
        for _ in 0..<2 {
            let big = try await cache.data(for: "big") { loads.inc(); return bytes(31) }
            XCTAssertEqual(big.count, 31)
        }
        XCTAssertEqual(loads.value, 2, "oversized data is not stored, so it is loaded again")
        let keys = await cache.keysByRecency
        XCTAssertEqual(keys, ["a", "b"])
        let cost = await cache.totalCost
        XCTAssertEqual(cost, 25)
        let exact = try await cache.data(for: "exact") { bytes(30) }
        XCTAssertEqual(exact.count, 30)
        let after = await cache.keysByRecency
        XCTAssertEqual(after, ["exact"])
    }

    func testConcurrentRequestsShareOneLoad() async throws {
        let cache = DataCache(costLimit: 10_000)
        let gate = HGate()
        let loads = Counter()
        let keys = (0..<20).map { "k\($0)" }
        let results = try await withThrowingTaskGroup(of: (String, Int).self) { group in
            for key in keys {
                for _ in 0..<5 {
                    group.addTask {
                        let d = try await cache.data(for: key) {
                            loads.inc()
                            try await gate.wait()
                            return bytes(key.count)
                        }
                        return (key, d.count)
                    }
                }
            }
            try? await Task.sleep(for: .milliseconds(300))
            gate.open()
            var all: [(String, Int)] = []
            for try await r in group { all.append(r) }
            return all
        }
        XCTAssertEqual(results.count, 100)
        for (key, n) in results { XCTAssertEqual(n, key.count) }
        XCTAssertEqual(loads.value, 20, "one load per key")
        let count = await cache.count
        XCTAssertEqual(count, 20)
    }

    func testCancelledFirstCallerDoesNotFailOthers() async throws {
        let cache = DataCache(costLimit: 1_000)
        let gate = HGate()
        let loads = Counter()
        let loader: @Sendable () async throws -> Data = {
            loads.inc()
            try await gate.wait()
            return bytes(12)
        }
        let first = Task { try await cache.data(for: "k", loader: loader) }
        let started = await waitUntil { loads.value == 1 }
        XCTAssertTrue(started)
        let second = Task { try await cache.data(for: "k", loader: loader) }
        let third = Task { try await cache.data(for: "k", loader: loader) }
        try await Task.sleep(for: .milliseconds(150))
        first.cancel()
        try await Task.sleep(for: .milliseconds(150))
        gate.open()
        let r2 = await outcome(of: second)
        let r3 = await outcome(of: third)
        XCTAssertEqual(try r2?.get().count, 12)
        XCTAssertEqual(try r3?.get().count, 12)
        XCTAssertEqual(loads.value, 1)
        let stored = await cache.contains("k")
        XCTAssertTrue(stored)
        let r1 = await outcome(of: first)
        XCTAssertNotNil(r1)
    }

    func testCancelledWaiterReturnsPromptly() async throws {
        let cache = DataCache(costLimit: 1_000)
        let gate = HGate()
        let loads = Counter()
        let loader: @Sendable () async throws -> Data = {
            loads.inc()
            try await gate.wait()
            return bytes(8)
        }
        let first = Task { try await cache.data(for: "k", loader: loader) }
        _ = await waitUntil { loads.value == 1 }
        let second = Task { try await cache.data(for: "k", loader: loader) }
        try await Task.sleep(for: .milliseconds(150))
        second.cancel()
        let r2 = await outcome(of: second, within: .seconds(2))
        XCTAssertTrue(isCancellation(r2), "cancelled waiter must throw CancellationError before the load ends, got \(String(describing: r2))")
        gate.open()
        let r1 = await outcome(of: first)
        XCTAssertEqual(try r1?.get().count, 8)
        // and the leader too
        let gate2 = HGate()
        let lead = Task { try await cache.data(for: "j") { try await gate2.wait(); return bytes(3) } }
        try await Task.sleep(for: .milliseconds(100))
        let follower = Task { try await cache.data(for: "j") { bytes(3) } }
        try await Task.sleep(for: .milliseconds(100))
        lead.cancel()
        let rl = await outcome(of: lead, within: .seconds(2))
        XCTAssertTrue(isCancellation(rl), "cancelled first caller must throw CancellationError, got \(String(describing: rl))")
        gate2.open()
        let rf = await outcome(of: follower)
        XCTAssertEqual(try rf?.get().count, 3)
        XCTAssertEqual(loads.value, 1)
    }

    func testAllCallersCancelledCancelsTheLoad() async throws {
        let cache = DataCache(costLimit: 1_000)
        let gate = HGate()
        let sawCancel = Flag()
        let loads = Counter()
        let loader: @Sendable () async throws -> Data = {
            loads.inc()
            do { try await gate.wait() } catch { sawCancel.set() }
            return bytes(9)  // ignores cancellation: the result must be discarded
        }
        let a = Task { try await cache.data(for: "k", loader: loader) }
        _ = await waitUntil { loads.value == 1 }
        let b = Task { try await cache.data(for: "k", loader: loader) }
        try await Task.sleep(for: .milliseconds(150))
        a.cancel()
        b.cancel()
        let loadCancelled = await waitUntil(.seconds(2)) { sawCancel.value }
        XCTAssertTrue(loadCancelled, "the load's task must be cancelled when every caller is cancelled")
        let ra = await outcome(of: a)
        let rb = await outcome(of: b)
        XCTAssertTrue(isCancellation(ra), "\(String(describing: ra))")
        XCTAssertTrue(isCancellation(rb), "\(String(describing: rb))")
        try await Task.sleep(for: .milliseconds(200))
        let stored = await cache.contains("k")
        XCTAssertFalse(stored, "the result of a cancelled load is discarded")
        let fresh = Task { try await cache.data(for: "k") { loads.inc(); return bytes(4) } }
        let rf = await outcome(of: fresh)
        XCTAssertEqual(try rf?.get().count, 4)
        XCTAssertEqual(loads.value, 2)
    }
}
