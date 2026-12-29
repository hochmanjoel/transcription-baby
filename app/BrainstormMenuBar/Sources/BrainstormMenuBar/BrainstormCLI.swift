import Foundation

/// Static helpers for finding + invoking the Python `brainstorm` CLI.
/// Kept actor-free so anything can call them.
enum BrainstormCLI {
    /// Find the `brainstorm` binary by checking common pip/Homebrew install
    /// locations. GUI-launched processes don't inherit the user's shell PATH,
    /// so we can't rely on /bin/sh -c command -v.
    static func findBinary() -> String? {
        let candidates: [String] = [
            "/opt/homebrew/bin/brainstorm",
            "/usr/local/bin/brainstorm",
            "\(NSHomeDirectory())/.local/bin/brainstorm",
        ]
        for path in candidates {
            if FileManager.default.isExecutableFile(atPath: path) {
                return path
            }
        }
        // Last-resort: ask /bin/sh as a login shell to resolve via the user's PATH
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-l", "-c", "command -v brainstorm"]
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = Pipe()
        do {
            try p.run()
            p.waitUntilExit()
            if p.terminationStatus == 0 {
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                let path = String(data: data, encoding: .utf8)?
                    .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                if !path.isEmpty && FileManager.default.isExecutableFile(atPath: path) {
                    return path
                }
            }
        } catch {
            // ignored
        }
        return nil
    }

    static func envWithAugmentedPath() -> [String: String] {
        var env = ProcessInfo.processInfo.environment
        let bonus = "/opt/homebrew/bin:/usr/local/bin:\(NSHomeDirectory())/.local/bin"
        env["PATH"] = bonus + ":" + (env["PATH"] ?? "/usr/bin:/bin")
        return env
    }
}
