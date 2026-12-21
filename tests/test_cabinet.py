"""Synthetic frames using reported Player values for the full exchange."""

import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kemper_cmp.__main__ import main
from kemper_cmp.reader import ReplyError, read_cabinet_snapshot
from kemper_cmp.sysex import parse_parameter


class CabinetTests(unittest.TestCase):
    def test_cli_exchange(self):
        cases = [
            ("enabled", 2, 1, "1"),
            ("high_shift", 4, 8192, "<0.0>"),
            ("low_shift", 5, 8192, "<0.0>"),
            ("character", 6, 8192, "<0.0>"),
            ("pure_cabinet", 7, 0, "0.0"),
            ("kone_imprint", 8, 127, "Use Global Imprint"),
            ("low_cut", 9, 0, "Off"),
            ("high_cut", 10, 16383, "Off"),
        ]
        mido = MagicMock()
        backend = mido.Backend.return_value
        backend.get_input_names.return_value = ["In"]
        backend.get_output_names.return_value = ["Out"]
        header = bytes.fromhex("00 20 33 00 00")
        name = header + bytes.fromhex("03 00 00 01") + b"Test\0"
        replies = [name]
        expected = {}
        for key, controller, raw, display in cases:
            suffix = bytes([0, 12, controller, *divmod(raw, 128)])
            replies.append(header + b"\x01" + suffix)
            replies.append(header + b"\x3c" + suffix + display.encode() + b"\0")
            expected[key] = {"raw": raw, "display": display}
        replies.append(name)
        port = backend.open_input.return_value.__enter__.return_value
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=d) for d in replies]
        out = io.StringIO()
        with patch.dict("sys.modules", {"mido": mido}), redirect_stdout(out):
            self.assertEqual(main(["cabinet-snapshot", "--input", "In", "--output", "Out"]), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["complete"])
        self.assertEqual(result["rig"], {"name": "Test", "cabinet": expected})
        sent = [call.kwargs["data"] for call in mido.Message.call_args_list]
        self.assertEqual([d[5] for d in sent], [0x43] + [0x41, 0x7C] * 8 + [0x43])
        self.assertEqual([d[7:9] for d in sent[1:-1:2]], [bytes([12, c[1]]) for c in cases])

    def test_ignore_gain_at_same_controller(self):
        gain = bytes.fromhex("00 20 33 00 00 01 00 0a 04 40 00")
        self.assertIsNone(parse_parameter(gain, "high_shift"))

    @patch("kemper_cmp.reader._session")
    def test_partial_imprint(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["A", *([0, "0"] * 5), 127, ReplyError("missing"),
                             0, "Off", 16383, "Off", "A"]
        result = read_cabinet_snapshot("In", "Out")
        self.assertFalse(result["complete"])
        self.assertEqual(result["errors"], {"kone_imprint": "missing"})
        self.assertEqual(result["rig"]["cabinet"]["kone_imprint"], {"raw": 127, "display": None})

    @patch("kemper_cmp.reader._session")
    def test_reject_missing_cabinet_and_rig_change(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["A", *([ReplyError("timeout")] * 8), "A"]
        with self.assertRaisesRegex(RuntimeError, "No cabinet values"):
            read_cabinet_snapshot("In", "Out")
        query.side_effect = ["A", *([0, "Off"] * 8), "B"]
        with self.assertRaisesRegex(RuntimeError, "changed"):
            read_cabinet_snapshot("In", "Out")
