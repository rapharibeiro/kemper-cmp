import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from kemper_cmp.__main__ import main
from kemper_cmp.rig import Simulator, snapshot


class DiagnosticsTests(unittest.TestCase):
    def run_cli(self, command):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([command])
        return code, out.getvalue(), err.getvalue()

    @patch("kemper_cmp.__main__.list_ports")
    def test_simulation_is_explicit_and_offline(self, ports):
        code, out, err = self.run_cli("simulate")
        ports.assert_not_called()
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(data["source"], "simulation")
        self.assertEqual(len(data["rig"]["effects"]), 8)

    def test_snapshots_are_independent(self):
        reader = Simulator()
        snapshot(reader)["rig"]["effects"]["A"] = False
        self.assertTrue(snapshot(reader)["rig"]["effects"]["A"])

    def test_port_discovery_only_lists_names(self):
        module = Mock()
        backend = module.Backend.return_value
        backend.get_input_names.return_value = ["Player In"]
        backend.get_output_names.return_value = ["Player Out"]
        with patch.dict("sys.modules", {"mido": module}):
            code, out, err = self.run_cli("ports")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {"inputs": ["Player In"], "outputs": ["Player Out"]})
        backend.open_input.assert_not_called()
        backend.open_output.assert_not_called()

    @patch("kemper_cmp.__main__.list_ports", return_value={"inputs": [], "outputs": []})
    def test_no_ports_does_not_fall_back_to_demo(self, ports):
        code, out, err = self.run_cli("ports")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), {"inputs": [], "outputs": []})

    def test_missing_midi_library(self):
        with patch.dict("sys.modules", {"mido": None}):
            code, out, err = self.run_cli("ports")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--extra midi", err)
