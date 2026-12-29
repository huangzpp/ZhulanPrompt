// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "ZhulanPrompt",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "ClarifyCore", targets: ["ClarifyCore"]),
        .executable(name: "Mingyi", targets: ["Mingyi"]),
        .executable(name: "MingyiChecks", targets: ["MingyiChecks"])
    ],
    targets: [
        .target(name: "ClarifyCore"),
        .executableTarget(name: "Mingyi", dependencies: ["ClarifyCore"]),
        .executableTarget(name: "MingyiChecks", dependencies: ["ClarifyCore"], path: "Tests/ClarifyCoreTests")
    ],
    swiftLanguageVersions: [.v5]
)
