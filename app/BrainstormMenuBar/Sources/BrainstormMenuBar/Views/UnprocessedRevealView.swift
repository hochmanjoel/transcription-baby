import SwiftUI

/// Compact affordance for the unprocessed folder + a hint about how to get
/// audio files in there. No file picker, no drop zone.
struct UnprocessedRevealView: View {
    @Environment(AppState.self) private var state

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Image(systemName: "folder")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text(condensedPath(state.config.unprocessed))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                    .truncationMode(.head)
                Spacer()
                Button("Reveal") {
                    state.revealInFinder(state.config.unprocessed)
                }
                .buttonStyle(.borderless)
                .controlSize(.mini)
            }

            Text("Drop audio files into the unprocessed folder, then click Process below. Voice Memos: on iPhone, Share → AirDrop → Mac. The file lands in Downloads; drag it from there.")
                .font(.caption2)
                .foregroundStyle(.tertiary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    private func condensedPath(_ url: URL) -> String {
        let home = NSHomeDirectory()
        let p = url.path
        if p.hasPrefix(home) { return "~" + p.dropFirst(home.count) }
        return p
    }
}
