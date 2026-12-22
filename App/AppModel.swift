import Foundation
import SafariServices

@MainActor
final class AppModel: ObservableObject {

    @Published private(set) var mode: BlockMode
    @Published private(set) var contentBlockerEnabled: Bool?
    @Published private(set) var dnsStatus: DNSStatus = .unknown
    @Published private(set) var isWorking = false
    @Published var errorMessage: String?

    @Published var useCustomDoH: Bool {
        didSet { defaults.set(useCustomDoH, forKey: Keys.useCustomDoH) }
    }
    @Published var customDoH: String {
        didSet { defaults.set(customDoH, forKey: Keys.customDoH) }
    }

    private enum Keys {
        static let useCustomDoH = "useCustomDoH"
        static let customDoH = "customDoH"
    }

    private let settings = SharedSettings.shared
    private let dns = DNSBlockingManager()
    private let defaults = UserDefaults.standard

    init() {
        mode = SharedSettings.shared.mode
        useCustomDoH = UserDefaults.standard.bool(forKey: Keys.useCustomDoH)
        customDoH = UserDefaults.standard.string(forKey: Keys.customDoH) ?? ""
    }

    /// The content blocker's bundle ID is the app's plus ".ContentBlocker" (see project.yml).
    private var contentBlockerIdentifier: String {
        (Bundle.main.bundleIdentifier ?? "") + ".ContentBlocker"
    }

    // MARK: - State

    func refresh() async {
        let id = contentBlockerIdentifier
        contentBlockerEnabled = await withCheckedContinuation { continuation in
            SFContentBlockerManager.getStateOfContentBlocker(withIdentifier: id) { state, _ in
                continuation.resume(returning: state?.isEnabled)
            }
        }
        dnsStatus = await dns.status()
    }

    // MARK: - Actions

    func setMode(_ newMode: BlockMode) async {
        guard newMode != mode else { return }
        isWorking = true
        defer { isWorking = false }

        mode = newMode
        settings.mode = newMode          // the extensions read this

        await reloadContentBlocker()     // makes Safari re-read the rules for the new mode
        await syncDNS()
        await refresh()
    }

    /// Re-saves the DNS configuration, e.g. after changing the custom server.
    func applyDNS() async {
        isWorking = true
        defer { isWorking = false }
        await syncDNS()
        await refresh()
    }

    // MARK: - Private

    private func reloadContentBlocker() async {
        let id = contentBlockerIdentifier
        do {
            try await SFContentBlockerManager.reloadContentBlocker(withIdentifier: id)
        } catch {
            errorMessage = "Couldn't update the Safari content blocker: \(error.localizedDescription)"
        }
    }

    private func selectedServer() throws -> DNSServer {
        guard useCustomDoH else { return .adGuard }
        let text = customDoH.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: text), url.scheme == "https", url.host != nil else {
            throw DNSError.invalidURL
        }
        return .custom(url)
    }

    private func syncDNS() async {
        do {
            if mode.usesSystemDNS {
                try await dns.install(try selectedServer())
            } else {
                try await dns.remove()
            }
        } catch {
            errorMessage = "DNS blocking: \(error.localizedDescription)"
        }
    }
}
