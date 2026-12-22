"""mitmproxy add-on: removes ads from the YouTube app's API responses.  EXPERIMENT.

    mitmweb --mode wireguard -s adshield_addon.py --set adshield_mode=learn

Modes: learn (default, changes nothing), block, auto. See README.md in this folder.
Needs mitmproxy 10 or newer. This file was written without mitmproxy installed, so it has
only been syntax-checked; the logic it calls (adblock_logic.py, pbwalk.py) is unit-tested.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import adblock_logic  # noqa: E402
from mitmproxy import ctx, http  # noqa: E402

YOUTUBE_HOST_SUFFIXES = ("youtube.com", "youtubei.googleapis.com", "googlevideo.com")
API_HOST_SUFFIXES = ("youtube.com", "youtubei.googleapis.com")


def _host_matches(host: str, suffixes) -> bool:
    return any(host == s or host.endswith("." + s) for s in suffixes)


class AdShield:
    def __init__(self):
        self.rules = {}
        self.totals = {"seen": 0, "changed": 0, "removed": 0}

    # ---------------------------------------------------------------- setup
    def load(self, loader):
        loader.add_option("adshield_mode", str, "learn", "AdShield mode: learn, block or auto")
        loader.add_option("adshield_rules", str, str(HERE / "rules.json"), "Path to the rules file")
        loader.add_option("adshield_log", str, str(HERE / "learn.log"), "Where learn mode writes JSON lines")

    def configure(self, updated):
        if "adshield_mode" in updated and ctx.options.adshield_mode not in ("learn", "block", "auto"):
            raise ValueError("adshield_mode must be learn, block or auto")
        if "adshield_rules" in updated or not self.rules:
            try:
                self.rules = adblock_logic.load_rules(json.loads(Path(ctx.options.adshield_rules).read_text()))
            except FileNotFoundError:
                self.rules = {}

    # ---------------------------------------------------------------- QUIC
    # The app prefers HTTP/3 (QUIC over UDP). Make it fall back to TCP, where we can read it.
    def udp_start(self, flow):
        try:
            if flow.server_conn.address and flow.server_conn.address[1] == 443:
                flow.kill()
        except Exception:
            pass

    # ---------------------------------------------------------------- responses
    def response(self, flow: http.HTTPFlow):
        host = flow.request.pretty_host
        if not _host_matches(host, YOUTUBE_HOST_SUFFIXES + ("googleapis.com",)):
            return

        # Stop the server advertising HTTP/3, so later requests stay on TCP.
        flow.response.headers.pop("alt-svc", None)

        if not _host_matches(host, API_HOST_SUFFIXES):
            return
        endpoint = adblock_logic.endpoint_of(flow.request.path)
        if endpoint is None:
            return

        mode = ctx.options.adshield_mode
        result = adblock_logic.process(
            endpoint, flow.response.headers.get("content-type", ""),
            flow.response.content or b"", mode, self.rules,
        )
        self.totals["seen"] += 1

        if mode == "learn":
            self._log({
                "t": round(time.time()), "host": host, "endpoint": endpoint,
                "content_type": flow.response.headers.get("content-type", ""),
                "bytes": len(flow.response.content or b""), "kind": result.kind,
                "head_hex": (flow.response.content or b"")[:16].hex(),
                "ad_candidates": result.candidates,
            })
            return

        if result.body is not None:
            flow.response.content = result.body
            self.totals["changed"] += 1
            self.totals["removed"] += result.removed
            ctx.log.info(f"AdShield: removed {result.removed} ad item(s) from /{endpoint} ({result.kind})")

    def done(self):
        ctx.log.info(f"AdShield totals: {self.totals}")

    def _log(self, record: dict):
        with open(ctx.options.adshield_log, "a") as handle:
            handle.write(json.dumps(record) + "\n")


addons = [AdShield()]
