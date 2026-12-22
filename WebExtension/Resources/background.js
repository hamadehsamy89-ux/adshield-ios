// Background script: the only part of the extension that can talk to the native app.
// It asks the Swift handler for the shared settings (mode chosen in the AdShield app)
// and relays them to the content scripts.

const api = typeof browser !== "undefined" ? browser : chrome;

// If the native side can't be reached (App Group not configured yet, etc.) we fail OPEN:
// the extension keeps blocking, so it still works on its own.
const FALLBACK = { enabled: true };

let cache = null;
let cacheTime = 0;
const CACHE_MS = 2000;

async function getSettings() {
  const now = Date.now();
  if (cache && now - cacheTime < CACHE_MS) return cache;
  try {
    const reply = await api.runtime.sendNativeMessage("application.id", { type: "getSettings" });
    cache = (reply && reply.settings) || FALLBACK;
  } catch (err) {
    cache = FALLBACK;
  }
  cacheTime = now;
  return cache;
}

api.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message && message.type === "getSettings") {
    getSettings().then(sendResponse);
    return true; // keep the channel open for the async reply
  }
  return false;
});
