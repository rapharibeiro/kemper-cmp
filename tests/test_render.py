"""Regression coverage for a reported Player Vintage Chorus Rate response."""

import unittest
from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kemper_cmp.reader import ReplyError, _wait
from kemper_cmp.sysex import parameter_request, parse_parameter

KEY = "MOD.65.rate"
REQUEST = bytes.fromhex("00 20 33 02 7F 7C 00 3A 14 19 00")
REPLY = bytes.fromhex("00 20 33 02 7F 3C 00 3A 14 00 7F 31 30 2E 30 00")


class RenderTests(unittest.TestCase):
    def test_reported_mismatch(self):
        self.assertEqual(parameter_request(KEY, 3200), REQUEST)
        self.assertEqual(parse_parameter(REPLY, KEY, 127), "10.0")
        port = Mock()
        port.poll.return_value = SimpleNamespace(type="sysex", data=REPLY)
        with patch("kemper_cmp.reader.time.monotonic", side_effect=[0, 0.1, 1]):
            with self.assertRaisesRegex(ReplyError, "requested 3200, received 127"):
                _wait(port, 1, partial(parse_parameter, key=KEY, raw=3200), "rate")

    def test_later_matching_reply_wins(self):
        port = Mock()
        matching = REPLY[:9] + REQUEST[9:] + b"test\0"
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=data)
                                 for data in (REPLY, matching)]
        self.assertEqual(_wait(port, 1, partial(parse_parameter, key=KEY, raw=3200), "rate"),
                         "test")

    def test_other_addresses_ignored_and_truncated_echo_rejected(self):
        self.assertIsNone(parse_parameter(REPLY, "MOD.65.depth", 3200))
        for tail in (b"", b"\0", b"\x80\x00"):
            with self.assertRaisesRegex(ValueError, "Invalid rendered value bytes"):
                parse_parameter(REPLY[:9] + tail, KEY, 3200)
