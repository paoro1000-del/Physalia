"""Exercise only generated synthetic files in a fresh, private directory."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from physalia.generators import generate


class TripwireTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        self.root = directory / "deployment"
        self.log = directory / "tripwire-alerts.jsonl"
        asset = generate("ransomware_tripwire", {"files": 8}, "en")
        self.monitor = directory / asset.companions[0].name
        self.assertEqual(asset.summary["monitor"], self.monitor.name)
        self.assertEqual(asset.companions[0].role, "operator")
        self.monitor.write_bytes(asset.companions[0].content)
        with zipfile.ZipFile(io.BytesIO(asset.content)) as archive:
            self.assertEqual(len(archive.namelist()), 8)
            for name in archive.namelist():
                self.assertIn(Path(name).suffix, {".csv", ".json", ".txt"})
                if name.endswith(".json"):
                    json.loads(archive.read(name))
            archive.extractall(self.root)
        self.script = runpy.run_path(str(self.monitor))
        for name, digest in self.script["BASELINE"].items():
            self.assertEqual(hashlib.sha256((self.root / name).read_bytes()).hexdigest(), digest)
        self.target = self.root / next(iter(self.script["BASELINE"]))

    def invoke(self, *options):
        return subprocess.run([sys.executable, str(self.monitor), str(self.root), *options],
                              timeout=5, capture_output=True)

    def test_check_is_read_only_and_mismatch_prevents_startup(self):
        self.assertEqual(self.invoke("--check").returncode, 0)
        self.target.write_bytes(b"changed before startup")
        for args in ((), ("--check",)):
            outcome = self.invoke(*args)
            self.assertEqual(outcome.returncode, 1)
            self.assertIn(b"Baseline mismatch", outcome.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual(len([p for p in self.root.rglob("*") if p.is_file()]), 8)

    def test_limits_and_log_separation(self):
        for args in (("--max-files", "33"), ("--max-bytes", "65537"), ("--max-files", "-1"),
                     ("--log", str(self.root / "public.jsonl")), ("--log", str(self.monitor))):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args).returncode, 2)
        self.assertFalse((self.root / "public.jsonl").exists())

    def run_monitor(self, actions, *options):
        actions = iter(actions)

        def poll(_interval):
            action = next(actions, None)
            if not action:
                raise KeyboardInterrupt
            action()

        with patch.object(sys, "argv", [str(self.monitor), str(self.root), *options]), \
                patch("time.sleep", side_effect=poll), patch("builtins.print"):
            self.script["main"]()
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_replacement_is_tracked_and_limit_does_not_stop_logging(self):
        def delete_replacement():
            added = [p for p in self.root.rglob("*") if p.is_file()
                     and p.relative_to(self.root).as_posix() not in self.script["BASELINE"]]
            self.assertEqual(len(added), 1)
            added[0].unlink()

        events = self.run_monitor([lambda: self.target.write_bytes(b"changed"), delete_replacement],
                                  "--max-files", "1")
        self.assertEqual(len(events), 3)
        self.assertEqual(events[1]["before"], "created")
        self.assertEqual(events[1]["path"], events[2]["path"])
        self.assertEqual(events[2]["after"], "missing")
        self.assertEqual(self.target.read_bytes(), b"changed")

    def test_monitor_only_reports_repeated_changes_without_replenishment(self):
        events = self.run_monitor([lambda: self.target.write_bytes(b"x" * 65537), self.target.unlink],
                                  "--max-files", "0")
        self.assertEqual([event["after"] for event in events], ["oversize", "missing"])
        self.assertEqual(len([p for p in self.root.rglob("*") if p.is_file()]), 7)

    def test_byte_budget_prevents_creation(self):
        events = self.run_monitor([self.target.unlink], "--max-bytes", "1")
        self.assertEqual([event["after"] for event in events], ["missing"])

    def test_linked_decoy_is_rejected(self):
        outside = self.monitor.parent / "outside"
        try:
            outside.hardlink_to(self.target)
        except OSError:
            self.skipTest("hard links unavailable")
        self.assertEqual(self.invoke("--check").returncode, 1)
        self.assertFalse(self.log.exists())
