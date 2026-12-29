import Foundation
import Observation

/// Single source of truth for the menu bar UI. Observed by SwiftUI views.
@MainActor
@Observable
final class AppState {

    // Resolved config (paths)
    var config: Config = Config.fallback

    // Drop folder state (kept in sync via FSEvents)
    var pending: [PendingFile] = []
    var failedCount: Int = 0

    /// Pending files excluding the one currently being processed. The in-flight
    /// file is still on disk in unprocessed/ until the pipeline moves it to
    /// archive at the end of run_one — but we don't want to show it in BOTH
    /// the action row and the pending list. The action row owns the in-flight
    /// file's display.
    var actualPending: [PendingFile] {
        guard let inFlight = currentRun?.currentFile else { return pending }
        return pending.filter { $0.url.lastPathComponent != inFlight }
    }

    // Recent runs (read from recent.json)
    var recent: [RecentEntry] = []

    // Run-in-progress state
    var currentRun: RunStatus? = nil

    // Last run's outcome summary (cleared when next run starts)
    var lastRunSummary: RunSummary? = nil

    // App-level non-fatal error to surface to the user
    var error: AppError? = nil

    // Recent log entries from the CLI (last 20)
    var recentLog: [LogEntry] = []

    private var unprocessedObserver: UnprocessedObserver?
    private var ledgerReader: LedgerReader?
    private var currentRunReader: CurrentRunReader?
    private var currentRunner: PipelineRunner?
    private var didBootstrap = false

    func bootstrap() {
        // IDEMPOTENT: `.task` in SwiftUI can fire multiple times across panel
        // open/close cycles, and each call created fresh FSEvent observers while
        // overwriting the previous ones. The old observers' FSEventStreams never
        // got invalidated, so their callbacks fired on deallocated instances
        // → SIGSEGV at URL.path.getter on a zombie object. Observed 4 crashes
        // before the guard was added.
        if didBootstrap { return }
        didBootstrap = true

        // Request notification permission once. macOS prompts the user the
        // first time only; subsequent launches are a no-op. Notifications
        // are now owned by this app (was osascript in Python's notify.py)
        // so the permission entry shows up as "Transcription Baby" in
        // System Settings → Notifications instead of Script Editor.
        Notifier.requestPermissionIfNeeded()

        config = Config.load()

        if BrainstormCLI.findBinary() == nil {
            error = AppError(
                title: "brainstorm CLI not found",
                detail: "Install the CLI with `pip install -e /path/to/transcription-baby` and make sure `brainstorm` is on PATH."
            )
        }

        let observer = UnprocessedObserver(url: config.unprocessed) { [weak self] pending, failed in
            self?.pending = pending
            self?.failedCount = failed
        }
        observer.start()
        unprocessedObserver = observer

        let ledgerPath = config.stateDir.appendingPathComponent("recent.json")
        let reader = LedgerReader(path: ledgerPath) { [weak self] entries in
            self?.recent = entries
        }
        reader.start()
        ledgerReader = reader

        // Watch the cross-process current_run.json so we can show progress for
        // CLI invocations triggered from outside this app (Shortcut, terminal).
        let statusPath = config.stateDir.appendingPathComponent("current_run.json")
        let runReader = CurrentRunReader(path: statusPath) { [weak self] status in
            self?.applyCurrentRunStatus(status)
        }
        runReader.start()
        currentRunReader = runReader
    }

    /// Apply a status from the cross-process status file. This is the SOLE
    /// driver of `currentRun` regardless of who spawned the CLI subprocess.
    private func applyCurrentRunStatus(_ status: CurrentRunStatus?) {
        guard let s = status else {
            currentRun = nil
            return
        }
        currentRun = RunStatus(
            filesTotal: s.filesTotal ?? 1,
            filesProcessed: s.filesProcessed ?? 0,
            currentFile: s.file,
            currentStage: s.stage,
            currentStageDetail: stageDetail(stage: s.stage, chunkIndex: s.chunkIndex, chunkTotal: s.chunkTotal)
        )
        currentRun?.currentDuration = s.fileDurationSeconds
    }

    private func stageDetail(stage: String?, chunkIndex: Int?, chunkTotal: Int?) -> String? {
        guard stage == "extract" else { return nil }
        if let i = chunkIndex, let t = chunkTotal {
            return "chunk \(i + 1) of \(t)"
        }
        if let t = chunkTotal {
            return "\(t) chunks"
        }
        return nil
    }

    /// Process every file in the drop folder via `brainstorm run --json`.
    /// The `currentRun` panel state is now driven by CurrentRunReader (which
    /// watches the cross-process status file), so we don't seed it here. This
    /// runner consumes events purely for the activity log.
    func runProcessAll() {
        guard currentRun == nil else { return }
        lastRunSummary = nil

        let runner = PipelineRunner()
        currentRunner = runner

        Task {
            do {
                for try await event in runner.runStream() {
                    apply(event)
                }
                currentRunner = nil
            } catch {
                self.error = AppError(
                    title: "Run failed",
                    detail: error.localizedDescription
                )
                currentRun = nil
                currentRunner = nil
            }
        }
    }

    func cancelRun() {
        guard let runner = currentRunner else { return }
        Task { await runner.cancel() }
    }

    func revealInFinder(_ url: URL) {
        NSWorkspaceProxy.activateFileViewerSelecting([url])
    }

    func openInFinder(_ url: URL) {
        NSWorkspaceProxy.openURL(url)
    }

    // MARK: - Event reducer
    //
    // currentRun is driven by CurrentRunReader (file watcher); this reducer
    // only feeds the activity log + last-run summary. We keep consuming
    // events from the menu-bar-spawned subprocess so the activity log
    // captures warnings, completions, and failures during batch runs.
    private func apply(_ event: PipelineEvent) {
        switch event {
        case .queueStart, .stage, .stageDone:
            break  // covered by CurrentRunReader

        case .fileStart(let file, _):
            // currentRun is driven by CurrentRunReader; notifications are
            // ours. (Python's notify.py is suppressed when the CLI is
            // spawned from this app — see BRAINSTORM_NOTIFY_HANDLED_BY_APP
            // in PipelineRunner.)
            Notifier.notifyStart(file: file)

        case .fileDone(_, let slug, let summaryPath):
            appendLog(.info, "Completed: \(slug)")
            Notifier.notifyDone(slug: slug, summaryPath: summaryPath)

        case .fileFailed(let file, let stage, let error, _):
            appendLog(.error, "\(file) failed at \(stage): \(error)")
            Notifier.notifyFail(file: file, reason: error)

        case .queueDone(let succeeded, let failed):
            lastRunSummary = RunSummary(succeeded: succeeded, failed: failed)
            Notifier.notifyQueueDone(succeeded: succeeded, failed: failed)

        case .log(let level, let message):
            appendLog(level, message)

        case .unknown:
            break
        }
    }

    private func appendLog(_ level: PipelineEvent.LogLevel, _ message: String) {
        recentLog.append(LogEntry(level: level, message: message, timestamp: Date()))
        if recentLog.count > 20 {
            recentLog.removeFirst(recentLog.count - 20)
        }
    }
}

// MARK: - Helper types

struct RunStatus: Equatable {
    var filesTotal: Int
    var filesProcessed: Int
    var currentFile: String?
    var currentDuration: Double?
    var currentStage: String?
    var currentStageDetail: String?

    init(filesTotal: Int, filesProcessed: Int, currentFile: String?, currentStage: String?, currentStageDetail: String?) {
        self.filesTotal = filesTotal
        self.filesProcessed = filesProcessed
        self.currentFile = currentFile
        self.currentStage = currentStage
        self.currentStageDetail = currentStageDetail
        self.currentDuration = nil
    }
}

struct RunSummary: Equatable {
    let succeeded: Int
    let failed: Int
}

struct LogEntry: Identifiable {
    let id = UUID()
    let level: PipelineEvent.LogLevel
    let message: String
    let timestamp: Date
}

struct AppError: Equatable {
    let title: String
    let detail: String
}

/// Thin AppKit wrapper used from view-layer code so we can keep AppState
/// SwiftUI/Foundation-only and not import AppKit at the model level (mostly cosmetic
/// — AppKit is fine on macOS, but this keeps the boundary cleaner).
import AppKit

enum NSWorkspaceProxy {
    static func activateFileViewerSelecting(_ urls: [URL]) {
        NSWorkspace.shared.activateFileViewerSelecting(urls)
    }
    static func openURL(_ url: URL) {
        NSWorkspace.shared.open(url)
    }
}
