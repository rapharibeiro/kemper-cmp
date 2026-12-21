"""Synthetic amplifier protocol and CLI tests."""

import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kemper_cmp.__main__ import main
from kemper_cmp.reader import ReplyError, read_amp_snapshot
from kemper_cmp.sysex import parameter_request, parse_parameter


class AmpTests(unittest.TestCase):
    def test_read_and_render_requests(self):
        self.assertEqual(parameter_request("gain").hex(), "002033027f41000a04")
        self.assertEqual(parameter_request("bass", 8192).hex(), "002033027f7c000b044000")
        with self.assertRaises(ValueError):
            parameter_request("gain", 16384)

    def test_boundaries_and_wrong_address(self):
        prefix = bytes.fromhex("00 20 33 02 7f 01 00 0a 04")
        for value in (0, 127, 128, 8192, 16383):
            data = prefix + bytes(divmod(value, 128))
            self.assertEqual(parse_parameter(data, "gain"), value)
            self.assertIsNone(parse_parameter(data, "bass"))
        for tail in (b"", b"\0", b"\0\0\0", b"\x80\0"):
            with self.assertRaises(ValueError):
                parse_parameter(prefix + tail, "gain")

    def test_render_requires_matching_value_and_terminator(self):
        data = bytes.fromhex("00 20 33 00 00 3c 00 0b 04 40 00") + b"<0.0>\0"
        self.assertEqual(parse_parameter(data, "bass", 8192), "<0.0>")
        with self.assertRaisesRegex(ValueError, "requested 8191, received 8192"):
            parse_parameter(data, "bass", 8191)
        with self.assertRaises(ValueError):
            parse_parameter(data[:-1], "bass", 8192)

    def test_cli_full_exchange(self):
        mido = MagicMock()
        backend = mido.Backend.return_value
        backend.get_input_names.return_value = ["In"]
        backend.get_output_names.return_value = ["Out"]
        header = bytes.fromhex("00 20 33 00 00")
        name = header + bytes.fromhex("03 00 00 01") + b"Test\0"
        replies = [name]
        for address in ("0a04", "0b04", "0b05", "0b06", "0b07", "0a06", "0a07", "0a0a"):
            suffix = bytes.fromhex("00" + address + "0000")
            replies.extend([header + b"\x01" + suffix, header + b"\x3c" + suffix + b"0.0\0"])
        replies.append(name)
        port = backend.open_input.return_value.__enter__.return_value
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=d) for d in replies]
        out = io.StringIO()
        with patch.dict("sys.modules", {"mido": mido}), redirect_stdout(out):
            self.assertEqual(main(["amp-snapshot", "--input", "In", "--output", "Out"]), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["complete"])
        self.assertEqual(len(result["rig"]["amp"]), 8)
        self.assertEqual(result["rig"]["amp"]["gain"], {"raw": 0, "display": "0.0"})
        functions = [call.kwargs["data"][5] for call in mido.Message.call_args_list]
        self.assertEqual(functions, [0x43] + [0x41, 0x7c] * 8 + [0x43])

    @patch("kemper_cmp.reader._session")
    def test_partial(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["A", 127, ReplyError("display"), ReplyError("bass"),
                             *([42, "0.1"] * 6), "A"]
        result = read_amp_snapshot("In", "Out")
        self.assertFalse(result["complete"])
        self.assertEqual(result["rig"]["amp"]["gain"], {"raw": 127, "display": None})
        self.assertNotIn("bass", result["rig"]["amp"])
        self.assertEqual(set(result["errors"]), {"gain", "bass"})

    @patch("kemper_cmp.reader._session")
    def test_reject_changed_rig_and_missing_data(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = ["A", *([42, "0.1"] * 8), "B"]
        with self.assertRaisesRegex(RuntimeError, "changed"):
            read_amp_snapshot("In", "Out")
        query.side_effect = ["A", *([ReplyError("missing")] * 8), "A"]
        with self.assertRaisesRegex(RuntimeError, "No amp"):
            read_amp_snapshot("In", "Out")

    def test_extended_cli_regression(self):
        # Synthetic frames. All 18 raw/display pairs reproduce a reported Player capture.
        cases = [
            ("gain", "0a04", 11701, "7.1"),
            ("bass", "0b04", 8192, "<0.0>"),
            ("middle", "0b05", 10277, "+1.3"),
            ("treble", "0b06", 8220, "+0.0"),
            ("presence", "0b07", 8192, "<0.0>"),
            ("definition", "0a06", 9688, "5.9"),
            ("clarity", "0a07", 0, "0.0"),
            ("compressor", "0a0a", 0, "0.0"),
            ("power_sagging", "0a08", 0, "0.0"),
            ("pick", "0a09", 8192, "<0.0>"),
            ("tube_shape", "0a0b", 5376, "3.3"),
            ("tube_bias", "0a0c", 0, "0.0"),
            ("direct_mix", "0a0f", 0, "0.0"),
            ("clean_compensation", "0a05", 16383, "10.0"),
            ("amp_volume", "0a03", 10175, " 2.9 dB"),
            ("bright_cap_intensity", "0a15", 16383, "10.0"),
            ("eq_position", "0b08", 0, "Post"),
            ("amp_model", "0a00", 1, "Kemper Generic"),
        ]
        mido = MagicMock()
        backend = mido.Backend.return_value
        backend.get_input_names.return_value = ["In"]
        backend.get_output_names.return_value = ["Out"]
        header = bytes.fromhex("00 20 33 00 00")
        name = header + bytes.fromhex("03 00 00 01") + b"Test\0"
        replies = [name]
        expected = {}
        for key, address, raw, display in cases:
            suffix = bytes.fromhex("00" + address) + bytes(divmod(raw, 128))
            replies.append(header + b"\x01" + suffix)
            replies.append(header + b"\x3c" + suffix + display.encode() + b"\0")
            expected[key] = {"raw": raw, "display": display}
        replies.append(name)
        port = backend.open_input.return_value.__enter__.return_value
        port.poll.side_effect = [SimpleNamespace(type="sysex", data=d) for d in replies]
        out = io.StringIO()
        with patch.dict("sys.modules", {"mido": mido}), redirect_stdout(out):
            args = ["amp-snapshot", "--extended", "--input", "In", "--output", "Out"]
            self.assertEqual(main(args), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["complete"])
        self.assertEqual(result["rig"]["amp"], expected)
        sent = [call.kwargs["data"] for call in mido.Message.call_args_list]
        self.assertEqual([d[5] for d in sent], [0x43] + [0x41, 0x7c] * 18 + [0x43])
        self.assertEqual([d[7:9].hex() for d in sent[1:-1:2]], [c[1] for c in cases])

    @patch("kemper_cmp.reader._session")
    def test_unavailable_extended_values_preserve_base(self, session):
        query = session.return_value.__enter__.return_value
        query.side_effect = [
            "A", *([42, "0.1"] * 16), ReplyError("position"), 0, ReplyError("model"), "A"
        ]
        result = read_amp_snapshot("In", "Out", extended=True)
        self.assertFalse(result["complete"])
        self.assertEqual(result["rig"]["amp"]["gain"]["raw"], 42)
        self.assertEqual(result["rig"]["amp"]["amp_model"], {"raw": 0, "display": None})
        self.assertNotIn("eq_position", result["rig"]["amp"])
        self.assertEqual(set(result["errors"]), {"eq_position", "amp_model"})
