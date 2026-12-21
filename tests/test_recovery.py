import tempfile
import unittest
from pathlib import Path

from kemper_cmp.recovery import Journal, reverse_changes


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "local.sqlite3"
        self.journal = Journal(self.path)
        self.data = {"rig": "Demo", "changes": {
            "gain": {"before": 1, "after": 2}, "middle": {"before": 3, "after": 4}}}

    def test_restart_and_single_outstanding_record(self):
        uid = self.journal.begin(self.data)
        reopened = Journal(self.path)
        self.assertEqual(reopened.active()["record"], self.data)
        with self.assertRaises(RuntimeError):
            reopened.begin(self.data)
        reopened.mark(uid, "uncertain")
        self.assertEqual(self.journal.active()["status"], "uncertain")
        reopened.mark(uid, "restored")
        self.assertIsNone(self.journal.active())
        self.assertNotEqual(uid, self.journal.begin(self.data))
        with self.assertRaises(RuntimeError):
            reopened.mark(uid, "rolled_back")

    def test_partial_and_conflict(self):
        self.assertEqual(reverse_changes(self.data, {"gain": 2, "middle": 3}),
                         {"gain": {"before": 2, "after": 1}})
        with self.assertRaises(RuntimeError):
            reverse_changes(self.data, {"gain": 2, "middle": 7})
        self.assertEqual(list(reverse_changes(self.data, {"gain": 2, "middle": 4})),
                         ["middle", "gain"])

    def test_refuse_empty(self):
        with self.assertRaises(ValueError):
            self.journal.begin({})
