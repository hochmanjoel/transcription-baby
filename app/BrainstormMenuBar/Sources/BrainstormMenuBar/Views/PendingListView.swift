import SwiftUI

/// Display-only list of pending files + a `failed/` indicator. The Process All
/// button lives in `ActionRowView` so it stays visible above this list as
/// files accumulate.
struct PendingListView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text("Unprocessed (\(state.actualPending.count))")
                    .font(.subheadline.bold())
                Spacer()
                if state.failedCount > 0 {
                    Button {
                        state.revealInFinder(state.config.unprocessed.appendingPathComponent("failed"))
                    } label: {
                        Label("\(state.failedCount) failed", systemImage: "exclamationmark.triangle.fill")
                            .labelStyle(.titleAndIcon)
                            .font(.caption)
                            .foregroundStyle(.orange)
                    }
                    .buttonStyle(.borderless)
                }
            }

            VStack(spacing: 2) {
                ForEach(state.actualPending) { file in
                    PendingRow(file: file)
                }
            }
        }
    }
}

private struct PendingRow: View {
    let file: PendingFile

    var body: some View {
        HStack {
            Image(systemName: "waveform")
                .foregroundStyle(.secondary)
                .font(.caption)
            Text(file.url.lastPathComponent)
                .font(.caption)
                .lineLimit(1)
                .truncationMode(.middle)
            Spacer()
            Text(formattedSize(file.sizeBytes))
                .font(.caption2.monospacedDigit())
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 2)
        .padding(.horizontal, 4)
        .background(
            RoundedRectangle(cornerRadius: 4)
                .fill(Color.secondary.opacity(0.05))
        )
    }

    private func formattedSize(_ bytes: Int) -> String {
        let mb = Double(bytes) / (1024 * 1024)
        if mb >= 1 { return String(format: "%.1f MB", mb) }
        let kb = Double(bytes) / 1024
        return String(format: "%.0f KB", kb)
    }
}
