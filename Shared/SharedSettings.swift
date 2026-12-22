import Foundation

/// What AdShield blocks. The app, the content-blocker extension and the Safari
/// web extension all read the same value from the shared App Group.
enum BlockMode: String, CaseIterable, Identifiable {
    /// Safari content blocker + system-wide DNS blocking + YouTube-in-Safari extension.
    case everything
    /// Only YouTube blocking (in Safari). No system-wide DNS, no general web rules.
    case youtubeOnly
    /// Nothing is blocked.
    case off

    var id: String { rawValue }

    var title: String {
        switch self {
        case .everything: return "Everything"
        case .youtubeOnly: return "YouTube only"
        case .off: return "Off"
        }
    }

    var summary: String {
        switch self {
        case .everything:
            return "Blocks ads and trackers in Safari, ad-network traffic in most apps (via DNS), and YouTube ads when you watch in Safari."
        case .youtubeOnly:
            return "Only YouTube ads are blocked, and only when you watch YouTube in Safari. Other websites and apps are left alone."
        case .off:
            return "Nothing is blocked."
        }
    }

    /// File name (without extension) of the Safari content-blocker rules for this mode.
    var rulesFileName: String {
        switch self {
        case .everything: return "blocklist-all"
        case .youtubeOnly: return "blocklist-youtube"
        case .off: return "blocklist-off"
        }
    }

    var usesSystemDNS: Bool { self == .everything }
    var blocksYouTubeInSafari: Bool { self != .off }
}

enum AppGroup {
    /// Read from Info.plist (`AppGroupIdentifier`, filled in from project.yml) so the
    /// identifier only has to be changed in one place.
    static var identifier: String {
        Bundle.main.object(forInfoDictionaryKey: "AppGroupIdentifier") as? String
            ?? "group.com.example.adshield"
    }
}

/// Settings shared between the app and its extensions through the App Group.
final class SharedSettings {
    static let shared = SharedSettings()

    private let defaults: UserDefaults
    private let modeKey = "blockMode"

    private init() {
        // Falls back to standard defaults if the App Group isn't set up yet (e.g. in previews).
        defaults = UserDefaults(suiteName: AppGroup.identifier) ?? .standard
    }

    var mode: BlockMode {
        get { defaults.string(forKey: modeKey).flatMap(BlockMode.init(rawValue:)) ?? .everything }
        set { defaults.set(newValue.rawValue, forKey: modeKey) }
    }
}
