import SwiftUI
import AppKit

struct MenuBarPanel: View {
    @Environment(AppState.self) private var state

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            header

            if let err = state.error {
                errorBanner(err)
            }

            UnprocessedRevealView()

            // Action row: Process all button OR live run progress. Always
            // visible at a fixed position so it doesn't get pushed off-screen
            // by a growing pending list.
            ActionRowView()

            if let summary = state.lastRunSummary {
                Text(summaryText(summary))
                    .font(.caption)
                    .foregroundStyle(summary.failed > 0 ? .orange : .secondary)
            }

            if !state.actualPending.isEmpty || state.failedCount > 0 {
                Divider()
                PendingListView()
            }

            if !state.recent.isEmpty {
                Divider()
                RecentListSection()
            }

            if !state.recentLog.isEmpty {
                Divider()
                LogSection()
            }

            Spacer(minLength: 0)
        }
        .padding(12)
        .frame(width: 360)
    }

    private var header: some View {
        HStack {
            Image(systemName: "waveform.circle.fill")
                .foregroundStyle(.tint)
            Text("Transcription Baby")
                .font(.headline)
            Spacer()
            Button("Quit") { NSApp.terminate(nil) }
                .buttonStyle(.borderless)
                .controlSize(.small)
                .foregroundStyle(.secondary)
        }
    }

    private func errorBanner(_ err: AppError) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(err.title).font(.subheadline.bold())
            Text(err.detail).font(.caption).foregroundStyle(.secondary)
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.red.opacity(0.1))
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }

    private func summaryText(_ s: RunSummary) -> String {
        if s.failed == 0 {
            return "✓ Last run: \(s.succeeded) succeeded"
        }
        return "Last run: \(s.succeeded) succeeded, \(s.failed) failed"
    }
}
