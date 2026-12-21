import unittest

from kemper_cmp.catalog import get_effect_schema, list_available_effects


class CatalogTests(unittest.TestCase):
    def test_documented_types(self):
        data = list_available_effects()
        self.assertEqual(data["count"], 88)
        self.assertNotIn(0, [e["id"] for e in data["effects"]])
        self.assertEqual(list_available_effects("BIAS tremolo")["effects"][0]["id"], 70)
        self.assertEqual(list_available_effects("dual delay")["effects"][0]["id"], 147)
        self.assertEqual(list_available_effects("unlisted")["count"], 0)

    def test_schema(self):
        for invalid in (0, 255, True, -1):
            with self.assertRaises(ValueError):
                get_effect_schema(invalid)
        self.assertTrue(get_effect_schema(65)["observed_on_player"])
        self.assertEqual(get_effect_schema(65)["read_controls"]["rate"], 20)
        self.assertFalse(get_effect_schema(32)["observed_on_player"])
