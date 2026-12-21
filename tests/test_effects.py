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
