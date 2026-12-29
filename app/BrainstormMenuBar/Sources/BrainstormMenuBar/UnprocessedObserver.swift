import Foundation

struct PendingFile: Identifiable, Equatable {
    var id: String { url.path }
    let url: URL
    let sizeBytes: Int
}

/// Watches the unprocessed folder via FSEvents and reports the current
/// top-level audio files. Debounces rapid-fire events (e.g. while a large
/// file copies in) to avoid scanning every individual change.
@MainActor
final class UnprocessedObserver {
    private static let supportedExtensions: Set<String> = [
        "mp3", "m4a", "wav", "flac", "aac", "ogg", "mp4",
    ]
    private static let ignoredFilenames: Set<String> = [
        ".transcription-baby-unprocessed", ".brainstorm-dropbox",
        "README.txt", ".DS_Store",
    ]

    private var stream: FSEventStreamRef?
    private var retainedSelf: UnsafeMutableRawPointer?
    private var debounceTask: Task<Void, Never>?
    private let url: URL
    private let onChange: ([PendingFile], Int) -> Void  // (pending, failedCount)

    init(url: URL, onChange: @escaping ([PendingFile], Int) -> Void) {
        self.url = url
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
            Unmanaged<UnprocessedObserver>.fromOpaque(ptr).release()
            retainedSelf = nil
        }
    }

    func start() {
        // Initial scan
        scheduleRescan()

        // Watch this folder + subfolders (failed/ count needs subfolder events)
        let pathsToWatch: CFArray = [url.path] as CFArray
        // Retain self (see CurrentRunReader for rationale). Balanced in stop().
        let retained = Unmanaged.passRetained(self).toOpaque()
        retainedSelf = retained
        var ctx = FSEventStreamContext(
            version: 0,
            info: retained,
            retain: nil,
            release: nil,
            copyDescription: nil
        )
        let callback: FSEventStreamCallback = { _, info, _, _, _, _ in
            guard let info = info else { return }
            let observer = Unmanaged<UnprocessedObserver>.fromOpaque(info).takeUnretainedValue()
            Task { @MainActor in
                observer.scheduleRescan()
            }
        }
        guard let s = FSEventStreamCreate(
            nil, callback, &ctx, pathsToWatch,
            FSEventStreamEventId(kFSEventStreamEventIdSinceNow),
            0.5,  // 500ms latency at the FSEvents level
            UInt32(kFSEventStreamCreateFlagFileEvents)
        ) else { return }

        FSEventStreamSetDispatchQueue(s, .main)
        FSEventStreamStart(s)
        stream = s
    }

    func scheduleRescan() {
        debounceTask?.cancel()
        debounceTask = Task { @MainActor in
            try? await Task.sleep(nanoseconds: 250_000_000)  // 250ms debounce
            guard !Task.isCancelled else { return }
            self.rescanNow()
        }
    }

    func rescanNow() {
        let pending = scanTopLevel(url)
        let failedCount = countFailed(url.appendingPathComponent("failed"))
        onChange(pending, failedCount)
    }

    private func scanTopLevel(_ dir: URL) -> [PendingFile] {
        let fm = FileManager.default
        guard let entries = try? fm.contentsOfDirectory(
            at: dir,
            includingPropertiesForKeys: [.fileSizeKey, .isRegularFileKey],
            options: [.skipsHiddenFiles]
        ) else {
            return []
        }
        var out: [PendingFile] = []
        for entry in entries {
            if Self.ignoredFilenames.contains(entry.lastPathComponent) { continue }
            let ext = entry.pathExtension.lowercased()
            if !Self.supportedExtensions.contains(ext) { continue }
            let values = try? entry.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey])
            guard values?.isRegularFile == true else { continue }
            let size = values?.fileSize ?? 0
            out.append(PendingFile(url: entry, sizeBytes: size))
        }
        // Sort by mtime ascending so oldest is processed first (matches CLI scan order)
        out.sort { (a, b) in
            let am = (try? a.url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? Date.distantPast
            let bm = (try? b.url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? Date.distantPast
            return am < bm
        }
        return out
    }

    private func countFailed(_ failedDir: URL) -> Int {
        let fm = FileManager.default
        guard fm.fileExists(atPath: failedDir.path) else { return 0 }
        guard let entries = try? fm.contentsOfDirectory(
            at: failedDir, includingPropertiesForKeys: nil
        ) else { return 0 }
        // Don't count .error.txt sidecars
        return entries.filter { !$0.lastPathComponent.hasSuffix(".error.txt") }.count
    }
}
