"""Player-reported labels and a synthetic lower-ramp formatter."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kemper_cmp.conversion import quantity, resolve
from kemper_cmp.effect_targets import effect_targets
from kemper_cmp.preview import preview

CENTER = "100.0 / 100.0%"


def ramp(value):
    if value > 8191:
        raise AssertionError("Probed the dry attenuation range")
    return CENTER if value == 8191 else f"{value / 81.92:.1f}%"


class AmbienceTests(unittest.TestCase):
    def test_reported_targets(self):
        for target in ("16%", "10%", "0%", "100%"):
            render = Mock(side_effect=ramp)
            result = resolve(target, render, ambience_mix=True)
            self.assertTrue(result["exact"])
            self.assertEqual(result["display"], ramp(result["raw"]))
            self.assertLessEqual(render.call_count, 15)
            if target == "100%":
                self.assertEqual(result["display"], CENTER)

    def test_no_generic_ratio_coercion(self):
        for label in (CENTER, "3/16 (1/8 dot)", "100 / 80%"):
            with self.assertRaises(ValueError):
                quantity(label)
        for target in ("-1%", "101%", "10 dB", "10", CENTER):
            with self.assertRaises(ValueError):
                resolve(target, ramp, ambience_mix=True)
        with self.assertRaises(ValueError):
            resolve("16%", lambda _: "80 / 100%", ambience_mix=True)
        self.assertNotIn("ambience_mix", effect_targets("DLY", 65, {"mix": "43%"})["mix"])
        self.assertTrue(effect_targets("A", 147, {"mix": "16%"})["mix"]["ambience_mix"])

    @patch("kemper_cmp.preview._session")
    @patch("kemper_cmp.preview._numeric")
    @patch("kemper_cmp.preview._display")
    def test_read_only_comparison(self, render, numeric, session):
        session.return_value.__enter__.return_value.return_value = "Test"
        readings = {"DLY.type": 147, "DLY.enabled": 1, "REV.type": 178, "REV.enabled": 1,
                    "DLY.147.mix": 4813, "REV.178.mix": 1428}
        numeric.side_effect = lambda q, k: readings[k]
        args = SimpleNamespace(simulate=False, input="In", output="Out", timeout=1)
        changes = {"effects": {"DLY": {"parameters": {"mix": "16%"}},
                               "REV": {"parameters": {"mix": "10%"}}}}
        for current, label in ((4813, "58.7%"), (8191, CENTER), (12288, "50.0 / 100.0%")):
            readings["DLY.147.mix"] = current
            def display(q, k, value):
                if value == readings[k]:
                    return label if k == "DLY.147.mix" else "17.4%"
                return ramp(value)
            render.side_effect = display
            result = preview(changes, args)
            self.assertTrue(result["complete"])
            self.assertFalse(result["stored"])
            self.assertEqual(result["errors"], {})
            params = result["parameters"]
            self.assertEqual(params["effects.DLY.mix"]["before"]["display"], label)
            self.assertEqual(params["effects.DLY.mix"]["after"]["display"], "16.0%")
            self.assertEqual(params["effects.REV.mix"]["after"]["display"], "10.0%")
