"""Isolation and integration sample behavior."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from examples.decoy_state import DecoyState
from examples.verify_inventory import directory_tree_entry_names, verify


class IntegrationSampleTests(unittest.TestCase):
    def test_inventory_checks_dedicated_directory_and_locates_private_copies(self):
        with tempfile.TemporaryDirectory() as temporary:
            private = Path(temporary)
            public = private / "public"
            public.mkdir()
            inventory = private / "reference.json"
            payload = b"synthetic"
            inventory.write_text(json.dumps({
                "schema": "adg-deployment-v1", "inventory_file": "report.txt.inventory.json",
                "artifact": {"name": "report.txt", "bytes": len(payload),
                             "sha256": hashlib.sha256(payload).hexdigest()},
                "deployment_packages": [], "operator_files": [], "operator_artifacts": [],
            }), encoding="utf-8")
            (public / "report (1).txt").write_bytes(payload)
            self.assertTrue(all(row[0] for row in verify(inventory, public, strict_deployment=True)))
            (public / "notes.txt").touch()
            self.assertTrue(all(row[0] for row in verify(inventory, public)))
            failures = [row[2] for row in verify(inventory, public, strict_deployment=True) if not row[0]]
            self.assertEqual(failures, ["notes.txt"])
            for folder in ("a", "b"):
                (public / folder).mkdir()
                (public / folder / "reference (1).json").write_bytes(inventory.read_bytes())
            failures = [row[2] for row in verify(inventory, public) if not row[0]]
            self.assertEqual(failures, [str(Path(folder) / "reference (1).json") for folder in ("a", "b")])

    @unittest.skipUnless(os.name == "nt", "Windows directory junction")
    def test_deployment_scan_reports_junction_without_traversing_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            public = base / "public"
            private = base / "private"
            public.mkdir()
            private.mkdir()
            (private / "operator.json").touch()
            subprocess.run(["cmd", "/d", "/c", "mklink", "/J", "alias", r"..\private"],
                           cwd=public, check=True, capture_output=True)
            self.assertEqual(directory_tree_entry_names(public), (["alias"], ["alias"]))

    def test_deployment_scan_propagates_unreadable_subdirectory(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            (base / "nested").mkdir()
            with patch.object(Path, "resolve", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    directory_tree_entry_names(base)

    def test_fake_state_isolated_bounded_and_expiring(self):
        with patch("examples.decoy_state.time.monotonic", return_value=100) as clock:
            store = DecoyState(capacity=2, ttl=10)
            first, second = store.create(), store.create()
            with self.assertRaises(RuntimeError):
                store.create()
            store.update(first, {"retention_days": 60})
            self.assertEqual(store.read(first)["status"], "pending")
            with self.assertRaises(ValueError):
                store.update(first, {"export_format": "json"})
            clock.return_value = 104
            self.assertEqual(store.read(first)["settings"]["retention_days"], 60)
            self.assertEqual(store.read(second)["settings"]["retention_days"], 30)
            with self.assertRaises(ValueError):
                store.update(second, {"retention_days": True})
            clock.return_value = 111
            with self.assertRaises(ValueError):
                store.read(first)
            store.create()

    def test_events_are_data_and_do_not_copy_arbitrary_fields(self):
        source = Path("examples/decoy-contact-sample.jsonl").read_text(encoding="utf-8")
        events = [json.loads(line) for line in source.splitlines()]
        self.assertEqual(len(events), 2)
        self.assertTrue(all(event["event"] == "decoy_contact" for event in events))
        forbidden = {"Authorization", "Cookie", "User-Agent", "body", "query_string"}
        self.assertTrue(all(forbidden.isdisjoint(event) for event in events))


if __name__ == "__main__":
    unittest.main()
