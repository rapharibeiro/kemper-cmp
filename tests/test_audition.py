"""No physical ports or approval dialogs are used by this suite."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from kemper_cmp.audition import Audition
from kemper_cmp.designer import demo_rig, design
from kemper_cmp.reader import _session


class AuditionTests(unittest.TestCase):
    def setUp(self):
        self.edit = Audition(SimpleNamespace(input="In", output="Out", timeout=1))
        self.plan = design(demo_rig(), "blues_lead")
        self.token = self.edit.stage(self.plan)
        self.values = {"C.type": 0, "C.enabled": 0}
        self.send = MagicMock(side_effect=self.values.__setitem__)
        session = self.enterContext(patch("kemper_cmp.audition._session"))
        session.return_value.__enter__.return_value = (lambda: "Demo Blues", self.send)
        self.enterContext(patch("kemper_cmp.audition._numeric",
                                side_effect=lambda query, key: self.values[key]))
        self.approve = self.enterContext(patch("kemper_cmp.audition.approve", return_value=True))

    def test_load_verify_and_remove(self):
        self.assertEqual(self.edit.apply(self.token)["status"], "applied")
        self.assertEqual(self.values["C.type"], 32)
        self.assertEqual(self.values["C.32.drive"], 3000)
        self.assertEqual(self.values["C.enabled"], 1)
        self.assertEqual(self.edit.restore()["status"], "restored")
        self.assertEqual(self.values["C.type"], 0)
        self.assertEqual(self.approve.call_count, 2)

    def test_existing_bypassed_drive(self):
        self.values.update({"C.type": 32, "C.32.drive": 12, "C.32.tone": 42})
        initial = self.values.copy()
        rig = demo_rig()
        rig["effects"]["C"] = {"type": {"raw": 32}, "state": "off"}
        self.edit.apply(self.edit.stage(design(rig, "blues_lead")))
        self.edit.restore()
        self.assertEqual(self.values, initial)

    def test_cancel_and_replay(self):
        self.approve.return_value = False
        self.assertEqual(self.edit.apply(self.token)["status"], "cancelled")
        with self.assertRaises(RuntimeError):
            self.edit.apply(self.token)
        self.send.assert_not_called()

    def test_changed_slot_after_approval(self):
        self.approve.side_effect = lambda *args: self.values.update({"C.type": 49}) or True
        with self.assertRaises(RuntimeError):
            self.edit.apply(self.token)
        self.send.assert_not_called()

    def test_stale_undo_refused(self):
        self.edit.apply(self.token)
        self.values["C.32.drive"] = 400
        self.send.reset_mock()
        with self.assertRaises(RuntimeError):
            self.edit.restore()
        self.send.assert_not_called()

    def test_partial_failure_recovers(self):
        def fail_drive(key, value):
            if key == "C.32.drive":
                raise RuntimeError("Failed")
            self.values[key] = value
        self.send.side_effect = fail_drive
        with self.assertRaisesRegex(RuntimeError, "restored"):
            self.edit.apply(self.token)
        self.assertEqual(self.values["C.type"], 0)

    def test_expired(self):
        with patch("kemper_cmp.audition.time.monotonic", return_value=float("inf")):
            with self.assertRaises(RuntimeError):
                self.edit.apply(self.token)
        self.send.assert_not_called()

    def test_wire_format_with_fake_backend(self):
        mido = MagicMock()
        backend = mido.Backend.return_value
        backend.get_input_names.return_value = ["In"]
        backend.get_output_names.return_value = ["Out"]
        with patch.dict("sys.modules", {"mido": mido}):
            with _session("In", "Out", 1, audition=True) as (_, change):
                change("C.32.drive", 3000)
        mido.Message.assert_called_once_with("sysex", data=bytes.fromhex("00 20 33 02 7f 01 00 34 10 17 38"))
