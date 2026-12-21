import unittest
from unittest.mock import Mock

from kemper_cmp.conversion import quantity, resolve


class ConversionTests(unittest.TestCase):
    def test_equivalent_units(self):
        self.assertEqual(quantity("7.5 kHz"), quantity(" 7500 Hz"))
        self.assertEqual(quantity("0.3 s"), quantity("300 ms"))
        self.assertEqual(quantity("<0.0>"), quantity("+0.0"))
        self.assertEqual(quantity(" 2.9 dB"), quantity("+2.90 db"))

    def test_device_search(self):
        render = Mock(side_effect=lambda v: f"{v * 2} Hz")
        self.assertEqual(resolve("7.5 kHz", render)["raw"], 3750)
        self.assertLessEqual(render.call_count, 15)
        self.assertFalse(resolve("999 Hz", render)["exact"])
        self.assertEqual(resolve("16%", lambda v: f"{v/82:.1f}%")["display"], "16.0%")

    def test_endpoints_and_off(self):
        render = lambda v: "Off" if not v else f"{v} Hz"
        self.assertEqual(resolve("Off", render, off_raw=0)["raw"], 0)
        self.assertEqual(resolve("1 Hz", render, off_raw=0)["raw"], 1)
        self.assertEqual(resolve("16383 Hz", render, off_raw=0)["raw"], 16383)
        with self.assertRaises(ValueError):
            resolve("Off", render, off_raw=16383)

    def test_rate_and_rejections(self):
        self.assertEqual(resolve("2.0", lambda v: f"{v * 10/127:.1f}", chorus_rate=True)["raw"], 3200)
        for bad in ("NaN", "999999 Hz", "-1 Hz", "2 dB", "16%", 1, "Off"):
            with self.assertRaises(ValueError):
                resolve(bad, lambda v: f"{v} Hz")
