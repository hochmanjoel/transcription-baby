import SwiftUI

struct RecentListSection: View {
    @Environment(AppState.self) private var state

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("Recent")
                .font(.subheadline.bold())
            ForEach(state.recent.prefix(5)) { entry in
                Button {
                    state.revealInFinder(URL(fileURLWithPath: entry.summaryPath))
                } label: {
                    HStack {
                        Text(entry.slug)
                            .font(.caption)
                            .lineLimit(1)
                            .truncationMode(.tail)
                        Spacer()
                        Text(entry.dateRecorded)
                            .font(.caption2.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .padding(.vertical, 1)
            }
        }
    }
}

struct LogSection: View {
    @Environment(AppState.self) private var state

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("Activity")
                .font(.subheadline.bold())
            ScrollView {
                VStack(alignment: .leading, spacing: 1) {
                    ForEach(state.recentLog.suffix(8)) { entry in
                        HStack(alignment: .firstTextBaseline, spacing: 6) {
                            Image(systemName: iconFor(entry.level))
                                .foregroundStyle(colorFor(entry.level))
                                .font(.caption2)
                            Text(entry.message)
                                .font(.caption2)
                                .lineLimit(2)
                                .truncationMode(.tail)
                        }
                    }
                }
            }
            .frame(maxHeight: 80)
        }
    }

    private func iconFor(_ level: PipelineEvent.LogLevel) -> String {
        switch level {
        case .info:  return "info.circle"
        case .warn:  return "exclamationmark.triangle"
        case .error: return "xmark.octagon"
        }
    }
    private func colorFor(_ level: PipelineEvent.LogLevel) -> Color {
        switch level {
        case .info:  return .secondary
        case .warn:  return .orange
        case .error: return .red
        }
    }
}
