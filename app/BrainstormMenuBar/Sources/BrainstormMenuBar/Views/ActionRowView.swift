import SwiftUI

/// The Process-All button OR live run-progress display. Lives at a fixed
/// position high in the panel so it stays visible as the pending list grows.
struct ActionRowView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        if let run = state.currentRun {
            runProgressView(run: run)
        } else {
            HStack {
                Button {
                    state.runProcessAll()
                } label: {
                    if state.actualPending.isEmpty {
                        Text("Process Unprocessed")
                    } else {
                        Text("Process Unprocessed (\(state.actualPending.count))")
                    }
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.small)
                .disabled(state.actualPending.isEmpty)
                Spacer()
            }
        }
    }

    @ViewBuilder
    private func runProgressView(run: RunStatus) -> some View {
        HStack(alignment: .top, spacing: 8) {
            ProgressView()
                .controlSize(.small)
            VStack(alignment: .leading, spacing: 2) {
                if let file = run.currentFile {
                    Text(file)
                        .font(.caption.bold())
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Text(stageLabel(run))
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Button("Cancel") { state.cancelRun() }
                .buttonStyle(.borderless)
                .controlSize(.small)
            Text("\(run.filesProcessed) / \(run.filesTotal)")
                .font(.caption.monospacedDigit())
                .foregroundStyle(.secondary)
        }
    }

    private func stageLabel(_ run: RunStatus) -> String {
        guard let stage = run.currentStage else { return "starting…" }
        let base = stageDisplay(stage)
        if let detail = run.currentStageDetail {
            return "\(base) (\(detail))"
        }
        return base
    }

    private func stageDisplay(_ stage: String) -> String {
        switch stage {
        case "transcribe":  return "Transcribing…"
        case "load_llm":    return "Loading model…"
        case "chunk":       return "Splitting into chunks…"
        case "extract":     return "Extracting…"
        case "synthesize":  return "Synthesizing summary…"
        case "slug":        return "Naming…"
        case "write_files": return "Writing files…"
        default:            return "\(stage)…"
        }
    }
}
