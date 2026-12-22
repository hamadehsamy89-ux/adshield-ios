import Foundation

/// Safari asks this handler for its rule list. We hand back the file that matches
/// the mode the user picked in the app (see `BlockMode.rulesFileName`).
final class ContentBlockerRequestHandler: NSObject, NSExtensionRequestHandling {

    func beginRequest(with context: NSExtensionContext) {
        let mode = SharedSettings.shared.mode

        let rulesURL = Bundle.main.url(forResource: mode.rulesFileName, withExtension: "json")
            ?? Bundle.main.url(forResource: BlockMode.off.rulesFileName, withExtension: "json")

        guard let rulesURL, let attachment = NSItemProvider(contentsOf: rulesURL) else {
            context.cancelRequest(withError: CocoaError(.fileNoSuchFile))
            return
        }

        let item = NSExtensionItem()
        item.attachments = [attachment]
        context.completeRequest(returningItems: [item], completionHandler: nil)
    }
}
