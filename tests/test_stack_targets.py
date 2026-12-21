import unittest
from kemper_cmp.stack_targets import stack_targets


class StackTests(unittest.TestCase):
    def test_amp(self):
        specs = stack_targets("amp", {"gain": "5.5", "eq_position": "Post", "presence": "-0.7"})
        self.assertEqual(specs["eq_position"]["enum_raw"], 0)
        self.assertEqual(specs["gain"]["target"], "5.5")

    def test_cabinet(self):
        specs = stack_targets("cabinet", {"low_cut": "80 Hz", "high_cut": "7.5 kHz", "enabled": "On"})
        self.assertEqual(specs["high_cut"]["off_raw"], 16383)
        self.assertEqual(specs["enabled"]["enum_raw"], 1)

    def test_reject_unverified_selection(self):
        for key in ("kone_imprint", "amp_model", "gain", "enabled"):
            with self.assertRaises(ValueError):
                stack_targets("cabinet", {key: "bad"})
