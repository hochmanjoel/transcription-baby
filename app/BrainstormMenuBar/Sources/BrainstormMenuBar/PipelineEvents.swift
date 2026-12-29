import Foundation

/// Mirror of the JSON-Lines events emitted by `brainstorm run --json`.
/// Forward-compatible: unknown `type` values decode to `.unknown` instead of failing.
///
/// Stage names are open-ended strings (transcribe, load_llm, chunk, extract,
/// synthesize, slug, write_files). Map to user-facing labels at the view layer.
enum PipelineEvent: Decodable {
    case queueStart(filesTotal: Int)
    case fileStart(file: String, duration: Double?)
    case stage(name: String, progress: Double?, chunkIndex: Int?, chunkTotal: Int?, segments: Int?)
    case stageDone(name: String, elapsedSeconds: Double)
    case fileDone(file: String, slug: String, summaryPath: String)
    case fileFailed(file: String, stage: String, error: String, logPath: String?)
    case queueDone(succeeded: Int, failed: Int)
    case log(level: LogLevel, message: String)
    case unknown(type: String)

    enum LogLevel: String, Decodable {
        case info, warn, error
    }

    private enum CodingKeys: String, CodingKey {
        case type, files_total, file, duration, stage, progress, chunk_index,
             chunk_total, segments, elapsed_seconds, slug, summary_path, error,
             log_path, succeeded, failed, level, message
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let type = try c.decode(String.self, forKey: .type)

        switch type {
        case "queue_start":
            self = .queueStart(filesTotal: try c.decode(Int.self, forKey: .files_total))
        case "file_start":
            self = .fileStart(
                file: try c.decode(String.self, forKey: .file),
                duration: try c.decodeIfPresent(Double.self, forKey: .duration)
            )
        case "stage":
            self = .stage(
                name: try c.decode(String.self, forKey: .stage),
                progress: try c.decodeIfPresent(Double.self, forKey: .progress),
                chunkIndex: try c.decodeIfPresent(Int.self, forKey: .chunk_index),
                chunkTotal: try c.decodeIfPresent(Int.self, forKey: .chunk_total),
                segments: try c.decodeIfPresent(Int.self, forKey: .segments)
            )
        case "stage_done":
            self = .stageDone(
                name: try c.decode(String.self, forKey: .stage),
                elapsedSeconds: try c.decodeIfPresent(Double.self, forKey: .elapsed_seconds) ?? 0
            )
        case "file_done":
            self = .fileDone(
                file: try c.decode(String.self, forKey: .file),
                slug: try c.decode(String.self, forKey: .slug),
                summaryPath: try c.decode(String.self, forKey: .summary_path)
            )
        case "file_failed":
            self = .fileFailed(
                file: try c.decode(String.self, forKey: .file),
                stage: try c.decode(String.self, forKey: .stage),
                error: try c.decode(String.self, forKey: .error),
                logPath: try c.decodeIfPresent(String.self, forKey: .log_path)
            )
        case "queue_done":
            self = .queueDone(
                succeeded: try c.decode(Int.self, forKey: .succeeded),
                failed: try c.decode(Int.self, forKey: .failed)
            )
        case "log":
            self = .log(
                level: try c.decode(LogLevel.self, forKey: .level),
                message: try c.decode(String.self, forKey: .message)
            )
        default:
            self = .unknown(type: type)
        }
    }
}
