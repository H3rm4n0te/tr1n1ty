# Task: fix the `FeedKit` Swift package and add image prefetching

This directory is `FeedKit`, the app-logic layer of a news reader app for iOS/macOS (the SwiftUI
views live in another repository). It is a Swift package, Swift 6 language mode, which means
**complete strict concurrency checking**: data races are compile errors.

    Package.swift                          one library target `FeedKit`, one test target
    Sources/FeedKit/HTTP.swift             HTTPRequest/HTTPResponse, `HTTPClient` protocol, `FeedError`
    Sources/FeedKit/Sleeper.swift          `Sleeper` protocol (injected wait, for testable retries)
    Sources/FeedKit/RetryPolicy.swift      exponential backoff policy (contract in its doc comments)
    Sources/FeedKit/FeedAPI.swift          typed API calls, retry loop
    Sources/FeedKit/Models.swift           `Article`, `FeedPage`, `Category` (Decodable)
    Sources/FeedKit/Decoding.swift         JSON decoder / timestamp parsing
    Sources/FeedKit/DataCache.swift        image cache actor: byte limit, LRU, request coalescing
    Sources/FeedKit/CacheMetrics.swift     counters actor
    Sources/FeedKit/ArticleRepository.swift  API + cache for the screens, thumbnails, prefetch (stub)
    Sources/FeedKit/FeedViewModel.swift    @MainActor state holder for the feed screen
    Tests/FeedKitTests/                    visible XCTest tests + fakes (`FakeHTTPClient`,
                                           `RecordingSleeper` = manual test clock, `Gate`)

Build and test with `swift build` and `swift test` (Swift 6.4, Linux; XCTest and swift-testing are
both available; there is no network, so no package dependencies). `swift test` passes, but users have
reported the bugs below. Your job:

1. **Find and fix the root cause of every bug report below**, so the code follows the contracts
   written here and in the doc comments of the source files (read them: they are the spec).
2. **Implement `ArticleRepository.prefetchImages(_:maxConcurrent:)`** exactly as specified below.
3. Keep the code compiling in Swift 6 language mode with complete concurrency checking. Do not use
   the escape hatches `@unchecked Sendable`, `nonisolated(unsafe)` or `@preconcurrency` anywhere in
   `Sources/` (the starter uses none). Use proper tools instead: actors, `Sendable` value types,
   `Synchronization.Mutex`, task groups, `withTaskCancellationHandler`, continuations, etc.
4. Keep the public API unchanged: every existing `public` type, case, property, initializer and
   method must keep its name, signature, labels and default arguments (`PrefetchResult` and
   `prefetchImages` included, they are already declared). You may add internal or private code and
   new files in `Sources/FeedKit/` freely, and new public API if you need it.
5. Do not modify the existing files in `Tests/FeedKitTests/`; you may add your own test files there.

Work in the current directory.

## How your work is graded (hidden tests)

The grader copies your package, **replaces `Package.swift` with the original** (plus one extra test
target) and **replaces `Tests/` with the original visible tests plus a hidden `HiddenTests` target**.
The hidden tests use `import FeedKit` (not `@testable`), so they see only the public API. Then:

- `swift build --build-tests` in Swift 6 mode. **If it does not compile, the score is 0.** Run
  `swift build` and `swift test` yourself before you finish.
- Each test runs in its own process with a timeout (a hang fails only that test). The hidden tests
  are regression tests for every bug report, tests of every contract stated in this file and the
  doc comments (including the edge cases), tests of the new feature, and a **seeded stress test**
  that runs hundreds of concurrent cache requests over a small key set with a deterministic fake
  loader, cancelling a random third of them at random points, and then checks: every request that
  was not cancelled got the correct data (never an error), cancelled ones got the correct data or
  `CancellationError`, nothing hangs, never two loads of one key at once (without cancellations),
  `totalCost <= costLimit`, and `totalCost` / `count` / `keysByRecency` / stored data are consistent.
- "Promptly" in the contracts means: while the shared download is still blocked (the tests block it
  with a gate), the cancelled call returns within 2 seconds.
- Scoring: visible tests 0.5, no escape hatches 0.5 (any escape hatch in `Sources/` also zeroes the
  2 stress-test points), decoding 3, retry 3, cache 5.5, cache stress 2, repository 1.5,
  view model 1.5, prefetch feature 2.5. Total 20.

## API notes (wire format of `GET /v1/articles` and `GET /v1/articles/<id>`)

    {"articles": [{"id": "a1", "title": "Hello", "author": "R. Writer",
                   "published_at": "2026-03-01T12:00:00.250Z", "updated_at": "2026-03-02T08:30:00Z",
                   "category": "tech", "image_url": "/img/a1.jpg", "tags": ["swift"]}],
     "next_cursor": "c2"}

- Keys are snake_case as shown. `author`, `updated_at`, `image_url` may be `null` or absent (-> nil).
  `tags` may be absent (-> `[]`). `next_cursor` is `null` or **absent** on the last page (-> nil).
- Timestamps are ISO-8601 / RFC 3339 date-times: `YYYY-MM-DDTHH:MM:SS`, optionally followed by a
  fraction of 1 to 6 digits, then `Z` or a `+HH:MM` / `-HH:MM` offset. Both with and without the
  fraction occur. Millisecond precision is enough. Anything else (e.g. a date without time, or a
  space instead of `T`) is invalid: `FeedDecoding.parseTimestamp` returns nil and decoding fails.
- `category` is one of `news`, `tech`, `sports`, `culture`; any other string (including `""`)
  decodes as `.unknown`. An unknown category never makes the article or the page fail.

## Bug reports

1. "Since the backend upgrade the feed stays empty. Log: `bad timestamp 2026-03-01T12:00:00Z`.
   Some timestamps from the new servers also carry an offset like `+02:00`."
2. "When one article of a page has the new category `podcast`, the whole page fails to load."
3. "The last page of the feed never loads (the server omits `next_cursor` there), and neither does
   any article without tags (the server omits empty `tags`)."
4. "Opening a deleted article (404) keeps the spinner up for over a second and the server sees 4
   requests for it. Only temporary failures should be retried. Also, after a request is cancelled,
   the server logs show the app retrying it."
5. "Retry delays are wrong: with the default policy the first retry waits 400 ms instead of 200 ms,
   and long retry chains wait far longer than `maxDelay`."
6. "The image cache throws out the wrong images. Room for 3 images: after showing A, B, C and then
   A again, loading D evicts C instead of B (B is the least recently used)."
7. "When two cells showing the same image appear at the same time, the image is often downloaded
   twice or more. Rarely a cell's image never appears at all: its request hangs forever."
8. "When a cell scrolls off screen, its image request is cancelled. If another cell was waiting for
   the same image, that cell gets a `CancellationError` instead of the image. And a cancelled
   request often keeps waiting until the download finishes instead of returning right away."
9. "Leaving the article list cancels the task that runs `thumbnails(for:)`, but the server logs show
   the downloads continuing. And when one thumbnail fails, the call waits for all the other
   downloads before it reports the error."
10. "Pull-to-refresh twice quickly: sometimes the list shows the older articles after both refreshes
    finished (the first refresh's response arrived last). Also, the list sometimes contains the same
    article twice (pages can overlap when new articles are published while scrolling)."

Besides these reports, the cache must follow its whole contract in `DataCache.swift`, including: data
larger than `costLimit` is returned but neither stored nor evicting anything, and when **every**
caller waiting for a load has been cancelled, the load's task is cancelled, its result is discarded
(not stored, even if the loader returns data anyway) and the next request for that key starts a new
load. "Use" for LRU means being stored or being returned as a hit by `data(for:loader:)`.

`FeedViewModel` rules (in addition to its doc comment):
- If `refresh()` is called while an earlier `refresh()` is still running, the newer call wins: when
  the earlier one finishes later, its result or its error must not change `articles`, `nextCursor`
  or `phase`.
- `articles` never contains two articles with the same `id`: when a page (from `refresh()` or
  `loadMore()`) contains an id that is already in the list, or twice in the same page, only the
  first occurrence is kept, in order.

`ArticleRepository.thumbnails(for:)` contract: downloads run concurrently (one per article with an
`imagePath`); if the calling task is cancelled, every download still in progress is cancelled (the
`HTTPClient.send` calls see the cancellation) and `CancellationError` is thrown promptly; if one
download fails, the other downloads still in progress are cancelled and that error is thrown promptly.

Note: `thumbnails(for:)` and `prefetchImages` load through the image cache, so their cancellation
behavior depends on the cache's cancellation contract (a cancelled sole caller cancels the load).

## New feature: `prefetchImages(_:maxConcurrent:)`

```swift
public enum PrefetchResult: Sendable, Equatable {
    case loaded(path: String, bytes: Int)
    case failed(path: String, error: FeedError)
}
// in ArticleRepository:
public func prefetchImages(_ paths: [String], maxConcurrent: Int) async throws -> [PrefetchResult]
```

- Loads every path through the image cache exactly like `image(path:)` (cache key = path, so the
  API retry policy applies, already cached paths cause no request, duplicate paths are downloaded
  once).
- At most `maxConcurrent` image loads run at the same time, and when enough paths are left,
  exactly `maxConcurrent` run at the same time (not one by one). `maxConcurrent < 1` behaves like 1.
  Use structured concurrency (a task group).
- Returns exactly one result per input path, **in input order** (duplicates included, each with its
  own result): `.loaded(path:bytes:)` with the data's byte count, or `.failed(path:error:)` with the
  `FeedError` that the load threw (a non-`FeedError` error becomes `.transport(String(describing:))`).
  A failure does not stop the other paths. `[]` for no paths.
- If the calling task is cancelled: no new loads start, the loads in progress are cancelled, and the
  function throws `CancellationError` promptly.
