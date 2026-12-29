// swift-tools-version:6.0
// Build with: swift build -c release
// Bundle into .app: ./build.sh
import PackageDescription

let package = Package(
    name: "BrainstormMenuBar",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "BrainstormMenuBar",
            path: "Sources/BrainstormMenuBar"
        ),
    ]
)
