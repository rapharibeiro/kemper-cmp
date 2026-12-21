import unittest
from kemper_cmp.slot_plan import slot_plan


class SlotPlanTests(unittest.TestCase):
    def test_chorus_bypass_and_enable(self):
        for old, new, action in (("on", "off", "bypass"), ("off", "on", "enable")):
            plan = slot_plan("MOD", {"type": {"raw": 65}, "state": old}, {"state": new})
            self.assertEqual(plan["action"], action)
            self.assertEqual(plan["after"]["id"], 65)

    def test_bypassed_is_occupied(self):
        old = {"type": {"raw": 115}, "state": "off"}
        for request in ({"effect_id": 32}, {"effect_id": 32, "replace_id": 49},
                        {"effect_id": 999}, {"state": "empty"}, {"write": True}):
            with self.assertRaises(ValueError):
                slot_plan("C", old, request)
        plan = slot_plan("C", old, {"effect_id": 32, "replace_id": 115})
        self.assertTrue(plan["loses_previous_settings"])
        self.assertEqual(plan["after"]["state"], "off")

    def test_empty_and_unknown(self):
        plan = slot_plan("A", {"type": {"raw": 0}, "state": "empty"}, {"effect_id": 33})
        self.assertEqual(plan["action"], "load")
        with self.assertRaises(ValueError):
            slot_plan("A", {"state": "unknown"}, {"effect_id": 33})
