"""Offline integration tests for a single-session snapshot."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from kemper_cmp.__main__ import main
from kemper_cmp.reader import ReplyError, read_rig_snapshot


@patch("kemper_cmp.reader._session")
class SnapshotTests(unittest.TestCase):
    def test_reported_chain(self, session):
        # Reproduce slot types and Rate. Other readings are synthetic.
        data = ["Test", *([42, "0.1"] * 18), "Test", *([1, "1"] * 8), "Test"]
        for effect, count in [(49, 0), (132, 0), (115, 0), (70, 0),
                              (98, 13), (65, 3), (147, 10), (178, 4)]:
            data.extend([effect, "Label", int(count > 0)])
            if count:
                if effect == 65:
                    data.extend([7117, " 43%", 3200, "2.0", 16383, "10.0"])
                else:
                    data.extend([42, "0.1"] * count)
                data.extend([effect, 1])
        query = session.return_value.__enter__.return_value
        query.side_effect = data + ["Test"]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["rig-snapshot", "--input", "In", "--output", "Out"]), 0)
        session.assert_called_once_with("In", "Out", 2.0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["source"], "midi")
        self.assertTrue(result["complete"])
        self.assertEqual(result["errors"], {})
        rig = result["rig"]
        self.assertEqual((len(rig["amp"]), len(rig["cabinet"]), len(rig["effects"])), (18, 8, 8))
        self.assertEqual(sum(len(s.get("parameters", {})) for s in rig["effects"].values()), 30)
        rate = rig["effects"]["MOD"]["parameters"]["rate"]
        self.assertEqual(rate, {"raw": 3200, "display": "2.0"})
        frames = [call.args[0] for call in query.call_args_list if call.args]
        self.assertEqual({frame[5] for frame in frames}, {0x41, 0x7C})
        self.assertIn(bytes.fromhex("00 20 33 02 7F 7C 00 3A 14 00 19"), frames)

    def test_partial_sections(self, session):
        query = session.return_value.__enter__.return_value
        missing = ReplyError("timeout")
        query.side_effect = ["A", *([missing] * 18), "A", 1, missing,
                             *([0, "0"] * 7), "A", missing, *([0] * 7), "A"]
        result = read_rig_snapshot("In", "Out")
        self.assertFalse(result["complete"])
        self.assertEqual(result["rig"]["amp"], {})
        self.assertEqual(result["rig"]["cabinet"]["enabled"], {"raw": 1, "display": None})
        for key in ("amp.gain", "cabinet.enabled", "effects.A.type"):
            self.assertEqual(result["errors"][key], "timeout")

    def test_reject_changed_name_at_each_boundary(self, session):
        query = session.return_value.__enter__.return_value
        replies = ["A", *([0, "0"] * 18), "A", *([0, "0"] * 8), "A", *([0] * 8), "A"]
        for boundary in (37, 54, 63):
            query.side_effect = replies[:boundary] + ["B"]
            with self.assertRaisesRegex(RuntimeError, "Rig name changed"):
                read_rig_snapshot("In", "Out")

    def test_all_missing(self, session):
        missing = ReplyError("timeout")
        session.return_value.__enter__.return_value.side_effect = [
            "A", *([missing] * 18), "A", *([missing] * 8), "A", *([missing] * 8), "A"
        ]
        with self.assertRaisesRegex(RuntimeError, "No rig parameters"):
            read_rig_snapshot("In", "Out")
