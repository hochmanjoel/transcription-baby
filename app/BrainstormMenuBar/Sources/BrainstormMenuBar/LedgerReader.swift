import Foundation

struct RecentEntry: Identifiable, Decodable {
    var id: String { slug + dateProcessed }
    let slug: String
    let dateRecorded: String
    let dateProcessed: String
    let durationSeconds: Double
    let audioPath: String
    let summaryPath: String
    let transcriptPath: String

    enum CodingKeys: String, CodingKey {
        case slug
        case dateRecorded = "date_recorded"
        case dateProcessed = "date_processed"
        case durationSeconds = "duration_seconds"
        case audioPath = "audio_path"
        case summaryPath = "summary_path"
        case transcriptPath = "transcript_path"
    }
}

private struct LedgerFile: Decodable {
    let version: Int
    let entries: [RecentEntry]
}

/// Reads `~/.local/state/brainstorm-transcriber/recent.json` and watches for
/// changes via FSEvents on the parent dir. CLI is the sole writer; we never
/// modify the file from Swift.
@MainActor
final class LedgerReader {
    private let path: URL
    private var stream: FSEventStreamRef?
    private var retainedSelf: UnsafeMutableRawPointer?
    private let onChange: ([RecentEntry]) -> Void

    init(path: URL, onChange: @escaping ([RecentEntry]) -> Void) {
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
        if let ptr = retainedSelf {
            Unmanaged<LedgerReader>.fromOpaque(ptr).release()
            retainedSelf = nil
        }
    }

    func start() {
        loadAndPublish()  // initial

        // Watch the parent directory; FSEvents doesn't watch single files reliably
        let parent = path.deletingLastPathComponent()
        try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)

        let pathsToWatch: CFArray = [parent.path] as CFArray
        // Retain self (see CurrentRunReader for rationale). Balanced in stop().
        let retained = Unmanaged.passRetained(self).toOpaque()
        retainedSelf = retained
        var ctx = FSEventStreamContext(
            version: 0,
            info: retained,
            retain: nil, release: nil, copyDescription: nil
        )
        let callback: FSEventStreamCallback = { _, info, _, _, _, _ in
            guard let info = info else { return }
            let reader = Unmanaged<LedgerReader>.fromOpaque(info).takeUnretainedValue()
            Task { @MainActor in reader.loadAndPublish() }
        }
        guard let s = FSEventStreamCreate(
            nil, callback, &ctx, pathsToWatch,
            FSEventStreamEventId(kFSEventStreamEventIdSinceNow),
            0.5, UInt32(kFSEventStreamCreateFlagFileEvents)
        ) else { return }
        FSEventStreamSetDispatchQueue(s, .main)
        FSEventStreamStart(s)
        stream = s
    }

    private func loadAndPublish() {
        guard let data = try? Data(contentsOf: path) else {
            onChange([])
            return
        }
        do {
            let file = try JSONDecoder().decode(LedgerFile.self, from: data)
            onChange(file.entries)
        } catch {
            // Ledger may be mid-write or in a wrong-version format — empty for now,
            // next FSEvent will retry.
            onChange([])
        }
    }
}
