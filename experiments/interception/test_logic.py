"""Tests for adblock_logic.py. Run:  python3 -m unittest -v test_logic   (from this folder)"""
import json
import random
import unittest

import adblock_logic as logic
import pbwalk
from pbwalk import encode_len_field as f_len, write_varint

AD_URL = b"https://googleads.g.doubleclick.net/pagead/interaction/?ai=abc"
RULES = logic.load_rules({"rules": [{"endpoint": "player", "path": [68]}, {"endpoint": "*", "path": [9, 4]}]})


class HelperTests(unittest.TestCase):
    def test_endpoint_of(self):
        self.assertEqual(logic.endpoint_of("/youtubei/v1/player?prettyPrint=false"), "player")
        self.assertEqual(logic.endpoint_of("/youtubei/v1/reel/reel_watch_sequence"), "reel/reel_watch_sequence")
        self.assertIsNone(logic.endpoint_of("/watch?v=abc"))

    def test_load_rules(self):
        self.assertEqual(RULES, {"player": {(68,)}, "*": {(9, 4)}})
        with self.assertRaises(ValueError):
            logic.load_rules({"rules": [{"path": []}]})


class JsonTests(unittest.TestCase):
    def test_block_removes_ad_keys_and_feed_entries(self):
        body = json.dumps({
            "adPlacements": [1, 2], "videoDetails": {"title": "x"},
            "contents": [{"richItemRenderer": {"content": {"videoRenderer": {"id": "a"}}}},
                         {"richItemRenderer": {"content": {"adSlotRenderer": {}}}},
                         {"richItemRenderer": {"content": {"videoRenderer": {"id": "b"}}}}],
        }).encode()
        result = logic.process("browse", "application/json", body, "block", RULES)
        data = json.loads(result.body)
        self.assertEqual(result.removed, 2)
        self.assertNotIn("adPlacements", data)
        self.assertEqual(len(data["contents"]), 2)
        self.assertEqual(data["videoDetails"], {"title": "x"})

    def test_clean_json_is_left_untouched(self):
        result = logic.process("next", "application/json", b'{"contents":[1,2,3]}', "block", RULES)
        self.assertEqual((result.kind, result.body, result.removed), ("json", None, 0))

    def test_learn_never_modifies(self):
        result = logic.process("player", "application/json", b'{"adPlacements":[1]}', "learn", RULES)
        self.assertIsNone(result.body)
        self.assertEqual(result.candidates, [{"json_ad_items_found": 1}])


class ProtobufTests(unittest.TestCase):
    def setUp(self):
        self.clean = f_len(1, b"title") + f_len(2, b"stream info")
        self.message = self.clean + f_len(68, f_len(1, AD_URL))

    def test_block_drops_ruled_field_only_on_matching_endpoint(self):
        hit = logic.process("player", "application/x-protobuf", self.message, "block", RULES)
        self.assertEqual((hit.kind, hit.body, hit.removed), ("protobuf", self.clean, 1))
        miss = logic.process("next", "application/x-protobuf", self.message, "block", RULES)
        self.assertIsNone(miss.body)

    def test_wildcard_rule_applies_everywhere(self):
        msg = f_len(9, f_len(4, b"ad") + f_len(5, b"keep"))
        result = logic.process("browse", "application/x-protobuf", msg, "block", RULES)
        self.assertEqual(result.body, f_len(9, f_len(5, b"keep")))

    def test_learn_reports_candidates_and_changes_nothing(self):
        result = logic.process("player", "application/x-protobuf", self.message, "learn", RULES)
        self.assertIsNone(result.body)
        self.assertIn([68], [c["path"] for c in result.candidates])

    def test_auto_removes_ad_entry_among_normal_ones(self):
        feed = f_len(1, f_len(2, b"video A") + f_len(2, f_len(3, AD_URL)) + f_len(2, b"video B"))
        result = logic.process("browse", "application/x-protobuf", feed, "auto", {})
        self.assertEqual(result.body, f_len(1, f_len(2, b"video A") + f_len(2, b"video B")))

    def test_grpc_frame_is_rewrapped_with_correct_length(self):
        framed = b"\x00" + len(self.message).to_bytes(4, "big") + self.message
        result = logic.process("player", "application/grpc", framed, "block", RULES)
        self.assertEqual(result.kind, "grpc")
        self.assertEqual(result.body, b"\x00" + len(self.clean).to_bytes(4, "big") + self.clean)

    def test_unparseable_body_is_ignored(self):
        result = logic.process("player", "text/plain", b"\xff\xfe not a message", "block", RULES)
        self.assertEqual((result.kind, result.body), ("unknown", None))


class RobustnessTests(unittest.TestCase):
    def test_random_bytes_never_raise_and_output_still_parses(self):
        rng = random.Random(1234)
        for _ in range(3000):
            blob = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 80)))
            for mode in ("learn", "block", "auto"):
                result = logic.process("player", "application/x-protobuf", blob, mode, RULES)
                if result.body is not None and result.kind == "protobuf":
                    pbwalk.parse(result.body)


if __name__ == "__main__":
    unittest.main()
