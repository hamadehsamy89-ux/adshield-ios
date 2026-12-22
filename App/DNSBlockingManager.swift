import Foundation
import NetworkExtension

/// An encrypted (DNS-over-HTTPS) resolver that filters ad and tracker domains.
struct DNSServer: Identifiable, Hashable {
    let id: String
    let name: String
    let detail: String
    let url: URL
    /// Plain IPs used only to find the resolver's hostname. Empty = let iOS look it up.
    let bootstrapIPs: [String]

    /// Default. Check https://adguard-dns.io/en/public-dns.html if these ever change.
    static let adGuard = DNSServer(
        id: "adguard",
        name: "AdGuard DNS",
        detail: "Blocks ad and tracker domains. Free.",
        url: URL(string: "https://dns.adguard-dns.com/dns-query")!,
        bootstrapIPs: ["94.140.14.14", "94.140.15.15", "2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"]
    )

    /// For NextDNS (https://dns.nextdns.io/<your-id>) or a self-hosted resolver.
    static func custom(_ url: URL) -> DNSServer {
        DNSServer(id: "custom", name: url.host ?? "Custom", detail: "Your own DNS-over-HTTPS server.",
                  url: url, bootstrapIPs: [])
    }
}

enum DNSStatus: Equatable {
    case unknown
    /// AdShield has not saved a DNS configuration yet.
    case notInstalled
    /// Saved. `active` is true once the user has selected it in Settings.
    case installed(active: Bool)
    case failed(String)
}

enum DNSError: LocalizedError {
    case invalidURL

    var errorDescription: String? {
        switch self {
        case .invalidURL: return "Enter a full https:// DNS-over-HTTPS address."
        }
    }
}

/// Wraps iOS's DNS Settings API (`NEDNSSettingsManager`, iOS 14+).
///
/// iOS only lets an app *save* a DNS configuration. The user must then switch it on in
/// Settings > General > VPN & Device Management > DNS. An app can never enable it silently.
/// Requires the "Network Extensions > DNS Settings" capability on the App ID.
final class DNSBlockingManager {

    func status() async -> DNSStatus {
        let manager = NEDNSSettingsManager.shared()
        do {
            try await manager.loadFromPreferences()
        } catch {
            return .failed(error.localizedDescription)
        }
        guard manager.dnsSettings != nil else { return .notInstalled }
        return .installed(active: manager.isEnabled)
    }

    func install(_ server: DNSServer) async throws {
        let manager = NEDNSSettingsManager.shared()
        try await manager.loadFromPreferences()

        let settings = NEDNSOverHTTPSSettings(servers: server.bootstrapIPs)
        settings.serverURL = server.url

        manager.dnsSettings = settings
        manager.localizedDescription = "AdShield DNS"
        try await manager.saveToPreferences()
    }

    func remove() async throws {
        let manager = NEDNSSettingsManager.shared()
        try await manager.loadFromPreferences()
        guard manager.dnsSettings != nil else { return }
        try await manager.removeFromPreferences()
    }
}
