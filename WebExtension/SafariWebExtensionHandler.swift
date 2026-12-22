import SafariServices

/// Answers messages from the extension's background script (`background.js`).
/// Content scripts can't talk to native code directly, so the chain is:
/// content.js -> background.js -> this handler -> shared App Group settings.
final class SafariWebExtensionHandler: NSObject, NSExtensionRequestHandling {

    func beginRequest(with context: NSExtensionContext) {
        let request = context.inputItems.first as? NSExtensionItem
        let message = request?.userInfo?[SFExtensionMessageKey] as? [String: Any]

        let reply: [String: Any]
        switch message?["type"] as? String {
        case "getSettings":
            reply = ["settings": ["enabled": SharedSettings.shared.mode.blocksYouTubeInSafari]]
        default:
            reply = ["error": "unknown message"]
        }

        let response = NSExtensionItem()
        response.userInfo = [SFExtensionMessageKey: reply]
        context.completeRequest(returningItems: [response], completionHandler: nil)
    }
}
