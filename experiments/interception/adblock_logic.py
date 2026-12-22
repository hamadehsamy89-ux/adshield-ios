"""Decides what to do with one YouTube API response body. No mitmproxy imports, so it can be
tested on its own (see test_logic.py). adshield_addon.py wires it into mitmproxy.

Modes
  learn  never changes anything; reports which protobuf fields contain ad signatures
  block  removes the exact fields listed in rules.json (+ ad entries in JSON responses)
  auto   block + the heuristic that drops list entries carrying an ad signature
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import pbwalk

ENDPOINT_RE = re.compile(r"^/youtubei/v1/([A-Za-z0-9_/]+)")

JSON_DROP_KEYS = {"adPlacements", "playerAds", "adSlots", "adBreakHeartbeatParams"}
JSON_AD_ENTRY_KEYS = {
    "adSlotRenderer", "promotedSparklesWebRenderer", "promotedSparklesTextSearchRenderer",
    "displayAdRenderer", "searchPyvRenderer", "compactPromotedVideoRenderer",
    "inFeedAdLayoutRenderer", "mastheadAdRenderer",
}


@dataclass
class Result:
    kind: str                       # "json", "protobuf", "grpc", or "unknown"
    body: bytes | None = None       # replacement body, or None to leave the response untouched
    removed: int = 0
    candidates: list = field(default_factory=list)   # learn mode: fields with ad signatures


def endpoint_of(path: str) -> str | None:
    match = ENDPOINT_RE.match(path)
    return match.group(1) if match else None


def load_rules(data: dict) -> dict[str, set[tuple[int, ...]]]:
    """rules.json -> {endpoint: {path, ...}}. Endpoint "*" applies to every endpoint."""
    rules: dict[str, set[tuple[int, ...]]] = {}
    for rule in data.get("rules", []):
        path = tuple(int(n) for n in rule["path"])
        if not path:
            raise ValueError("a rule needs a non-empty path")
        rules.setdefault(rule.get("endpoint", "*"), set()).add(path)
    return rules


# ---------------------------------------------------------------- JSON
def _is_ad_entry(node, depth=0) -> bool:
    if not isinstance(node, dict) or depth > 3:
        return False
    if JSON_AD_ENTRY_KEYS & node.keys():
        return True
    return any(isinstance(v, dict) and _is_ad_entry(v, depth + 1) for v in node.values())


def scrub_json(node, depth=0) -> int:
    """Remove ad keys and ad list entries in place. Returns how many were removed."""
    if depth > 60:
        return 0
    removed = 0
    if isinstance(node, list):
        for i in range(len(node) - 1, -1, -1):
            if _is_ad_entry(node[i]):
                del node[i]
                removed += 1
            else:
                removed += scrub_json(node[i], depth + 1)
    elif isinstance(node, dict):
        for key in JSON_DROP_KEYS & node.keys():
            del node[key]
            removed += 1
        for value in list(node.values()):
            removed += scrub_json(value, depth + 1)
    return removed


# ---------------------------------------------------------------- protobuf
def _process_protobuf(endpoint: str, data: bytes, mode: str, rules) -> tuple[bytes, int, list]:
    candidates: list = []
    removed = 0
    if mode == "learn":
        return data, 0, pbwalk.find_ad_paths(data)

    paths = rules.get(endpoint, set()) | rules.get("*", set())
    if paths:
        data, count = pbwalk.drop_fields(data, paths)
        removed += count
    if mode == "auto":
        data, count = pbwalk.strip_ad_items(data)
        removed += count
    return data, removed, candidates


def process(endpoint: str, content_type: str, body: bytes, mode: str, rules) -> Result:
    """Never raises: on anything unexpected, returns Result(kind="unknown") and the body is untouched."""
    if not body:
        return Result("unknown")
    content_type = (content_type or "").lower()

    # JSON (web and mobile-web clients, some app endpoints)
    if "json" in content_type or body.lstrip()[:1] in (b"{", b"["):
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if data is not None:
            if mode == "learn":
                probe = json.loads(body)
                return Result("json", None, 0, [{"json_ad_items_found": scrub_json(probe)}])
            removed = scrub_json(data)
            if removed:
                return Result("json", json.dumps(data, separators=(",", ":")).encode(), removed)
            return Result("json")

    # protobuf, either bare or inside a single gRPC-style frame (1 flag byte + 4 length bytes)
    try:
        pbwalk.parse(body)
        framed = False
    except pbwalk.ProtoError:
        framed = len(body) >= 5 and body[0] in (0, 1) and int.from_bytes(body[1:5], "big") == len(body) - 5
        if not framed:
            return Result("unknown")
    try:
        inner = body[5:] if framed else body
        new_inner, removed, candidates = _process_protobuf(endpoint, inner, mode, rules)
    except pbwalk.ProtoError:
        return Result("unknown")

    kind = "grpc" if framed else "protobuf"
    if not removed:
        return Result(kind, None, 0, candidates)
    if framed:
        return Result(kind, body[:1] + len(new_inner).to_bytes(4, "big") + new_inner, removed)
    return Result(kind, new_inner, removed)
