import unittest
from unittest.mock import Mock, patch

from kemper_cmp.verification import compare, require_match


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.record = {"rig": "Test", "types": {"MOD": 65}, "guards": {"MOD.enabled": 1},
                       "changes": {"gain": {"before": 500, "after": 400}}}
        self.query = Mock(return_value="Test")
        self.read = self.enterContext(patch("kemper_cmp.verification._numeric"))

    def test_full_pass(self):
        self.read.side_effect = [65, 1, 400, 65]
        result = require_match(self.query, self.record, "after")
        self.assertEqual(result["checked"], 2)
        self.assertTrue(result["verified"])

    def test_initial_state_and_drift(self):
        self.read.side_effect = [65, 0, 399, 65, 65, 1, 500, 65]
        result = compare(self.query, self.record, "after")
        self.assertEqual(set(result["mismatches"]), {"gain", "MOD.enabled"})
        self.assertTrue(require_match(self.query, self.record, "before")["verified"])

    def test_identity(self):
        self.read.side_effect = [65, 1, 400, 32]
        with self.assertRaises(RuntimeError):
            compare(self.query, self.record, "after")
        self.query.return_value = "Different"
        with self.assertRaises(RuntimeError):
            compare(self.query, self.record, "before")
