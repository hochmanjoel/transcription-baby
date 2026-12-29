import Foundation

/// Shells out to `brainstorm config --show` and parses the resolved output.
/// This way the menu bar app sees exactly the same paths the CLI will use,
/// without us needing to read TOML in Swift.
struct Config {
    let unprocessed: URL
    let vault: URL
    let audioArchive: URL
    let stateDir: URL    // for recent.json reads

    /// Defaults aligned with the Python CLI. Used as fallback if `brainstorm config --show` fails.
    static let fallback: Config = {
        let home = NSHomeDirectory()
        return Config(
            unprocessed: URL(fileURLWithPath: "\(home)/Documents/Transcription Baby/unprocessed"),
            vault: URL(fileURLWithPath: "\(home)/Documents/Transcription Baby"),
            audioArchive: URL(fileURLWithPath: "\(home)/Documents/Transcription Baby/audio-archive"),
            stateDir: URL(fileURLWithPath: "\(home)/.local/state/brainstorm-transcriber")
        )
    }()

    static func load() -> Config {
        guard let binary = BrainstormCLI.findBinary() else {
            return fallback
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: binary)
        p.arguments = ["config", "--show"]
        p.environment = BrainstormCLI.envWithAugmentedPath()
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = Pipe()
        do {
            try p.run()
            p.waitUntilExit()
            if p.terminationStatus != 0 { return fallback }
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            guard let text = String(data: data, encoding: .utf8) else { return fallback }
            return parse(text) ?? fallback
        } catch {
            return fallback
        }
    }

    /// Parse the `config --show` output. Format:
    ///   config_file: /path
    ///   [paths]
    ///     unprocessed    = /path
    ///     vault          = /path
    ///     audio_archive  = /path
    ///     prompt_dir     = None
    ///   [transcription]
    ///   ...
    /// Backward-compat: also accepts the legacy `drop_folder` field name.
    static func parse(_ text: String) -> Config? {
        var paths: [String: String] = [:]
        var inPaths = false
        for rawLine in text.split(separator: "\n", omittingEmptySubsequences: false) {
            let line = rawLine.trimmingCharacters(in: .whitespaces)
            if line == "[paths]" { inPaths = true; continue }
            if line.hasPrefix("[") { inPaths = false; continue }
            if !inPaths { continue }
            // Lines look like: `unprocessed    = /path`
            guard let eq = line.firstIndex(of: "=") else { continue }
            let key = line[..<eq].trimmingCharacters(in: .whitespaces)
            let value = line[line.index(after: eq)...].trimmingCharacters(in: .whitespaces)
            paths[key] = value
        }

        guard let unprocessed = paths["unprocessed"] ?? paths["drop_folder"],
              let vault = paths["vault"],
              let archive = paths["audio_archive"] else {
            return nil
        }

        let home = NSHomeDirectory()
        return Config(
            unprocessed: URL(fileURLWithPath: unprocessed),
            vault: URL(fileURLWithPath: vault),
            audioArchive: URL(fileURLWithPath: archive),
            stateDir: URL(fileURLWithPath: "\(home)/.local/state/brainstorm-transcriber")
        )
    }
}
