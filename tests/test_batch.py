import tempfile
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from kemper_cmp.batch import Batch
from kemper_cmp.recovery import Journal


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Journal(tmp.name + "/test.db")
        self.args = SimpleNamespace(input="In", output="Out", timeout=1)
        self.batch = Batch(self.args, self.db)
        self.values = {"gain": 100, "MOD.type": 65, "MOD.enabled": 1}
        self.sent = []
        self.failure = None
        self.preview = dict(source="midi", complete=True, errors={}, approximate=[], rig="Test",
                            parameters={"amp.gain": dict(changed=True,
                                        before=dict(raw=100, display="0.1"),
                                        after=dict(raw=500, display="0.3"))},
                            slots={"MOD": dict(before=dict(id=65, state="on"),
                                               after=dict(id=65, state="off"))})
        self.token = self.batch.stage(self.preview, False)
        for name, replacement in (("_session", self.session), ("confirm", lambda *a, **k: True)):
            mock = patch("kemper_cmp.batch." + name, replacement)
            mock.start()
            self.addCleanup(mock.stop)

    @contextmanager
    def session(self, *ports, audition=False):
        def query(payload=None, parser=None, label=None):
            if payload is None:
                return "Test"
            self.assertEqual(payload[5], 0x41)
            return parser(payload[:5] + bytes([1]) + payload[6:] + bytes(divmod(self.values[label], 128)))

        def send(key, value):
            self.assertIn(key, self.db.active()["record"]["attempted"])
            self.sent.append((key, value))
            self.values[key] = value
            if self.failure:
                self.failure(key)

        yield (query, send) if audition else query

    def test_verify_and_reverse_after_restart(self):
        response = self.batch.apply(self.token)
        self.assertEqual(response["status"], "applied")
        uid = response["backup_id"]
        other = Batch(self.args, Journal(self.db.path))
        with self.assertRaises(RuntimeError):
            other.stage(self.preview, False)
        self.assertTrue(other.verify(uid)["verified"])
        self.assertEqual(other.restore(uid)["status"], "restored")
        self.assertEqual(self.sent, [("gain", 500), ("MOD.enabled", 0), ("MOD.enabled", 1), ("gain", 100)])
        self.assertIsNone(self.db.active())

    def test_cancel_consumes_token(self):
        with patch("kemper_cmp.batch.confirm", return_value=False):
            self.assertEqual(self.batch.apply(self.token)["status"], "cancelled")
        with self.assertRaises(RuntimeError):
            self.batch.apply(self.token)
        self.assertFalse(self.sent)

    def test_stale_preview(self):
        self.values["gain"] = 200
        with self.assertRaises(RuntimeError):
            self.batch.apply(self.token)
        self.assertFalse(self.sent)
        self.assertIsNone(self.db.active())

    def test_lost_reply_after_send(self):
        def fail(key):
            if key == "MOD.enabled":
                self.failure = None
                raise TimeoutError("Lost reply")
        self.failure = fail
        self.assertEqual(self.batch.apply(self.token)["status"], "rolled_back")
        self.assertEqual(self.values["gain"], 100)
        self.assertEqual(self.values["MOD.enabled"], 1)
        self.assertIsNone(self.db.active())

    def test_never_revert_unsent_switch(self):
        def drift(key):
            self.values["MOD.enabled"] = 0
        self.failure = drift
        with self.assertRaisesRegex(RuntimeError, "unsent"):
            self.batch.apply(self.token)
        self.assertEqual(self.sent, [("gain", 500)])
        self.assertEqual(self.db.active()["status"], "uncertain")

    def test_external_edit_blocks_restore(self):
        uid = self.batch.apply(self.token)["backup_id"]
        self.values["gain"] = 200
        self.assertFalse(self.batch.verify(uid)["verified"])
        with self.assertRaises(RuntimeError):
            self.batch.restore(uid)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.db.active()["status"], "uncertain")
