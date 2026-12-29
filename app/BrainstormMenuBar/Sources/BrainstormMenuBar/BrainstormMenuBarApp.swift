import SwiftUI

@main
struct BrainstormMenuBarApp: App {
    @State private var state = AppState()

    var body: some Scene {
        MenuBarExtra {
            MenuBarPanel()
                .environment(state)
                .task {
                    state.bootstrap()
                }
        } label: {
            // The bar icon. SF Symbol; macOS templates it for menu bar appearance.
            statusIcon
        }
        .menuBarExtraStyle(.window)
    }

    @ViewBuilder
    private var statusIcon: some View {
        if state.currentRun != nil {
            Image(systemName: "waveform.circle.fill")
        } else if state.failedCount > 0 {
            Image(systemName: "waveform.circle")
        } else {
            Image(systemName: "waveform.circle")
        }
    }
}
