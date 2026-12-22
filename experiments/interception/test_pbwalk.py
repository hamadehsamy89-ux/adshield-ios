"""Tests for pbwalk.py. Run:  python3 -m unittest -v test_pbwalk   (from this folder)"""
import unittest

import pbwalk
from pbwalk import ProtoError, encode_len_field, write_varint

AD_URL = b"https://googleads.g.doubleclick.net/pagead/interaction/?ai=abc"


def f_varint(number: int, value: int) -> bytes:
    return write_varint(number << 3) + write_varint(value)


def f_len(number: int, payload: bytes) -> bytes:
    return encode_len_field(number, payload)


class ParseTests(unittest.TestCase):
    def test_roundtrip_is_byte_identical(self):
        msg = f_len(1, b"title") + f_varint(3, 300) + f_len(2, f_len(5, b"x" * 200)) + b"\x4d\x01\x02\x03\x04"
        self.assertEqual(pbwalk.serialize(pbwalk.parse(msg)), msg)

    def test_large_varints(self):
        for n in (0, 1, 127, 128, 300, 2**32, 2**63):
            value, pos = pbwalk.read_varint(write_varint(n), 0)
            self.assertEqual(value, n)

    def test_garbage_raises(self):
        for bad in (b"\xff\xff\xff", b"\x0a\x05ab", b"\x00", b"\x0b"):
            with self.assertRaises(ProtoError):
                pbwalk.parse(bad)


class DropTests(unittest.TestCase):
    def test_drop_top_level(self):
        keep = f_len(1, b"title") + f_varint(3, 7)
        msg = f_len(68, b"ad payload") + keep
        out, removed = pbwalk.drop_fields(msg, {(68,)})
        self.assertEqual((out, removed), (keep, 1))

    def test_drop_nested_recomputes_length(self):
        inner_before = f_len(5, b"x" * 300) + f_len(6, b"keep")
        msg = f_len(2, inner_before) + f_len(9, b"other")
        out, removed = pbwalk.drop_fields(msg, {(2, 5)})
        self.assertEqual(removed, 1)
        fields = pbwalk.parse(out)
        self.assertEqual([f.number for f in fields], [2, 9])
        self.assertEqual(fields[0].payload, f_len(6, b"keep"))   # length prefix shrank correctly
        self.assertEqual(fields[1].raw, f_len(9, b"other"))

    def test_nothing_to_drop_is_identical(self):
        msg = f_len(1, b"a") + f_len(2, f_len(3, b"b"))
        self.assertEqual(pbwalk.drop_fields(msg, {(7,), (2, 9)}), (msg, 0))


class AdDetectionTests(unittest.TestCase):
    def test_find_ad_paths_reports_the_chain(self):
        msg = f_len(1, b"video title") + f_len(9, f_varint(1, 1) + f_len(4, AD_URL))
        paths = [tuple(h["path"]) for h in pbwalk.find_ad_paths(msg)]
        self.assertIn((9,), paths)
        self.assertIn((9, 4), paths)
        self.assertNotIn((1,), paths)

    def test_find_ad_paths_none_for_clean_message(self):
        self.assertEqual(pbwalk.find_ad_paths(f_len(1, b"hello") + f_varint(2, 5)), [])

    def test_strip_ad_item_among_normal_entries(self):
        video_a, video_b = f_len(2, b"video A"), f_len(2, b"video B")
        ad = f_len(2, f_len(3, AD_URL))
        feed = f_len(1, video_a + ad + video_b)
        out, removed = pbwalk.strip_ad_items(feed)
        self.assertEqual(removed, 1)
        self.assertEqual(out, f_len(1, video_a + video_b))

    def test_strip_leaves_lone_entry_alone(self):
        # A single entry has no normal siblings to compare against, so it is NOT removed.
        msg = f_len(1, f_len(3, AD_URL))
        out, removed = pbwalk.strip_ad_items(msg)
        self.assertEqual((out, removed), (msg, 0))

    def test_strip_clean_message_unchanged(self):
        msg = f_len(1, f_len(2, b"a") + f_len(2, b"b"))
        self.assertEqual(pbwalk.strip_ad_items(msg), (msg, 0))


if __name__ == "__main__":
    unittest.main()
