// ==UserScript==
// @name         AdShield for YouTube
// @description  Removes YouTube ads when watching in Safari. For the free "Userscripts" Safari extension.
// @version      1.0
// @match        *://*.youtube.com/*
// @match        *://*.youtube-nocookie.com/*
// @run-at       document-start
// @inject-into  page
// @grant        none
// ==/UserScript==

// Same logic as WebExtension/Resources/inject.js + content.js, merged into one file that runs
// directly in the page, so it needs no app, no Xcode and no developer account.
// Install: App Store > "Userscripts" (by Justin Wasack) > enable it in Settings > Safari >
// Extensions > Userscripts > set its folder > put this file in that folder.
(() => {
  "use strict";
  if (window.__adshieldInstalled) return;
  window.__adshieldInstalled = true;

  // ---------- 1. Strip ad data out of YouTube's own responses ----------
  const DROP_KEYS = ["adPlacements", "playerAds", "adSlots", "adBreakHeartbeatParams"];
  const AD_ENTRY_KEYS = [
    "adSlotRenderer", "promotedSparklesWebRenderer", "promotedSparklesTextSearchRenderer",
    "displayAdRenderer", "searchPyvRenderer", "compactPromotedVideoRenderer",
    "inFeedAdLayoutRenderer", "mastheadAdRenderer",
  ];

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

  const originalJson = Response.prototype.json;
  Response.prototype.json = function () {
    const url = this.url || "";
    return originalJson.call(this).then((data) => {
      if (url.indexOf("/youtubei/v1/") !== -1) scrub(data);
      return data;
    });
  };

  const originalParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    const data = originalParse.call(this, text, reviver);
    if (looksLikeYouTubeData(data)) scrub(data);
    return data;
  };

  function trap(name) {
    let stored = window[name];
    try {
      Object.defineProperty(window, name, {
        configurable: true,
        get: () => stored,
        set: (value) => { scrub(value); stored = value; },
      });
    } catch (e) { /* locked; the fallbacks below still apply */ }
  }
  trap("ytInitialPlayerResponse");
  trap("ytInitialData");

  // ---------- 2. Hide leftover ad containers ----------
  const HIDE = [
    "ytd-ad-slot-renderer", "ytd-in-feed-ad-layout-renderer", "ytd-display-ad-renderer",
    "ytd-promoted-sparkles-web-renderer", "ytd-promoted-video-renderer", "ytd-banner-promo-renderer",
    "ytd-companion-slot-renderer", "ytd-player-legacy-desktop-watch-ads-renderer",
    "#masthead-ad", "#player-ads", ".video-ads", ".ytp-ad-overlay-container",
    "ytm-promoted-sparkles-web-renderer", "ytm-companion-ad-renderer", "ytm-promoted-video-renderer",
    "ad-slot-renderer",
  ];
  const style = document.createElement("style");
  style.textContent = HIDE.join(",") + "{display:none !important;}";
  (document.head || document.documentElement).appendChild(style);

  // ---------- 3. Skip any ad that still starts ----------
  const SKIP_BUTTONS = [
    ".ytp-skip-ad-button", ".ytp-ad-skip-button", ".ytp-ad-skip-button-modern",
    ".ytp-ad-skip-button-container button", ".ytp-ad-overlay-close-button",
  ].join(",");
  let tweaked = false, savedMuted = false, savedRate = 1;

  setInterval(() => {
    const player = document.querySelector("#movie_player, .html5-video-player");
    if (!player) return;
    const video = player.querySelector("video");
    const button = document.querySelector(SKIP_BUTTONS);
    if (button) button.click();

    const adPlaying = player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting");
    if (adPlaying && video) {
      if (!tweaked) { savedMuted = video.muted; savedRate = video.playbackRate || 1; tweaked = true; }
      video.muted = true;
      video.playbackRate = 16;
      if (Number.isFinite(video.duration) && video.duration > 0) video.currentTime = Math.max(0, video.duration - 0.1);
    } else if (tweaked && video) {
      video.muted = savedMuted;
      video.playbackRate = savedRate;
      tweaked = false;
    }
  }, 250);
})();
