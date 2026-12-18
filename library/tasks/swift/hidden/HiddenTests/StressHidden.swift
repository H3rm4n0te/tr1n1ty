import Foundation
import Synchronization
import XCTest
import FeedKit

/// Tracks loads per key: how many run at the same time, and how many ran in total.
private final class LoadTracker: Sendable {
    private struct State { var active: [String: Int] = [:]; var maxActive = 0; var total = 0 }
    private let m = Mutex(State())
    func begin(_ key: String) {
        m.withLock { s in
            s.active[key, default: 0] += 1
            s.maxActive = max(s.maxActive, s.active[key]!)
            s.total += 1
        }
    }
    func end(_ key: String) { m.withLock { $0.active[key, default: 0] -= 1 } }
    var maxActive: Int { m.withLock { $0.maxActive } }
    var total: Int { m.withLock { $0.total } }
}

private let keyCount = 16
private func size(_ k: Int) -> Int { 6 + (k * 7) % 29 }
private func expected(_ k: Int) -> Data { Data(repeating: UInt8(k + 1), count: size(k)) }

private enum Outcome: Sendable { case value(Int, Data), cancelled(Int, Data?), error(String) }

private func checkConsistency(_ cache: DataCache, limit: Int, file: StaticString = #filePath, line: UInt = #line) async {
    let keys = await cache.keysByRecency
    let count = await cache.count
    let cost = await cache.totalCost
    XCTAssertEqual(Set(keys).count, keys.count, "duplicate keys in recency list", file: file, line: line)
    XCTAssertEqual(keys.count, count, "count vs keysByRecency", file: file, line: line)
    XCTAssertLessThanOrEqual(cost, limit, "memory limit exceeded", file: file, line: line)
    var sum = 0
    for key in keys {
        guard let d = await cache.cachedData(for: key) else { XCTFail("listed key \(key) has no data", file: file, line: line); continue }
        let k = Int(key.dropFirst())!
        XCTAssertEqual(d, expected(k), "stored data for \(key) is wrong", file: file, line: line)
        sum += d.count
    }
    XCTAssertEqual(sum, cost, "totalCost != sum of stored sizes", file: file, line: line)
}

final class StressHidden: XCTestCase {
    private func runStress(seed: UInt64, requests: Int, cancelPercent: Int) async throws {
        let limit = 160
        let cache = DataCache(costLimit: limit)
        let tracker = LoadTracker()
        var rng = SplitMix(seed: seed)
        struct Plan: Sendable { let key: Int; let preYields: Int; let loadYields: Int; let cancelAfter: Int? }
        var plans: [Plan] = []
        for _ in 0..<requests {
            let cancel = Int(rng.next() % 100) < cancelPercent
            plans.append(Plan(key: Int(rng.next() % UInt64(keyCount)), preYields: Int(rng.next() % 20),
                              loadYields: 1 + Int(rng.next() % 30), cancelAfter: cancel ? Int(rng.next() % 40) : nil))
        }
        let work = Task { () -> [Outcome] in
            await withTaskGroup(of: Outcome.self) { group in
                for plan in plans {
                    let key = "k\(plan.key)"
                    let request = Task { () throws -> Data in
                        for _ in 0..<plan.preYields { await Task.yield() }
                        return try await cache.data(for: key) {
                            tracker.begin(key)
                            defer { tracker.end(key) }
                            for _ in 0..<plan.loadYields {
                                await Task.yield()
                                try Task.checkCancellation()
                            }
                            return expected(plan.key)
                        }
                    }
                    group.addTask {
                        if let n = plan.cancelAfter {
                            for _ in 0..<n { await Task.yield() }
                            request.cancel()
                            switch await request.result {
                            case .success(let d): return .cancelled(plan.key, d)
                            case .failure(let e): return e is CancellationError ? .cancelled(plan.key, nil) : .error("cancelled request got \(e)")
                            }
                        }
                        switch await request.result {
                        case .success(let d): return .value(plan.key, d)
                        case .failure(let e): return .error("request that was not cancelled failed: \(e)")
                        }
                    }
                }
                var all: [Outcome] = []
                for await o in group { all.append(o) }
                return all
            }
        }
        guard let result = await outcome(of: Task { await work.value }, within: .seconds(10)) else {
            XCTFail("seed \(seed): requests did not all finish within 10 s (lost waiters / hang)")
            throw CancellationError()
        }
        let outcomes = try result.get()
        XCTAssertEqual(outcomes.count, requests)
        var errors: [String] = []
        for o in outcomes {
            switch o {
            case .value(let k, let d): if d != expected(k) { errors.append("wrong data for k\(k)") }
            case .cancelled(let k, let d): if let d, d != expected(k) { errors.append("wrong data for cancelled k\(k)") }
            case .error(let e): errors.append(e)
            }
        }
        XCTAssertEqual(errors.count, 0, "seed \(seed): \(errors.prefix(3))")
        if cancelPercent == 0 {
            XCTAssertEqual(tracker.maxActive, 1, "seed \(seed): two loads of one key ran at the same time")
        }
        XCTAssertLessThanOrEqual(tracker.total, requests)
        await checkConsistency(cache, limit: limit)
        // Everything settles: each key can still be loaded and is correct.
        for k in 0..<keyCount {
            let d = try await cache.data(for: "k\(k)") { expected(k) }
            XCTAssertEqual(d, expected(k))
        }
        await checkConsistency(cache, limit: limit)
    }

    func testStressWithoutCancellation() async throws {
        for seed: UInt64 in [11, 12, 13] {
            try await runStress(seed: seed, requests: 400, cancelPercent: 0)
        }
    }

    func testStressWithCancellation() async throws {
        for seed: UInt64 in [21, 22, 23] {
            try await runStress(seed: seed, requests: 400, cancelPercent: 35)
        }
    }
}
