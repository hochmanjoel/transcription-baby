import Foundation

/// Thin wrapper around `brainstorm run --json` as a child process.
///
/// Parses one JSON object per line of stdout into `PipelineEvent` values and
/// streams them via an `AsyncThrowingStream`. Cancellation: `cancel()` sends
/// SIGINT to the child. The in-flight file stays in unprocessed/ so it can be
/// run again.
///
/// Implemented as an actor so the `process` reference is safely shared between
/// the streaming task (which sets it) and `cancel()` (which reads it).
actor PipelineRunner {

    enum RunnerError: Error, LocalizedError {
        case binaryNotFound
        case launchFailed(String)
        case nonZeroExit(Int32)

        var errorDescription: String? {
            switch self {
            case .binaryNotFound:
                return "Couldn't find `brainstorm` on PATH. Install with: pip install -e /path/to/transcription-baby"
            case .launchFailed(let msg):
                return "Couldn't launch brainstorm: \(msg)"
            case .nonZeroExit(let code):
                return "brainstorm exited with code \(code)"
            }
        }
    }

    private var process: Process?

    /// Spawn `brainstorm run --json` and yield events as they arrive.
    nonisolated func runStream() -> AsyncThrowingStream<PipelineEvent, Error> {
        AsyncThrowingStream { continuation in
            Task {
                do {
                    try await self.runProcess(continuation: continuation)
                } catch {
                    continuation.finish(throwing: error)
                }
            }
        }
    }

    func cancel() {
        process?.interrupt()
    }

    // MARK: - Implementation

    private func runProcess(continuation: AsyncThrowingStream<PipelineEvent, Error>.Continuation) async throws {
        guard let binary = BrainstormCLI.findBinary() else {
            throw RunnerError.binaryNotFound
        }

        let p = Process()
        p.executableURL = URL(fileURLWithPath: binary)
        p.arguments = ["run", "--json"]
        // BRAINSTORM_NOTIFY_HANDLED_BY_APP suppresses the CLI's osascript
        // notifications: this Swift app fires UNUserNotifications from the
        // event stream instead, attributed to "Transcription Baby" with
        // stable permissions. Without this, the user gets duplicate (or
        // worse, only the silently-failing osascript) notifications.
        var env = BrainstormCLI.envWithAugmentedPath()
        env["BRAINSTORM_NOTIFY_HANDLED_BY_APP"] = "1"
        p.environment = env

        let stdoutPipe = Pipe()
        let stderrPipe = Pipe()
        p.standardOutput = stdoutPipe
        p.standardError = stderrPipe

        do {
            try p.run()
        } catch {
            throw RunnerError.launchFailed(error.localizedDescription)
        }

        process = p

        // Drain stderr so the pipe doesn't fill and block the child. We don't
        // forward stderr lines to the UI — the CLI emits everything important
        // on stdout in --json mode.
        let stderrTask = Task.detached {
            for try await _ in stderrPipe.fileHandleForReading.bytes.lines {
                // discard
            }
        }

        let decoder = JSONDecoder()
        do {
            for try await line in stdoutPipe.fileHandleForReading.bytes.lines {
                if line.isEmpty { continue }
                guard let data = line.data(using: .utf8) else { continue }
                if let event = try? decoder.decode(PipelineEvent.self, from: data) {
                    continuation.yield(event)
                } else {
                    continuation.yield(.log(level: .warn, message: "[unparsed] \(line)"))
                }
            }
        } catch {
            // Read error — pipe closed unexpectedly. Fall through to wait/exit.
        }

        stderrTask.cancel()

        // Wait for the process to exit on a background thread (don't block the actor).
        await withCheckedContinuation { (cont: CheckedContinuation<Void, Never>) in
            DispatchQueue.global().async {
                p.waitUntilExit()
                cont.resume()
            }
        }

        process = nil

        // Exit codes: 0 = clean. 1 = "files failed but ran cleanly" (queue continued).
        // 130 = SIGINT (cancellation). Anything else is unexpected.
        let exit = p.terminationStatus
        if exit == 0 || exit == 1 || exit == 130 {
            continuation.finish()
        } else {
            continuation.finish(throwing: RunnerError.nonZeroExit(exit))
        }
    }
}
