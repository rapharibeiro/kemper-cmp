"""Offline tests for tool policy plus an optional SDK integration test."""

import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from importlib.util import find_spec
from unittest.mock import patch

from kemper_cmp.server import parse_options, register_tools


class Registry(dict):
    def tool(self):
        def register(func):
            self[func.__name__] = func
            return func
        return register


PORTS = ["--input", "Profiler", "--output", "Profiler"]


class ServerTests(unittest.TestCase):
    def test_requires_explicit_mode(self):
        for flags in ([], PORTS[:2], PORTS + ["--simulate"], PORTS + ["--timeout", "nan"]):
            with self.subTest(flags=flags), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse_options(flags)

    @patch("kemper_cmp.server.read_rig_snapshot")
    @patch("kemper_cmp.server.read_rig_name")
    def test_simulator_is_explicit(self, name, snapshot):
        tools = Registry()
        register_tools(tools, parse_options(["--simulate"]))
        self.assertEqual(set(tools), {"get_rig_name", "get_rig_snapshot", "list_available_effects", "get_effect_schema",
                         "list_tone_goals", "preview_rig_changes", "preview_custom_rig"})
        for tool in (tools["get_rig_name"], tools["get_rig_snapshot"]):
            self.assertEqual(tool()["source"], "simulation")
        name.assert_not_called()
        snapshot.assert_not_called()

    @patch("kemper_cmp.server.read_rig_snapshot")
    @patch("kemper_cmp.server.read_rig_name", return_value="Test")
    def test_hardware_path_preserves_partial_results_and_errors(self, name, snapshot):
        tools = Registry()
        register_tools(tools, parse_options(PORTS))
        self.assertEqual(tools["get_rig_name"](), {"source": "midi", "rig": {"name": "Test"}})
        name.assert_called_once_with("Profiler", "Profiler", 1.0)
        snapshot.return_value = {"source": "midi", "complete": False, "errors": {"amp.gain": "missing"}}
        self.assertEqual(tools["get_rig_snapshot"](), snapshot.return_value)
        snapshot.assert_called_once_with("Profiler", "Profiler", 1.0)
        snapshot.side_effect = RuntimeError("Disconnected")
        with self.assertRaisesRegex(RuntimeError, "Disconnected"):
            tools["get_rig_snapshot"]()
        with self.assertRaises(TypeError):
            tools["get_rig_snapshot"](output="Other")

    @unittest.skipUnless(find_spec("mcp"), "Requires the optional MCP SDK")
    def test_sdk_stdio(self):
        run = subprocess.run(
            [sys.executable, "-m", "kemper_cmp.server", "--simulate", "--check"],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["source"], "simulation")


class AuditionPolicyTests(unittest.TestCase):
    def test_no_edits_by_default(self):
        tools = Registry()
        register_tools(tools, parse_options(PORTS))
        self.assertNotIn("apply_rig_changes", tools)
        self.assertNotIn("restore_rig_snapshot", tools)

    @patch("kemper_cmp.server.sys.platform", "darwin")
    def test_explicit_live_mode_only(self):
        tools = Registry()
        register_tools(tools, parse_options(PORTS + ["--allow-audition"]))
        self.assertIn("apply_rig_changes", tools)
        self.assertIn("restore_rig_snapshot", tools)
        for flags in (["--simulate"], PORTS + ["--check"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse_options(flags + ["--allow-audition"])

    @patch("kemper_cmp.server.sys.platform", "darwin")
    @patch("kemper_cmp.server.preview", return_value={"source": "midi"})
    @patch("kemper_cmp.server.read_effect_slots")
    def test_custom_preview_invalidates_old_audition(self, read, custom):
        from kemper_cmp.designer import demo_rig
        read.return_value = {"rig": demo_rig()}
        tools = Registry()
        register_tools(tools, parse_options(PORTS + ["--allow-audition"]))
        token = tools["preview_rig_changes"]("blues_lead")["preview_id"]
        result = tools["preview_custom_rig"]({"amp": {"gain": "5.5"}})
        self.assertNotIn("preview_id", result)
        with self.assertRaisesRegex(RuntimeError, "expired"):
            tools["apply_rig_changes"](token)
