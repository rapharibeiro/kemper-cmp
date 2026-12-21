import unittest
from unittest.mock import Mock, patch

from kemper_cmp.controlled import Pending, execute, prepare


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.result = {"source": "midi", "complete": True, "errors": {}, "approximate": [],
                       "rig": "Test", "parameters": {"amp.gain": {"changed": True,
                       "before": {"raw": 100, "display": "0.1"},
                       "after": {"raw": 500, "display": "0.3"}}},
                       "slots": {"MOD": {"before": {"id": 65, "state": "on"},
                                          "after": {"id": 65, "state": "off"}}}}
        self.record = prepare(self.result, ("In", "Out"))

    def test_preview_policy(self):
        for update in ({"complete": False}, {"source": "simulation"}, {"approximate": ["amp.gain"]}):
            with self.assertRaises(ValueError):
                prepare(self.result | update, ())
        self.result["slots"]["MOD"]["after"]["id"] = 32
        with self.assertRaises(ValueError):
            prepare(self.result, ())

    def test_replay_and_expiry(self):
        pending = Pending()
        token = pending.stage(self.record)
        self.assertEqual(pending.consume(token), self.record)
        with self.assertRaises(RuntimeError):
            pending.consume(token)
        token = pending.stage(self.record)
        with patch("kemper_cmp.controlled.time.monotonic", return_value=float("inf")):
            with self.assertRaises(RuntimeError):
                pending.consume(token)

    @patch("kemper_cmp.controlled._numeric")
    def test_readback_and_stale_state(self, read):
        state = {"gain": 100, "MOD.type": 65, "MOD.enabled": 1}
        read.side_effect = lambda q, key: state[key]
        send = Mock(side_effect=state.__setitem__)
        execute(lambda: "Test", send, self.record, self.record["changes"])
        self.assertEqual((state["gain"], state["MOD.enabled"]), (500, 0))
        send.reset_mock()
        with self.assertRaises(RuntimeError):
            execute(lambda: "Test", send, self.record, self.record["changes"])
        send.assert_not_called()

    def test_no_type_write(self):
        self.record["changes"]["MOD.type"] = {"before": 65, "after": 0}
        with self.assertRaises(ValueError):
            execute(Mock(), Mock(), self.record, self.record["changes"])
