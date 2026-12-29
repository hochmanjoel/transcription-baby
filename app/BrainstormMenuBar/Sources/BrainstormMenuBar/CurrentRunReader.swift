import Foundation

/// State emitted by the Python CLI's progress.py into
/// `~/.local/state/brainstorm-transcriber/current_run.json` on every stage
/// transition. Watched here via FSEvents so the menu bar can show live status
/// regardless of who spawned the CLI (Shortcut, terminal, menu bar's own
/// "Process pending" button).
struct CurrentRunStatus: Decodable, Equatable {
    var pid: Int?
    var startedAt: String?
    var file: String?
    var stage: String?
    var stageStartedAt: String?
    var chunkIndex: Int?
    var chunkTotal: Int?
    var filesTotal: Int?
    var filesProcessed: Int?
    var fileDurationSeconds: Double?

    enum CodingKeys: String, CodingKey {
        case pid
        case startedAt = "started_at"
        case file
        case stage
        case stageStartedAt = "stage_started_at"
        case chunkIndex = "chunk_index"
        case chunkTotal = "chunk_total"
        case filesTotal = "files_total"
        case filesProcessed = "files_processed"
        case fileDurationSeconds = "file_duration_seconds"
    }

    /// True if the file says any pipeline is in flight. (An empty/`{}` JSON
    /// object decodes successfully but with all-nil fields → idle.)
    var isActive: Bool {
        return pid != nil
    }
}

/// Watches `current_run.json` via FSEvents and publishes the parsed status to
/// a callback. Mirrors the LedgerReader pattern.
@MainActor
final class CurrentRunReader {
    private let path: URL
    private var stream: FSEventStreamRef?
    private var retainedSelf: UnsafeMutableRawPointer?
    private let onChange: (CurrentRunStatus?) -> Void

    init(path: URL, onChange: @escaping (CurrentRunStatus?) -> Void) {
        self.path = path
        self.onChange = onChange
    }

    func stop() {
        if let s = stream {
            FSEventStreamStop(s)
            FSEventStreamInvalidate(s)
            FSEventStreamRelease(s)
        }
        stream = nil
        // Release the +1 retain we took in start() to keep self alive across
        // FSEvent callbacks.
        if let ptr = retainedSelf {
            Unmanaged<CurrentRunReader>.fromOpaque(ptr).release()
            retainedSelf = nil
        }
    }

    func start() {
        loadAndPublish()  // initial

        let parent = path.deletingLastPathComponent()
        try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)

        let pathsToWatch: CFArray = [parent.path] as CFArray
        // Retain self so the FSEvent callback's `Unmanaged.fromOpaque(info)` is
        // always dereferencing a live object, even if the owner drops its
        // reference. Balanced by release() in stop().
        let retained = Unmanaged.passRetained(self).toOpaque()
        retainedSelf = retained
        var ctx = FSEventStreamContext(
            version: 0,
            info: retained,
            retain: nil, release: nil, copyDescription: nil
        )
        let callback: FSEventStreamCallback = { _, info, _, _, _, _ in
            guard let info = info else { return }
            let reader = Unmanaged<CurrentRunReader>.fromOpaque(info).takeUnretainedValue()
            Task { @MainActor in reader.loadAndPublish() }
        }
        guard let s = FSEventStreamCreate(
            nil, callback, &ctx, pathsToWatch,
            FSEventStreamEventId(kFSEventStreamEventIdSinceNow),
            0.25,  // 250ms latency at the FSEvents level
            UInt32(kFSEventStreamCreateFlagFileEvents)
        ) else { return }
        FSEventStreamSetDispatchQueue(s, .main)
        FSEventStreamStart(s)
        stream = s
    }

    private func loadAndPublish() {
        guard FileManager.default.fileExists(atPath: path.path),
              let data = try? Data(contentsOf: path) else {
            // File missing or unreadable → idle
            onChange(nil)
            return
        }
        if data.isEmpty {
            onChange(nil)
            return
        }
        do {
            let status = try JSONDecoder().decode(CurrentRunStatus.self, from: data)
            onChange(status.isActive ? status : nil)
        } catch {
            // File mid-write or wrong format — treat as idle until next event
            onChange(nil)
        }
    }
}
