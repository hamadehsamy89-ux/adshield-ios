"""Schema-less protobuf helpers (pure Python, no dependencies).

The YouTube iOS app talks protobuf, and we don't have Google's .proto files. Field NUMBERS
are stable (that's the point of protobuf), so we work with numbers only:

  parse()            split a message into its fields, keeping the exact original bytes
  drop_fields()      remove fields at explicit paths, e.g. (2, 5) = field 5 inside field 2
  find_ad_paths()    LEARN: list every field whose bytes contain an ad signature
  strip_ad_items()   AUTO: remove list entries that contain an ad signature but whose siblings don't

Unchanged fields are copied byte-for-byte, so a message we don't modify is never altered.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

# Strings that appear in ad impression / tracking URLs and essentially nowhere else.
DEFAULT_SIGNATURES = (
    b"googleads.g.doubleclick.net",
    b"doubleclick.net/pcs/click",
    b"pagead2.googlesyndication.com",
    b"googleadservices.com",
    b"/pagead/",
    b"/api/stats/ads",
)


class ProtoError(ValueError):
    """The bytes are not a valid protobuf message."""


@dataclass
class Field:
    number: int
    wire: int
    raw: bytes      # the complete encoded field (tag + length + payload), exactly as received
    payload: bytes  # for wire type 2: the inner bytes; otherwise the value bytes


def read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        if pos >= len(buf):
            raise ProtoError("truncated varint")
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ProtoError("varint too long")


def write_varint(value: int) -> bytes:
    if value < 0:
        raise ProtoError("negative varint")
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def encode_len_field(number: int, payload: bytes) -> bytes:
    return write_varint((number << 3) | 2) + write_varint(len(payload)) + payload


def parse(buf: bytes) -> list[Field]:
    """Split `buf` into fields. Raises ProtoError unless the whole buffer is a valid message."""
    fields: list[Field] = []
    pos, size = 0, len(buf)
    while pos < size:
        start = pos
        tag, pos = read_varint(buf, pos)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise ProtoError("field number 0")
        value_start = pos
        if wire == 0:
            _, pos = read_varint(buf, pos)
            payload = buf[value_start:pos]
        elif wire == 1:
            pos += 8
            payload = buf[value_start:pos]
        elif wire == 5:
            pos += 4
            payload = buf[value_start:pos]
        elif wire == 2:
            length, pos = read_varint(buf, pos)
            value_start = pos
            pos += length
            payload = buf[value_start:pos]
        else:
            raise ProtoError(f"unsupported wire type {wire}")
        if pos > size:
            raise ProtoError("field runs past the end of the message")
        fields.append(Field(number, wire, buf[start:pos], payload))
    return fields


def serialize(fields: Iterable[Field]) -> bytes:
    return b"".join(f.raw for f in fields)


def drop_fields(buf: bytes, paths: set[tuple[int, ...]], _prefix: tuple[int, ...] = ()) -> tuple[bytes, int]:
    """Remove every field whose number-path is in `paths`. Returns (new_bytes, fields_removed).

    A path is the chain of field numbers from the top: (68,) is top-level field 68 and
    (2, 5) is field 5 inside the message stored in field 2. Lengths are recomputed.
    """
    out: list[bytes] = []
    removed = 0
    for f in parse(buf):
        path = _prefix + (f.number,)
        if path in paths:
            removed += 1
            continue
        if f.wire == 2 and any(len(p) > len(path) and p[: len(path)] == path for p in paths):
            try:
                inner, count = drop_fields(f.payload, paths, path)
            except ProtoError:
                inner, count = f.payload, 0
            if count:
                out.append(encode_len_field(f.number, inner))
                removed += count
                continue
        out.append(f.raw)
    return b"".join(out), removed


def find_ad_paths(buf: bytes, signatures: Iterable[bytes] = DEFAULT_SIGNATURES,
                  max_depth: int = 6, _prefix: tuple[int, ...] = ()) -> list[dict]:
    """LEARN mode: every field (at every level) whose bytes contain an ad signature."""
    signatures = tuple(signatures)
    try:
        fields = parse(buf)
    except ProtoError:
        return []
    total = Counter(f.number for f in fields if f.wire == 2)
    hits = [(f, [s for s in signatures if s in f.payload]) for f in fields if f.wire == 2]
    hits = [(f, sigs) for f, sigs in hits if sigs]
    matching = Counter(f.number for f, _ in hits)

    results: list[dict] = []
    for f, sigs in hits:
        path = _prefix + (f.number,)
        results.append({
            "path": list(path),
            "signatures": [s.decode("latin-1") for s in sigs],
            "siblings_same_number": total[f.number],
            "siblings_with_signature": matching[f.number],
            "bytes": len(f.payload),
        })
        if len(path) < max_depth:
            results.extend(find_ad_paths(f.payload, signatures, max_depth, path))
    return results


def strip_ad_items(buf: bytes, signatures: Iterable[bytes] = DEFAULT_SIGNATURES,
                   max_depth: int = 8, _depth: int = 0) -> tuple[bytes, int]:
    """AUTO mode (heuristic): drop list entries that carry an ad signature while at least one
    sibling entry with the same field number does not. Entries are only dropped, never edited,
    except to re-encode a parent whose child list shrank. Returns (new_bytes, entries_removed)."""
    signatures = tuple(signatures)
    fields = parse(buf)
    total = Counter(f.number for f in fields if f.wire == 2)
    has_sig = [f.wire == 2 and any(s in f.payload for s in signatures) for f in fields]
    matching = Counter(f.number for f, flag in zip(fields, has_sig) if flag)

    out: list[bytes] = []
    removed = 0
    for f, flag in zip(fields, has_sig):
        if not flag:
            out.append(f.raw)
            continue
        if total[f.number] >= 2 and matching[f.number] < total[f.number]:
            removed += 1          # an ad among normal entries: drop this entry
            continue
        if _depth < max_depth:
            try:
                inner, count = strip_ad_items(f.payload, signatures, max_depth, _depth + 1)
            except ProtoError:
                inner, count = f.payload, 0
            if count:
                out.append(encode_len_field(f.number, inner))
                removed += count
                continue
        out.append(f.raw)
    return b"".join(out), removed
