import unittest
from types import SimpleNamespace
from unittest.mock import patch

from kemper_cmp.preview import preview
from kemper_cmp.reader import ReplyError


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(simulate=False, input="In", output="Out", timeout=1)
        self.session = self.enterContext(patch("kemper_cmp.preview._session"))
        self.query = self.session.return_value.__enter__.return_value
        self.query.return_value = "Test"
        self.read = self.enterContext(patch("kemper_cmp.preview._numeric"))
        self.render = self.enterContext(patch("kemper_cmp.preview._display"))

    def test_full_diff(self):
        values = {"MOD.type": 65, "MOD.enabled": 1, "DLY.type": 147, "DLY.enabled": 1,
                  "gain": 11701, "high_cut": 16383, "DLY.147.mix": 4813}
        self.read.side_effect = lambda q, key: values[key]
        def render(q, key, v):
            if key == "high_cut":
                return "Off" if v == 16383 else f"{v} Hz"
            if key == "gain":
                return f"{v/1638.3:.1f}"
            return f"{v/81.92:.1f}%"
        self.render.side_effect = render
        result = preview({"amp": {"gain": "5.5"}, "cabinet": {"high_cut": "7.5 kHz"},
                          "effects": {"MOD": {"state": "off"},
                                      "DLY": {"parameters": {"mix": "16%"}}}}, self.args)
        self.session.assert_called_once_with("In", "Out", 1)
        self.assertTrue(result["complete"])
        self.assertEqual(result["slots"]["MOD"]["action"], "bypass")
        self.assertEqual(result["parameters"]["amp.gain"]["before"]["display"], "7.1")
        self.assertEqual(result["parameters"]["cabinet.high_cut"]["after"]["raw"], 7500)
        self.assertEqual(result["parameters"]["effects.DLY.mix"]["after"]["display"], "16.0%")
        self.assertNotIn("preview_id", result)

    def test_no_render_against_wrong_algorithm(self):
        self.read.side_effect = [115, 0, 115, 0]
        result = preview({"effects": {"C": {"effect_id": 32, "replace_id": 115,
                          "parameters": {"drive": "1.0"}}}}, self.args)
        self.assertFalse(result["complete"])
        self.assertTrue(result["slots"]["C"]["loses_previous_settings"])
        self.render.assert_not_called()

    def test_reject_rig_or_slot_change(self):
        self.read.side_effect = [65, 1, 65, 0]
        with self.assertRaises(RuntimeError):
            preview({"effects": {"MOD": {"state": "off"}}}, self.args)
        self.query.side_effect = ["Test", "Other"]
        self.read.side_effect = [65, 1, 65, 1]
        with self.assertRaises(RuntimeError):
            preview({"effects": {"MOD": {"state": "off"}}}, self.args)

    def test_partial_and_noop(self):
        self.read.side_effect = [ReplyError("timeout"), 8192]
        self.render.return_value = "<0.0>"
        result = preview({"amp": {"gain": "5", "bass": "0"}}, self.args)
        self.assertFalse(result["complete"])
        self.assertFalse(result["parameters"]["amp.bass"]["changed"])
        self.assertIn("amp.gain", result["errors"])

    def test_simulated_requests_never_open_midi(self):
        self.args.simulate = True
        data = preview({"effects": {"C": {"effect_id": 32, "state": "on"}}}, self.args)
        self.assertEqual(data["source"], "simulation")
        self.assertEqual(data["slots"]["C"]["action"], "load")
        self.session.assert_not_called()
