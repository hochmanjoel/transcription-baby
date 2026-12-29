import Foundation
import UserNotifications

/// Native macOS notifications via UNUserNotificationCenter.
///
/// Why this exists at the Swift layer (not Python's notify.py via osascript):
/// osascript-fired notifications are attributed to Script Editor and silently
/// fail when its permission is revoked or never granted. UNUserNotifications
/// from this app attribute to "Transcription Baby" — the user sees a stable
/// entry in System Settings → Notifications and the permission grant sticks.
///
/// Permission flow: `requestPermissionIfNeeded()` is called once at app
/// bootstrap. macOS only prompts the user the first time; subsequent calls
/// are a no-op. If the user denies, `add()` calls below silently do nothing
/// (which matches the previous osascript behavior — failures never break the
/// pipeline).
@MainActor
enum Notifier {
    static let appTitle = "Transcription Baby"

    static func requestPermissionIfNeeded() {
        UNUserNotificationCenter.current().requestAuthorization(
            options: [.alert, .sound]
        ) { _, _ in
            // Result intentionally ignored. macOS shows the prompt on first
            // call; we don't gate any behavior on the answer because we can't
            // do anything productive with a denial — notifications just won't
            // appear, which is acceptable.
        }
    }

    static func notifyStart(file: String) {
        post(subtitle: "Starting", body: file)
    }

    static func notifyDone(slug: String, summaryPath: String) {
        let summaryName = (summaryPath as NSString).lastPathComponent
        post(subtitle: "Done: \(slug)", body: summaryName)
    }

    static func notifyFail(file: String, reason: String) {
        // Truncate to keep the notification card compact.
        let short = reason.count > 120
            ? String(reason.prefix(117)) + "…"
            : reason
        post(subtitle: "Failed: \(file)", body: short)
    }

    static func notifyQueueDone(succeeded: Int, failed: Int) {
        // Single-file runs already get per-file notifications; skip the
        // queue summary so the user doesn't get double-notified.
        guard succeeded + failed > 1 else { return }
        let body = failed == 0
            ? "\(succeeded) succeeded"
            : "\(succeeded) succeeded, \(failed) failed"
        post(subtitle: "Queue done", body: body)
    }

    private static func post(subtitle: String, body: String) {
        let content = UNMutableNotificationContent()
        content.title = appTitle
        content.subtitle = subtitle
        content.body = body
        content.sound = .default
        let req = UNNotificationRequest(
            identifier: UUID().uuidString,
            content: content,
            trigger: nil
        )
        UNUserNotificationCenter.current().add(req)
    }
}
