"""Synthetic messages only. No device access or recorded Player traffic."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kemper_cmp.__main__ import main
from kemper_cmp.reader import read_rig_name
from kemper_cmp.sysex import RIG_NAME_REQUEST, parse_rig_name

PREFIX = bytes.fromhex("00 20 33 02 7F 03 00 00 01")


def reply(value):
    return SimpleNamespace(type="sysex", data=tuple(PREFIX + value))


class ProtocolTests(unittest.TestCase):
    def test_documented_frames(self):
        frame = b"\xf0" + RIG_NAME_REQUEST + b"\xf7"
        self.assertEqual(frame.hex(), "f0002033027f43000001f7")
        self.assertEqual(parse_rig_name(PREFIX + b"Hello\0"), "Hello")

    def test_observed_return_header(self):
        prefix = bytes.fromhex("00 20 33 00 00 03 00 00 01")
        self.assertEqual(parse_rig_name(prefix + b"Lead\0"), "Lead")
        self.assertIsNone(parse_rig_name(prefix[:-1] + b"\x02Other\0"))

    def test_wrong_header_function_instance_or_address_is_ignored(self):
        for index in range(len(PREFIX)):
            data = bytearray(PREFIX + b"Other\0")
            data[index] ^= 1
            self.assertIsNone(parse_rig_name(bytes(data)))
        self.assertIsNone(parse_rig_name(PREFIX[:-1]))
        self.assertIsNone(parse_rig_name(RIG_NAME_REQUEST))

    def test_invalid_values(self):
        for data in (b"", b"\0", b"Lead", b"a\0b\0", b"\x1b\0", b"\x7f\0", b"\xff\0"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_rig_name(PREFIX + data)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.mido = MagicMock()
        self.enterContext(patch.dict("sys.modules", {"mido": self.mido}))
        self.backend = self.mido.Backend.return_value
        self.backend.get_input_names.return_value = ["In"]
        self.backend.get_output_names.return_value = ["Out"]
        self.incoming = self.backend.open_input.return_value.__enter__.return_value
        self.output = self.backend.open_output.return_value.__enter__.return_value

    def run_cli(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["rig-name", "--input", "In", "--output", "Out"])
        return code, out.getvalue(), err.getvalue()

    def test_mixed_traffic_and_single_read(self):
        self.incoming.poll.side_effect = [
            None, SimpleNamespace(type="clock"), reply(b"bad"), reply(b" Clean 2 \0")
        ]
        code, out, err = self.run_cli()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {"source": "midi", "rig": {"name": " Clean 2 "}})
        self.mido.Message.assert_called_once_with("sysex", data=RIG_NAME_REQUEST)
        self.backend.open_output.assert_called_once_with("Out", autoreset=False)
        self.backend.open_input.assert_called_once_with("In")
        self.output.send.assert_called_once_with(self.mido.Message.return_value)

    def test_invalid_timeouts_do_not_open_ports(self):
        for t in [0, -1, 31, float("nan"), float("inf")]:
            with self.assertRaisesRegex(RuntimeError, "Timeout"):
                read_rig_name("In", "Out", t)
        self.mido.Backend.assert_not_called()

    def test_wrong_or_ambiguous_port(self):
        for names in [[], ["Other"], ["Out", "Out"]]:
            self.backend.get_output_names.return_value = names
            with self.assertRaisesRegex(RuntimeError, "unique"):
                read_rig_name("In", "Out")
        self.backend.open_input.assert_not_called()
        self.backend.open_output.assert_not_called()

    def test_busy_input_closes_output_without_sending(self):
        self.backend.open_input.side_effect = OSError("busy")
        code, out, err = self.run_cli()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("busy", err)
        self.output.send.assert_not_called()
        self.backend.open_output.return_value.__exit__.assert_called_once()

    def test_deadline_even_with_continuous_traffic(self):
        for message, error in [(SimpleNamespace(type="clock"), "Timed out"),
                               (reply(b"bad"), "Invalid rig name reply")]:
            self.incoming.poll.return_value = message
            with patch("kemper_cmp.reader.time.monotonic", side_effect=[0, 1, 2]):
                code, out, err = self.run_cli()
            self.assertEqual((code, out), (1, ""))
            self.assertIn(error, err)
        self.assertEqual(self.backend.open_input.return_value.__exit__.call_count, 2)
        self.assertEqual(self.backend.open_output.return_value.__exit__.call_count, 2)

    def test_timeout_reports_headers_without_rig_data(self):
        self.incoming.poll.return_value = SimpleNamespace(
            type="sysex", data=bytes.fromhex("00 20 33 02 01 03 00 00 01") + b"Private\0"
        )
        with patch("kemper_cmp.reader.time.monotonic", side_effect=[0, 1, 2]):
            code, out, err = self.run_cli()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("00 20 33 02 01 03", err)
        self.assertNotIn("50 72", err)

    def test_no_sysex_received(self):
        self.incoming.poll.return_value = None
        with patch("kemper_cmp.reader.time.monotonic", side_effect=[0, 1, 2]):
            self.assertIn("Received 0 SysEx", self.run_cli()[2])

    def test_missing_dependency_never_simulates(self):
        with patch.dict("sys.modules", {"mido": None}):
            code, out, err = self.run_cli()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--extra midi", err)
