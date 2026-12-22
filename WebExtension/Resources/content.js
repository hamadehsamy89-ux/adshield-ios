// Content script (isolated world, runs at document_start on youtube.com).
// Three layers, each a fallback for the one before it:
//   1. inject.js  - strips ad data before YouTube's player sees it       (page world)
//   2. CSS        - hides leftover ad containers
//   3. skipAds()  - if an ad still starts: click Skip, or mute + fast-forward it

(() => {
  "use strict";
  const api = typeof browser !== "undefined" ? browser : chrome;
  const root = document.documentElement;

  // --- 1. Inject the page-world script right away (don't wait for settings: the very first
  //        player response is parsed within milliseconds). It checks data-adshield on <html>
  //        every time, so we can still turn it off afterwards.
  const script = document.createElement("script");
  script.src = api.runtime.getURL("inject.js");
  script.async = false;
  script.onload = () => script.remove();
  root.appendChild(script);

  // --- 2. Cosmetic hiding
  const HIDE_SELECTORS = [
    "ytd-ad-slot-renderer", "ytd-in-feed-ad-layout-renderer", "ytd-display-ad-renderer",
    "ytd-promoted-sparkles-web-renderer", "ytd-promoted-video-renderer", "ytd-banner-promo-renderer",
    "ytd-companion-slot-renderer", "ytd-player-legacy-desktop-watch-ads-renderer",
    "#masthead-ad", "#player-ads", ".video-ads", ".ytp-ad-overlay-container",
    "ytm-promoted-sparkles-web-renderer", "ytm-companion-ad-renderer", "ytm-promoted-video-renderer",
    "ad-slot-renderer",
  ];
  const style = document.createElement("style");
  style.textContent = HIDE_SELECTORS.join(",") + "{display:none !important;}";

  // --- 3. Skip ads that slip through
  const SKIP_BUTTONS = [
    ".ytp-skip-ad-button", ".ytp-ad-skip-button", ".ytp-ad-skip-button-modern",
    ".ytp-ad-skip-button-container button", ".ytp-ad-overlay-close-button",
  ].join(",");

  let tweaked = false;         // did we mute / speed up the video?
  let savedMuted = false;
  let savedRate = 1;
  let timer = null;

  function skipAds() {
    const player = document.querySelector("#movie_player, .html5-video-player");
    if (!player) return;
    const video = player.querySelector("video");

    const button = document.querySelector(SKIP_BUTTONS);
    if (button) button.click();

    const adPlaying = player.classList.contains("ad-showing") || player.classList.contains("ad-interrupting");
    if (adPlaying && video) {
      if (!tweaked) {
        savedMuted = video.muted;
        savedRate = video.playbackRate || 1;
        tweaked = true;
      }
      video.muted = true;
      video.playbackRate = 16;
      if (Number.isFinite(video.duration) && video.duration > 0) {
        video.currentTime = Math.max(0, video.duration - 0.1);
      }
    } else if (tweaked && video) {
      video.muted = savedMuted;
      video.playbackRate = savedRate;
      tweaked = false;
    }
  }

  function start() {
    root.removeAttribute("data-adshield");
    if (!style.isConnected) root.appendChild(style);
    if (!timer) timer = setInterval(skipAds, 250);
  }

  function stop() {
    root.setAttribute("data-adshield", "off");
    style.remove();
    if (timer) { clearInterval(timer); timer = null; }
  }

  // Ask the background script (-> native app) whether blocking is on.
  api.runtime.sendMessage({ type: "getSettings" }).then(
    (settings) => (settings && settings.enabled === false ? stop() : start()),
    () => start() // can't reach the app: keep blocking
  );
})();
