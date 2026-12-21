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


class ChorusRateTests(unittest.TestCase):
    @patch("kemper_cmp.reader._session")
    def test_player_capture(self, session):
        from kemper_cmp.reader import read_effect_slots

        # Synthetic response frames reconstructed from the reported values.
        readings = iter([
            0, 0, 0, 0, 0, 65, "Vintage Chorus", 1, 7117, " 43%",
            3200, "2.0", 16383, "10.0", 65, 1, 0, 0,
        ])
        renders = []

        def query(payload=None, parser=None, label=None):
            if payload is None:
                return "Test"
            value = next(readings)
            if payload[5] == 0x41:
                return parser(payload[:5] + b"\x01" + payload[6:] + bytes(divmod(value, 128)))
            self.assertEqual(payload[5], 0x7C)
            renders.append(payload[7:].hex())
            return parser(payload[:5] + b"\x3c" + payload[6:] + value.encode() + b"\0")

        session.return_value.__enter__.return_value = query
        result = read_effect_slots("In", "Out", parameters=True)
        self.assertTrue(result["complete"])
        self.assertEqual(result["errors"], {})
        self.assertEqual(result["rig"]["effects"]["MOD"]["parameters"]["rate"],
                         {"raw": 3200, "display": "2.0"})
        self.assertEqual(renders, ["3a000041", "3a04374d", "3a140019", "3a157f7f"])

    def test_only_aligned_rate_values_are_unpacked(self):
        from kemper_cmp.reader import _read_controls

        for raw, expected in [(0, 0), (25, 25), (3200, 25), (3201, 3201), (16256, 127)]:
            with self.subTest(raw=raw):
                query = Mock(side_effect=[3200, "mix", raw, "rate", 3200, "depth", 65, 1])
                entry = {"type": {"raw": 65}}
                _read_controls(query, "A", entry, {})
                sent = [call.args[0] for call in query.call_args_list]
                self.assertEqual(sent[1], parameter_request("A.65.mix", 3200))
                self.assertEqual(sent[3], parameter_request("A.65.rate", expected))
                self.assertEqual(sent[5], parameter_request("A.65.depth", 3200))
                self.assertEqual(entry["parameters"]["rate"]["raw"], raw)
