import unittest

from kemper_cmp.effect_targets import effect_targets


class EffectTargetTests(unittest.TestCase):
    def test_custom_delay(self):
        controls = effect_targets("X", 147, {"mix": "16%", "feedback_1": "20%",
                                  "low_cut": "150 Hz", "high_cut": "4.5 kHz"})
        self.assertEqual(controls["mix"]["key"], "X.147.mix")
        self.assertEqual(controls["high_cut"]["off_raw"], 16383)

    def test_discrete_and_rate(self):
        self.assertTrue(effect_targets("A", 65, {"rate": "2"})["rate"]["chorus_rate"])
        self.assertEqual(effect_targets("DLY", 147, {"note_1": "4/16 (1/4)"})["note_1"]["enum_raw"], 4)
        self.assertEqual(effect_targets("DLY", 147, {"to_tempo": "Enabled"})["to_tempo"]["enum_raw"], 1)

    def test_reject_wrong_algorithm_or_unmapped_input(self):
        for params in ({"drive": "1"}, {"mix": 42}, {"note_1": "1/32"}, {"to_tempo": "maybe"}):
            with self.assertRaises(ValueError):
                effect_targets("DLY", 147, params)
        with self.assertRaises(ValueError):
            effect_targets("A", 132, {"mix": "20%"})
