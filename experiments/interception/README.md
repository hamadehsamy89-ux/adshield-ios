# Experiment: removing ads inside the YouTube app

**This is a research testbed, not a finished feature.** It tests one question: *can ads be
removed from the YouTube app's own traffic on a normal, non-jailbroken iPhone?* The answer
isn't known yet. Nothing here has been run against real YouTube traffic.

A heads-up on terms: removing ads from the YouTube app is the thing Google's terms don't
allow, whatever the purpose. That's your call to make on your own account. This testbed only
touches traffic from your own iPhone and your own Mac.

## How it works

```
iPhone  --(WireGuard VPN, free app)-->  your Mac running mitmproxy  --> internet
                                         |
                                adshield_addon.py rewrites YouTube's API responses
```

The iPhone sends all its traffic to your Mac. mitmproxy decrypts it using a certificate you
install and trust on the phone, and the add-on removes ad entries from the response before the
YouTube app sees it. This is the same technique used by power-user proxy apps. Later, if it
works, the Mac part could move onto the phone as a VPN extension. That step needs Xcode (or the
cloud build) and is much harder.

## Files

| File | What it is | Tested here? |
|---|---|---|
| `pbwalk.py` | schema-free protobuf reader/editor | yes, 11 unit tests |
| `adblock_logic.py` | decides what to remove per response (JSON, protobuf, gRPC frame) | yes, 12 unit tests incl. 3000 random inputs |
| `adshield_addon.py` | plugs the logic into mitmproxy; also blocks QUIC so traffic stays readable | syntax only |
| `rules.json` | field numbers to remove in `block` mode. Empty on purpose | n/a |

Run the tests: `python3 -m unittest -v test_pbwalk test_logic`

## Why `rules.json` is empty

The YouTube app uses protobuf, and Google doesn't publish the field numbers. Guessing them
would silently break things, so the testbed **learns** them from real traffic:

1. **learn mode** records, for each API response, which fields contain ad-tracking URLs
   (`googleads.g.doubleclick.net`, `/pagead/`, ...). Nothing is changed.
2. You look at `learn.log`, find the field paths that hold ads (for example the field that
   always appears on `player` responses before a pre-roll ad), and put them in `rules.json`.
3. **block mode** removes exactly those fields. **auto mode** also tries a heuristic: it
   drops list entries that contain an ad URL while their sibling entries don't.

## Running it

Needs a download: `pip3 install mitmproxy` (open-source, from PyPI).

1. On the Mac: `mitmweb --mode wireguard -s adshield_addon.py --set adshield_mode=learn`
   It prints a QR code for the WireGuard connection.
2. On the iPhone: install the free **WireGuard** app, scan the QR code, switch the tunnel on.
3. In iPhone Safari, open `http://mitm.it`, download the iOS certificate, install it
   (Settings > Profile Downloaded), then enable it under Settings > General > About >
   Certificate Trust Settings.
4. Open the YouTube app and watch a few videos, scroll the home feed, and let some ads play.
   Look at `learn.log` and the mitmweb window.
5. Fill in `rules.json`, restart with `--set adshield_mode=block`, and see if ads disappear.

## What is likely to go wrong

- **The app may refuse the connection** (certificate pinning). Then the mitmweb window shows
  TLS errors for `youtubei.googleapis.com`, and this approach is dead on that app version.
- **Server-side ad insertion.** Some ads are spliced into the video stream itself on Google's
  servers. Nothing in the API response can remove those.
- **QUIC.** The add-on kills UDP/443 and strips `Alt-Svc` so the app falls back to TCP. That is
  untested.
- **YouTube updates** can change fields or add checks at any time.

## Clean up afterwards (important)

The certificate you installed can decrypt everything your iPhone sends while it is trusted.
When you're done: delete the profile (Settings > General > VPN & Device Management), switch
off the WireGuard tunnel, and delete `~/.mitmproxy` on the Mac. Never share that folder.
