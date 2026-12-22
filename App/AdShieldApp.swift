import SwiftUI

@main
struct AdShieldApp: App {
    @StateObject private var model = AppModel()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .task { await model.refresh() }
                // The user changes Safari / DNS settings outside the app, so re-check on return.
                .onChange(of: scenePhase) { phase in
                    if phase == .active { Task { await model.refresh() } }
                }
        }
    }
}
