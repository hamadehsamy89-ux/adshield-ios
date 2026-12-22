#!/usr/bin/env python3
"""Generate the Safari content-blocker rule files bundled with AdShield.

    python3 tools/build_rules.py

Writes three files into ContentBlocker/Rules/:
  blocklist-all.json      general ad/tracker rules + YouTube rules   (mode "Everything")
  blocklist-youtube.json  YouTube-only rules                         (mode "YouTube only")
  blocklist-off.json      one harmless placeholder rule              (mode "Off")

This is a small, hand-picked STARTER list. For full coverage, convert a community
list (EasyList, AdGuard Base) with AdGuard's SafariConverterLib and drop the output
in as blocklist-all.json. Safari accepts at most 150,000 rules per extension.

Safari's url-filter regex is a restricted subset: no "|" alternation and no {n,m}
repetition. build_rules.py checks for that before writing.
"""
import json
import pathlib
import re
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "ContentBlocker" / "Rules"

# Third-party ad networks and trackers. Deliberately NOT included: googlevideo.com,
# ytimg.com, gstatic.com, googletagmanager.com, facebook.net — blocking those breaks
# video playback or common site features.
AD_DOMAINS = """
doubleclick.net googlesyndication.com googleadservices.com googletagservices.com
2mdn.net adnxs.com adsrvr.org advertising.com adform.net adition.com
amazon-adsystem.com bidswitch.net casalemedia.com contextweb.com criteo.com criteo.net
openx.net outbrain.com taboola.com pubmatic.com rubiconproject.com smartadserver.com
sharethrough.com teads.tv media.net yieldmo.com sovrn.com lijit.com indexww.com
33across.com triplelift.com gumgum.com adcolony.com applovin.com unityads.unity3d.com
moatads.com adsafeprotected.com doubleverify.com serving-sys.com zedo.com revcontent.com
mgid.com popads.net popcash.net propellerads.com exoclick.com trafficjunky.net
scorecardresearch.com quantserve.com krxd.net bluekai.com demdex.net everesttech.net
mathtag.com rlcdn.com agkn.com bidr.io tapad.com crwdcntrl.net adroll.com
""".split()

# Country-specific Google ad hosts (adservice.google.com, adservice.google.de, ...).
AD_HOST_PREFIXES = ["adservice.google."]

# Conservative cosmetic selectors: only things that are essentially always ad slots.
GENERIC_HIDE = [
    "ins.adsbygoogle", ".adsbygoogle", "[id^='google_ads_iframe']", "[id^='div-gpt-ad']",
    "[id^='google_ads_']", ".ad-slot", ".ad-container", ".ad-banner", ".advert",
    ".advertisement", "[data-ad-slot]", "[data-google-query-id]", "[aria-label='Advertisement']",
]

YOUTUBE_DOMAIN = ["*youtube.com"]

# Ad-related elements on youtube.com (desktop "ytd-" and mobile "ytm-" layouts).
YOUTUBE_HIDE = [
    "ytd-ad-slot-renderer", "ytd-in-feed-ad-layout-renderer", "ytd-display-ad-renderer",
    "ytd-promoted-sparkles-web-renderer", "ytd-promoted-video-renderer",
    "ytd-banner-promo-renderer", "ytd-statement-banner-renderer", "ytd-companion-slot-renderer",
    "ytd-player-legacy-desktop-watch-ads-renderer", "#masthead-ad", "#player-ads",
    ".video-ads", ".ytp-ad-overlay-container", ".ytp-ad-image-overlay",
    "ytm-promoted-sparkles-web-renderer", "ytm-companion-ad-renderer",
    "ytm-promoted-video-renderer", "ad-slot-renderer",
]

# Ad-impression and ad-tracking endpoints on youtube.com. One rule each (no alternation).
YOUTUBE_BLOCK_PATHS = ["/api/stats/ads", "/pagead/", "/ptracking"]


def domain_rule(domain: str) -> dict:
    esc = re.escape(domain)
    return {
        "trigger": {"url-filter": rf"^[^:]+://+([^:/]+\.)?{esc}[:/]"},
        "action": {"type": "block"},
    }


def host_prefix_rule(prefix: str) -> dict:
    return {
        "trigger": {"url-filter": rf"^[^:]+://+{re.escape(prefix)}"},
        "action": {"type": "block"},
    }


def hide_rule(selectors, if_domain=None) -> dict:
    trigger = {"url-filter": ".*"}
    if if_domain:
        trigger["if-domain"] = if_domain
    return {"trigger": trigger, "action": {"type": "css-display-none", "selector": ", ".join(selectors)}}


def youtube_rules() -> list:
    rules = [
        {
            "trigger": {"url-filter": rf"^[^:]+://+([^:/]+\.)?youtube\.com{re.escape(path)}"},
            "action": {"type": "block"},
        }
        for path in YOUTUBE_BLOCK_PATHS
    ]
    rules.append(hide_rule(YOUTUBE_HIDE, YOUTUBE_DOMAIN))
    return rules


def general_rules() -> list:
    rules = [domain_rule(d) for d in sorted(set(AD_DOMAINS))]
    rules += [host_prefix_rule(p) for p in AD_HOST_PREFIXES]
    rules.append(hide_rule(GENERIC_HIDE))
    return rules


def validate(rules: list, name: str) -> None:
    assert rules, f"{name}: empty rule list (Safari rejects it)"
    assert len(rules) <= 150_000, f"{name}: too many rules"
    for r in rules:
        pattern = r["trigger"]["url-filter"]
        if "|" in pattern or re.search(r"\{\d", pattern):
            sys.exit(f"{name}: unsupported regex in Safari content blocker: {pattern}")
        re.compile(pattern)  # must at least be valid regex
        assert r["action"]["type"] in {"block", "css-display-none", "ignore-previous-rules"}


def write(name: str, rules: list) -> None:
    validate(rules, name)
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(rules, indent=1) + "\n")
    print(f"wrote {path.relative_to(OUT.parent.parent)}  ({len(rules)} rules)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    write("blocklist-all", general_rules() + youtube_rules())
    write("blocklist-youtube", youtube_rules())
    # Safari rejects an empty list, so "Off" ships a rule that can never match.
    write("blocklist-off", [{
        "trigger": {"url-filter": r"^https?://adshield\.invalid/never-matches"},
        "action": {"type": "block"},
    }])


if __name__ == "__main__":
    main()
