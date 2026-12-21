import tempfile
import unittest
from unittest.mock import patch

from kemper_cmp.recovery import Journal
from kemper_cmp.rig_catalog import RigCatalog
from kemper_cmp.server import parse_options, register_tools


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.catalog = RigCatalog(Journal(tmp.name + "/test.db"))
        self.snapshot = dict(source="midi", complete=True, errors={}, rig=dict(
            name="Test", amp={"amp_model": {"display": "Generic"}},
            effects={"DLY": dict(state="on", type={"display": "Dual Delay"}),
                     "C": dict(state="off", type={"display": "Booster"})}))

    def test_versions_and_filters(self):
        first = self.catalog.capture(self.snapshot, "lead")
        second = self.catalog.capture(self.snapshot, "rhythm")
        self.assertNotEqual(first, second)
        self.assertNotEqual(first["capture_id"], second["capture_id"])
        self.assertEqual(self.catalog.get(first["capture_id"])["snapshot"], self.snapshot)
        self.assertEqual(self.catalog.search("GENERIC lead dual")["total"], 1)
        self.assertEqual(self.catalog.search("booster")["total"], 0)
        page = self.catalog.search(limit=1, offset=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["captures"]), 1)

    def test_invalid_snapshot(self):
        for update in (dict(source="simulation"), dict(complete=False), dict(errors={"gain": "timeout"})):
            with self.assertRaises(ValueError):
                self.catalog.capture(self.snapshot | update)
        self.assertEqual(self.catalog.search()["total"], 0)

    @patch("kemper_cmp.server.sys.platform", "darwin")
    def test_registration(self):
        ports = ["--input", "In", "--output", "Out"]
        for opts, expected in ((["--simulate"], 7), (ports, 11), (ports + ["--allow-controlled"], 15)):
            names = set()

            class Registry:
                def tool(self):
                    return lambda f: names.add(f.__name__)

            register_tools(Registry(), parse_options(opts))
            self.assertEqual(len(names), expected)
            self.assertEqual("apply_custom_edit" in names, expected == 15)
            self.assertEqual("capture_current_rig" in names, expected != 7)

    @patch("kemper_cmp.server.sys.platform", "darwin")
    @patch("sys.stderr")
    def test_incompatible_flags(self, stderr):
        for flag in ("--simulate", "--check", "--allow-audition"):
            with self.assertRaises(SystemExit):
                parse_options(["--input", "In", "--output", "Out", "--allow-controlled", flag])
