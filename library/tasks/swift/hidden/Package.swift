// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "FeedKit",
    platforms: [.macOS(.v15), .iOS(.v18)],
    products: [
        .library(name: "FeedKit", targets: ["FeedKit"]),
    ],
    targets: [
        .target(name: "FeedKit"),
        .testTarget(name: "FeedKitTests", dependencies: ["FeedKit"]),
        .testTarget(name: "HiddenTests", dependencies: ["FeedKit"]),
    ],
    swiftLanguageModes: [.v6]
)
