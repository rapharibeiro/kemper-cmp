"""Offline slot discovery with synthetic replies."""

import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kemper_cmp.__main__ import main
from kemper_cmp.reader import ReplyError, read_effect_slots
from kemper_cmp.sysex import parse_parameter


class EffectTests(unittest.TestCase):
    def test_cli_exchange(self):
        mido = MagicMock()
        backend = mido.Backend.return_value
        backend.get_input_names.return_value = ["In"]
        backend.get_output_names.return_value = ["Out"]
        header = bytes.fromhex("00 20 33 00 00")
        name = header + bytes.fromhex("03 00 00 01") + b"Test\0"
        replies = [name]
        requests = []
        for page in [50, 51, 52, 53, 56, 58, 60, 61]:
            address = bytes([0, page, 0])
            requests.append(b"\x41" + address)
            if page == 51:
                replies.append(header + b"\x01" + address + b"\0\0")
                continue
            value = address + b"\0\x01"
            switch = bytes([0, page, 3])
            requests.extend([b"\x7c" + value, b"\x41" + switch])
            replies.extend([header + b"\x01" + value, header + b"\x3c" + value + b"Wah Wah\0",
                            header + b"\x01" + switch + bytes([0, int(page != 52)])])
        replies.append(name)
        port = backend.open_input.return_value.__enter__.return_value
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=d) for d in replies]
        out = io.StringIO()
        with patch.dict("sys.modules", {"mido": mido}), redirect_stdout(out):
            self.assertEqual(main(["effect-slots", "--input", "In", "--output", "Out"]), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["complete"])
        slots = result["rig"]["effects"]
        self.assertEqual(list(slots), ["A", "B", "C", "D", "X", "MOD", "DLY", "REV"])
        self.assertEqual(slots["A"]["state"], "on")
        self.assertEqual(slots["B"]["state"], "empty")
        self.assertEqual(slots["C"]["state"], "off")
        self.assertEqual(slots["C"]["type"]["display"], "Wah Wah")
        sent = [call.kwargs["data"][5:] for call in mido.Message.call_args_list]
        rig = bytes.fromhex("43 00 00 01")
        self.assertEqual(sent, [rig, *requests, rig])

    def test_ignore_other_module(self):
        self.assertIsNone(parse_parameter(bytes.fromhex("00 20 33 00 00 01 00 32 00 00 01"), "B.type"))

    @patch("kemper_cmp.reader._session")
    def test_partial_is_not_empty_or_off(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["Rig", ReplyError("missing"), 256, ReplyError("text"), 1,
                             1, "Wah Wah", 7, *([0] * 5), "Rig"]
        result = read_effect_slots("In", "Out")
        self.assertFalse(result["complete"])
        slots = result["rig"]["effects"]
        self.assertEqual(slots["A"], {"type": None, "state": "unknown"})
        self.assertEqual(slots["B"], {"type": {"raw": 256, "display": None}, "state": "on"})
        self.assertEqual(slots["C"]["state"], "unknown")
        self.assertEqual(set(result["errors"]), {"A.type", "B.display", "C.enabled"})

    @patch("kemper_cmp.reader._session")
    def test_missing_or_changed(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["A", *([ReplyError("missing")] * 8), "A"]
        with self.assertRaisesRegex(RuntimeError, "No effect types"):
            read_effect_slots("In", "Out")
        query.side_effect = ["A", *([0] * 8), "B"]
        with self.assertRaisesRegex(RuntimeError, "changed"):
            read_effect_slots("In", "Out")

    @patch("kemper_cmp.reader._session")
    def test_reported_slots_with_synthetic_control_values(self, session):
        # IDs, labels and switches from a Player capture. Control values are synthetic.
        cases = [
            (49, "Compressor", 0, []),
            (132, "Analog Octaver", 0, []),
            (115, "Pure Booster", 0, []),
            (70, "Tube Bias Tremolo", 0, []),
            (98, "Studio Equalizer", 1, [42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 67, 68, 6]),
            (65, "Vintage Chorus", 1, [4, 20, 21]),
            (147, "Dual Delay", 1, [69, 80, 71, 72, 76, 77, 93, 96, 98, 99]),
            (178, "Natural Reverb", 1, [69, 93, 72, 68]),
        ]
        replies = ["Test"]
        expected = []
        for page, (type_id, label, switch, fields) in zip([50, 51, 52, 53, 56, 58, 60, 61], cases):
            replies.extend([type_id, label, switch])
            expected.extend([(page, 0), (page, 3)])
            for field in fields:
                replies.extend([8192, "<0.0>"])
                expected.append((page, field))
            if fields:
                replies.extend([type_id, switch])
                expected.extend([(page, 0), (page, 3)])
        query = session.return_value.__enter__.return_value
        query.side_effect = replies + ["Test"]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["effect-slots", "--parameters", "--input", "In",
                                   "--output", "Out"]), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["complete"])
        slots = result["rig"]["effects"]
        self.assertNotIn("parameters", slots["A"])
        self.assertIn("feedback_1", slots["DLY"]["parameters"])
        self.assertIn("decay_time", slots["REV"]["parameters"])
        frames = [call.args[0] for call in query.call_args_list if call.args]
        self.assertEqual([tuple(d[7:9]) for d in frames if d[5] == 0x41], expected)
        self.assertEqual({d[5] for d in frames}, {0x41, 0x7C})

    @patch("kemper_cmp.reader._session")
    def test_partial_and_changed_effects(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = [
            "Rig", 65, "Vintage Chorus", 1, 42, ReplyError("text"), 2, "2", 3, "3", 65, 1,
            65, "Vintage Chorus", 1, *([1, "1"] * 3), 147,
            132, "Analog Octaver", 1, *([0] * 5), "Rig",
        ]
        result = read_effect_slots("In", "Out", parameters=True)
        self.assertFalse(result["complete"])
        slots = result["rig"]["effects"]
        self.assertEqual(slots["A"]["parameters"]["mix"], {"raw": 42, "display": None})
        self.assertNotIn("parameters", slots["B"])
        self.assertEqual(slots["B"]["state"], "unknown")
        self.assertEqual(set(result["errors"]), {"A.mix", "B.parameters", "C.parameters"})
