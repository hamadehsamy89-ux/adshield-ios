// Runs in the PAGE's own JavaScript world (injected by content.js), so it can intercept the
// data YouTube's player and feed code receive. It removes ad entries from that data before
// YouTube acts on it. Best effort: YouTube changes these field names from time to time.
(() => {
  "use strict";
  if (window.__adshieldInstalled) return;
  window.__adshieldInstalled = true;

  // content.js sets data-adshield="off" on <html> when the user switches AdShield off.
  const isOn = () => document.documentElement.getAttribute("data-adshield") !== "off";

  // Keys that carry ad placements in player/next/browse responses.
  const DROP_KEYS = ["adPlacements", "playerAds", "adSlots", "adBreakHeartbeatParams"];

  // Renderers that are ads when they appear as an entry in a list (feed, search, watch-next).
  const AD_ENTRY_KEYS = [
    "adSlotRenderer",
    "promotedSparklesWebRenderer",
    "promotedSparklesTextSearchRenderer",
    "displayAdRenderer",
    "searchPyvRenderer",
    "compactPromotedVideoRenderer",
    "inFeedAdLayoutRenderer",
    "mastheadAdRenderer",
  ];

  // Does this list entry contain an ad renderer within a few levels?
  // e.g. { richItemRenderer: { content: { adSlotRenderer: {...} } } }
  function isAdEntry(node, depth = 0) {
    if (!node || typeof node !== "object" || Array.isArray(node) || depth > 3) return false;
    for (const key of AD_ENTRY_KEYS) if (key in node) return true;
    for (const key in node) {
      const value = node[key];
      if (value && typeof value === "object" && isAdEntry(value, depth + 1)) return true;
    }
    return false;
  }

  function scrub(node, depth = 0) {
    if (!node || typeof node !== "object" || depth > 60) return node;
    if (Array.isArray(node)) {
      for (let i = node.length - 1; i >= 0; i--) {
        if (isAdEntry(node[i])) node.splice(i, 1);
        else scrub(node[i], depth + 1);
      }
      return node;
    }
    for (const key of DROP_KEYS) if (key in node) delete node[key];
    for (const key in node) {
      const value = node[key];
      if (value && typeof value === "object") scrub(value, depth + 1);
    }
    return node;
  }

  function looksLikeYouTubeData(obj) {
    return obj && typeof obj === "object" &&
      ("adPlacements" in obj || "playerAds" in obj || "adSlots" in obj ||
       "responseContext" in obj || "playerResponse" in obj || "contents" in obj);
  }

  // 1) Responses to YouTube's internal API (fetch -> response.json()).
  const originalJson = Response.prototype.json;
  Response.prototype.json = function () {
    const url = this.url || "";
    return originalJson.call(this).then((data) => {
      if (isOn() && url.indexOf("/youtubei/v1/") !== -1) scrub(data);
      return data;
    });
  };

  // 2) Anything YouTube parses itself with JSON.parse.
  const originalParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    const data = originalParse.call(this, text, reviver);
    if (isOn() && looksLikeYouTubeData(data)) scrub(data);
    return data;
  };

  // 3) Data embedded in the page HTML: window.ytInitialPlayerResponse / ytInitialData.
  //    Define a setter so the object is cleaned the moment YouTube's inline script assigns it.
  function trap(name) {
    let stored = window[name];
    try {
      Object.defineProperty(window, name, {
        configurable: true,
        get: () => stored,
        set: (value) => {
          if (isOn()) scrub(value);
          stored = value;
        },
      });
    } catch (e) { /* property is locked; the DOM-level fallbacks in content.js still apply */ }
  }
  trap("ytInitialPlayerResponse");
  trap("ytInitialData");
})();
