import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.openURL) private var openURL

    var body: some View {
        NavigationStack {
            List {
                modeSection
                layersSection
                youTubeSection
            }
            .navigationTitle("AdShield")
            .alert("Something went wrong", isPresented: errorBinding) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(model.errorMessage ?? "")
            }
        }
    }

    // MARK: - Mode

    private var modeSection: some View {
        Section {
            Picker("Blocking mode", selection: modeBinding) {
                ForEach(BlockMode.allCases) { mode in
                    Text(mode.title).tag(mode)
                }
            }
            .pickerStyle(.segmented)
            .disabled(model.isWorking)
        } footer: {
            Text(model.mode.summary)
        }
    }

    // MARK: - Layers

    private var layersSection: some View {
        Section("Protection layers") {
            LayerRow(
                title: "Safari content blocker",
                detail: contentBlockerDetail,
                state: contentBlockerState
            )

            LayerRow(
                title: "System-wide DNS blocking",
                detail: dnsDetail,
                state: dnsState
            )
            if model.mode.usesSystemDNS {
                dnsSettingsControls
            }

            LayerRow(
                title: "YouTube extension for Safari",
                detail: "Turn on in Settings › Safari › Extensions › AdShield for YouTube, then choose Allow for youtube.com. iOS doesn't let apps check this switch.",
                state: model.mode.blocksYouTubeInSafari ? .info("Manual") : .off
            )
        }
    }

    @ViewBuilder
    private var dnsSettingsControls: some View {
        Toggle("Use my own DNS-over-HTTPS server", isOn: $model.useCustomDoH)
        if model.useCustomDoH {
            TextField("https://dns.example.com/dns-query", text: $model.customDoH)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .keyboardType(.URL)
            Button("Save DNS server") { Task { await model.applyDNS() } }
                .disabled(model.isWorking)
        } else {
            Text("Using AdGuard DNS.")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }

    // MARK: - YouTube

    private var youTubeSection: some View {
        Section {
            Button {
                openYouTubeInSafari()
            } label: {
                Label("Open YouTube in Safari", systemImage: "safari")
            }
        } header: {
            Text("YouTube")
        } footer: {
            Text("""
                Ads inside the YouTube app can't be blocked by any iPhone app: iOS keeps apps \
                separate, and YouTube serves ads from the same servers as its videos. AdShield \
                blocks YouTube ads when you watch at youtube.com in Safari. If the YouTube app \
                opens instead, press and hold a YouTube link and choose Open in Safari, or type \
                youtube.com into Safari. YouTube Premium is the only way to remove ads in the app.
                """)
        }
    }

    /// `x-safari-https://` is an undocumented scheme that asks Safari to open the page,
    /// so the YouTube app's universal link doesn't grab it. Falls back to a normal link.
    private func openYouTubeInSafari() {
        guard let safariURL = URL(string: "x-safari-https://m.youtube.com"),
              let webURL = URL(string: "https://m.youtube.com") else { return }
        openURL(safariURL) { accepted in
            if !accepted { openURL(webURL) }
        }
    }

    // MARK: - Derived state

    private var contentBlockerState: LayerRow.State {
        switch model.contentBlockerEnabled {
        case .some(true): return .on
        case .some(false): return .warning("Turn on")
        case .none: return .info("…")
        }
    }

    private var contentBlockerDetail: String {
        model.contentBlockerEnabled == false
            ? "Enable it in Settings › Safari › Extensions › AdShield Content Blocker."
            : "Blocks ad and tracker requests and hides ad slots on websites in Safari."
    }

    private var dnsState: LayerRow.State {
        guard model.mode.usesSystemDNS else { return .off }
        switch model.dnsStatus {
        case .installed(active: true): return .on
        case .installed(active: false): return .warning("Turn on")
        case .notInstalled: return .warning("Not saved")
        case .failed: return .warning("Error")
        case .unknown: return .info("…")
        }
    }

    private var dnsDetail: String {
        guard model.mode.usesSystemDNS else {
            return "Off in this mode."
        }
        if case .installed(active: false) = model.dnsStatus {
            return "Saved. Now choose AdShield DNS in Settings › General › VPN & Device Management › DNS. iOS requires you to switch it on yourself."
        }
        if case .failed(let message) = model.dnsStatus {
            return message
        }
        return "Sends DNS lookups through an ad-blocking resolver, so most apps can't reach known ad networks. It can't remove ads an app serves from its own servers."
    }

    // MARK: - Bindings

    private var modeBinding: Binding<BlockMode> {
        Binding(
            get: { model.mode },
            set: { newValue in Task { await model.setMode(newValue) } }
        )
    }

    private var errorBinding: Binding<Bool> {
        Binding(
            get: { model.errorMessage != nil },
            set: { if !$0 { model.errorMessage = nil } }
        )
    }
}

/// One line in the "Protection layers" list: a title, an explanation and a status pill.
private struct LayerRow: View {
    enum State {
        case on
        case off
        case warning(String)
        case info(String)
    }

    let title: String
    let detail: String
    let state: State

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(title).font(.headline)
                Spacer()
                pill
            }
            Text(detail)
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .padding(.vertical, 2)
    }

    private var pill: some View {
        let (text, color): (String, Color) = {
            switch state {
            case .on: return ("On", .green)
            case .off: return ("Off", .gray)
            case .warning(let t): return (t, .orange)
            case .info(let t): return (t, .blue)
            }
        }()
        return Text(text)
            .font(.caption.weight(.semibold))
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .foregroundStyle(color)
            .background(color.opacity(0.15), in: Capsule())
    }
}
