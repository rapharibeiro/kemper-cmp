import unittest

from kemper_cmp.designer import LEVELS, VOICES, demo_rig, design
from kemper_cmp.sysex import EFFECT_CONTROLS


class DesignerTests(unittest.TestCase):
    def test_all_presets_are_bounded_and_mapped(self):
        for goal in VOICES:
            for level in LEVELS:
                plan = design(demo_rig(), goal, level)
                for field, value in plan["target_raw"].items():
                    self.assertIn(field, EFFECT_CONTROLS[plan["type_id"]])
                    self.assertTrue(0 <= value <= 16383)

    def test_preserve_bypassed_modules(self):
        rig = demo_rig()
        for slot in "ABCD":
            rig["effects"][slot] = {"state": "off", "type": {"raw": 49}}
        with self.assertRaises(ValueError):
            design(rig, "blues_lead")
        self.assertEqual(design(rig, "clean_sustain")["action"], "adjust")

    def test_prefer_matching_slot_even_if_another_is_empty(self):
        rig = demo_rig()
        rig["effects"]["X"] = {"state": "on", "type": {"raw": 65}}
        self.assertEqual(design(rig, "wide_chorus")["slot"], "X")
        with self.assertRaises(ValueError):
            design(rig, "room", slot="A")
        with self.assertRaises(ValueError):
            design(rig, "unlisted")
        with self.assertRaises(ValueError):
            design(rig, "room", "loud")
