"""Interactive trap output, privacy, and local preview contracts."""
import base64
import csv
from datetime import datetime
import hashlib
from html.parser import HTMLParser
import io
import json
import re
import unittest
import zipfile

from physalia.generators import generate
from physalia.interactive import REVIEWS, VARIANTS, interactive_page


URL = 'https://notice.example.invalid/a?mode=x&value="quoted"'


class Page(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.images = []
        self.links = []
        self.policy = None
        self.feed(content.decode("utf-8"))

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        self.tags.append(tag)
        if tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy":
            self.policy = attrs["content"]
        if tag == "img":
            self.images.append(attrs)
        if tag == "a":
            self.links.append(attrs["href"])


class InteractiveTests(unittest.TestCase):
    def test_self_contained_bilingual_assets(self):
        for mode in VARIANTS:
            for lang in ("ja", "en"):
                with self.subTest(mode=mode, lang=lang):
                    asset = generate("fake_trap", {"variant": mode}, lang)
                    self.assertTrue(asset.name.endswith(".html"))
                    self.assertEqual(asset.role, "deployment")
                    self.assertEqual(asset.summary["preview_path"], f"/challenge-preview/{lang}/{mode}/2/3")
                    self.assertFalse(asset.summary["has_monitoring_url"])
                    self.assertEqual(len(asset.companions), 1)
                    private = asset.companions[0]
                    self.assertEqual(private.role, "operator")
                    manifest = json.loads(private.content)
                    self.assertEqual(manifest["settings"]["variant"], mode)
                    self.assertEqual(manifest["settings"]["rounds"], 3)
                    self.assertEqual(manifest["settings"]["level"], 2)
                    self.assertEqual(manifest["settings"]["contact_stage"], "open")
                    digest = hashlib.sha256(asset.content).hexdigest()
                    self.assertEqual(manifest["artifact"]["sha256"], digest)
                    markup = asset.content.decode("utf-8")
                    self.assertIn(f'<html lang="{lang}">', markup)
                    self.assertIn("管理権限情報" if lang == "ja" else "administrator privileges", markup)
                    self.assertLess(len(asset.content), 65536)
                    self.assertNotIn(private.name, markup)
                    self.assertNotIn("operator_files", markup)
                    self.assertNotIn("preview-metrics", markup)
                    self.assertNotIn("https://", markup)
                    page = Page(asset.content)
                    self.assertFalse(set(page.tags) & {"form", "input", "textarea", "iframe", "a", "img"})
                    self.assertIn("default-src 'none'", page.policy)
                    self.assertIn("form-action 'none'", page.policy)
                    self.assertEqual(page.tags.count("script"), 1)
                    script = re.search(r"<script>(.*?)</script>", markup, re.S)[1]
                    script_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
                    self.assertIn(f"script-src 'sha256-{script_hash}'", page.policy)
                    self.assertNotRegex(script, r"\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|localStorage|sessionStorage|cookie|postMessage|setInterval)\b")

    def test_monitoring_only_explicitly_enabled_and_excluded_from_preview(self):
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                settings = {"variant": variant, "canary_url": URL}
                for flag in ({}, {"embed_canary": False}):
                    off = generate("fake_trap", dict(settings, **flag))
                    self.assertFalse(off.summary["has_monitoring_url"])
                    self.assertNotIn("notice.example.invalid", off.content.decode())
                    self.assertNotIn("canary_url", json.loads(off.companions[0].content)["settings"])
                settings["embed_canary"] = True
                live = generate("fake_trap", settings)
                page = Page(live.content)
                self.assertEqual([item["src"] for item in page.images], [URL])
                self.assertEqual(page.images[0]["referrerpolicy"], "no-referrer")
                self.assertIn("img-src https://notice.example.invalid", page.policy)
                self.assertNotIn("quoted", page.policy)
                self.assertEqual(live.summary["canary_placements"], 1)
                self.assertEqual(live.summary["canary_locations"][0]["artifact"], live.name)
                self.assertNotIn("notice.example.invalid", json.dumps(live.summary))
                preview, policy = interactive_page(settings, "ja", preview=True)
                self.assertNotIn("notice.example.invalid", preview.decode())
                self.assertNotIn("img-src", policy)
                self.assertIn(b"preview-metrics", preview)
                self.assertNotIn(b"preview-metrics", live.content)
                self.assertIn(b"task-times", preview)
                self.assertNotIn(b"task-times", live.content)
                self.assertIn("sandbox allow-scripts", policy)
                self.assertNotIn("allow-same-origin", policy)
                self.assertFalse(Page(preview).images)

    def test_queue_is_off_by_default_and_links_only_local_records(self):
        for variant in VARIANTS:
            for lang in ("ja", "en"):
                with self.subTest(variant=variant, lang=lang):
                    settings = dict(variant=variant, include_portal=True, canary_url=URL)
                    asset = generate("fake_trap", settings, lang)
                    package, private = asset.companions
                    self.assertEqual((asset.role, package.role, private.role), ("deployment", "deployment", "operator"))
                    record = json.loads(private.content)
                    self.assertTrue(record["settings"]["include_portal"])
                    self.assertNotIn("canary_url", record["settings"])
                    self.assertEqual(record["deployment_packages"][0]["sha256"], hashlib.sha256(package.content).hexdigest())
                    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertIn(len(archive.namelist()), (7, 8, 9))
                        files = {key: archive.read(key) for key in archive.namelist()}
                        timestamps = {i.filename: datetime(*i.date_time) for i in archive.infolist()}
                    index = files["index.html"]
                    brand = re.search(rb'<b class="brand">.*?</b>', asset.content)[0]
                    theme = re.search(rb':root\{--main:.*?\}\.brand i\{.*?\}', asset.content)[0]
                    for name, data in files.items():
                        if name.endswith(".html"):
                            self.assertIn(brand, data)
                            self.assertIn(theme, data)
                    *links, journal = Page(index).links
                    self.assertRegex(journal, r"^requests/[a-z]+_[0-9]{8}\.csv$")
                    rows = list(csv.DictReader(io.StringIO(files[journal].decode("utf-8-sig"))))
                    self.assertEqual([r["record"] for r in rows], links)
                    self.assertEqual(len(files), len(rows) + 3)
                    self.assertEqual(len({r["request_id"] for r in rows}), len(rows))
                    self.assertEqual(len({r["subject"] for r in rows}), len(rows))
                    self.assertEqual([r["opened"] for r in rows], sorted((r["opened"] for r in rows), reverse=True))
                    self.assertTrue(all(not v.startswith(("=", "+", "-", "@")) for r in rows for v in r.values()))
                    pending = "確認待ち" if lang == "ja" else "Pending review"
                    current, = [r for r in rows if r["status"] == pending]
                    case = current["record"]
                    if variant in REVIEWS:
                        site = re.search(rb'data-site="([A-Z]{2}-[0-9]{2})"', asset.content)[1].decode()
                        expected = VARIANTS[variant][0 if lang == "ja" else 1] + " · " + site
                        self.assertEqual(current["subject"], expected)
                        self.assertIn(f'data-ref="{current["request_id"][4:]}"'.encode(), asset.content)
                    else:
                        self.assertNotIn(b'data-site="', asset.content)
                    for row in rows:
                        path = row["record"]
                        self.assertRegex(path, r"^requests/REQ-[0-9A-F]{8}\.html$")
                        self.assertEqual(path, "requests/" + row["request_id"] + ".html")
                        detail = files[path]
                        for field in ("request_id", "scope", "opened", "subject", "status"):
                            self.assertIn(row[field].encode(), index)
                            self.assertIn(row[field].encode(), detail)
                        self.assertLessEqual(timestamps[path], timestamps[journal])
                        self.assertGreaterEqual(timestamps[path], datetime.fromisoformat(row["opened"]))
                        self.assertFalse(set(Page(detail).tags) & {"input", "img", "script", "form", "iframe"})
                        if path != case:
                            self.assertEqual(Page(detail).links, ["../index.html"])
                            self.assertIn(timestamps[path].strftime("%Y-%m-%d %H:%M").encode(), detail)
                            self.assertNotIn(b"reviews/", detail)
                    review, back = Page(files[case]).links
                    self.assertEqual(back, "../index.html")
                    self.assertRegex(review, r"^\.\./reviews/[a-z]+_[0-9a-f]{8}\.html$")
                    self.assertEqual(files[review[3:]], asset.content)
                    self.assertIn(current["request_id"][4:].encode(), asset.content)
                    for page in (index, files[case]):
                        self.assertIn(f'lang="{lang}"'.encode(), page)
                        self.assertFalse(set(Page(page).tags) & {"input", "img", "script", "form", "iframe"})
                    for content in files.values():
                        for word in (b"notice.example.invalid", b"canary_url", b"inventory.json",
                                     b"preview-metrics", b"operator_files", b"https://"):
                            self.assertNotIn(word, content)

    def test_queue_canary_is_exclusive_to_review_copy(self):
        for timing in ("open", "first_action", "first_pass", "complete"):
            asset = generate("fake_trap", dict(variant="cascade", include_portal=True, contact_stage=timing,
                                               embed_canary=True, canary_url=URL))
            package, private = asset.companions
            with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
                path, = [name for name in archive.namelist() if b"notice.example.invalid" in archive.read(name)]
                self.assertTrue(path.startswith("reviews/"))
                self.assertEqual(archive.read(path), asset.content)
                self.assertEqual([image["src"] for image in Page(archive.read(path)).images], [URL])
            manifest = json.loads(private.content)
            self.assertEqual({p["artifact"] for p in manifest["canary_summary"]["locations"]},
                             {asset.name, package.name + "!/" + path})
            self.assertEqual(asset.summary["canary_urls_used"], 1)
            self.assertNotIn("notice.example.invalid", json.dumps(asset.summary))
        with self.assertRaises(ValueError):
            generate("fake_trap", {"variant": "warning", "include_portal": True})

    def test_first_pass_timing_is_opt_in_and_only_for_challenges(self):
        settings = {"variant": "signals", "contact_stage": "first_pass", "canary_url": URL}
        off = generate("fake_trap", settings)
        self.assertNotIn(b"<template", off.content)
        self.assertNotIn(b"onContactEvent", off.content)
        settings["embed_canary"] = True
        enabled = generate("fake_trap", settings)
        self.assertIn(b'<template id="contact" data-event="passed"><img ', enabled.content)
        self.assertEqual(enabled.summary["canary_locations"][0]["label"], "first_pass_contact")
        operator = json.loads(enabled.companions[0].content)
        self.assertEqual(operator["settings"]["contact_stage"], "first_pass")
        self.assertEqual(operator["canary_summary"]["placements"], 1)
        preview, _ = interactive_page(settings, "ja", preview=True)
        self.assertNotIn(b"<template", preview)
        self.assertNotIn(b"onContactEvent", preview)
        for invalid in ({"variant": "waiting"}, {"contact_stage": None}, {"contact_stage": "submit"},
                        {"contact_stage": []}, {"contact_stage": "complete", "rounds": 0},
                        {"variant": "waiting", "contact_stage": "complete"}):
            with self.assertRaises(ValueError):
                generate("fake_trap", dict(settings, **invalid))

    def test_contact_on_completion_requires_finite_rounds(self):
        settings = {"variant": "recovery_review", "rounds": 3, "contact_stage": "complete",
                    "canary_url": URL, "embed_canary": True}
        enabled = generate("fake_trap", settings)
        self.assertIn(b'<template id="contact" data-event="complete"><img ', enabled.content)
        self.assertEqual(enabled.summary["canary_locations"][0]["label"], "complete_contact")
        operator = json.loads(enabled.companions[0].content)
        self.assertEqual(operator["settings"]["contact_stage"], "complete")
        self.assertEqual(operator["canary_summary"]["locations"], enabled.summary["canary_locations"])
        self.assertEqual(operator["canary_summary"]["placements"], 1)
        preview, _ = interactive_page(settings, "en", preview=True)
        off = generate("fake_trap", dict(settings, embed_canary=False))
        for page in (preview, off.content):
            self.assertNotIn(b"notice.example.invalid", page)
            self.assertNotIn(b"<template", page)
            self.assertNotIn(b"onContactEvent", page)

    def test_variants_limits_and_refusals(self):
        for field, values in (
            ("rounds", (-1, 13, True, None, "1", 2.0)),
            ("level", (0, 4, False, [], "2", 1.0)),
            ("variant", (None, {}, [], "../cascade", "challenge", "glyphs.js")),
            ("embed_canary", (None, "yes", 1, {})),
            ("include_portal", (None, "yes", 1, {})),
        ):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    generate("fake_trap", {"variant": "signals", field: value}, "en")
        for url in ("", "http://intranet/", "https://127.0.0.1/", "https://user@example.invalid/"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                generate("fake_trap", {"variant": "timeline", "embed_canary": True, "canary_url": url})
        for rounds in (0, 1, 12):
            page = generate("fake_trap", {"variant": "human_check", "level": 3, "rounds": rounds})
            self.assertIn(f'data-rounds="{rounds}"', page.content.decode())
            self.assertEqual(page.summary["rounds"], rounds)
        for variant in ("warning", "waiting", "maintenance", "reported", "policy_update",
                        "device_review", "access_request", "sync_status"):
            static = generate("fake_trap", {"variant": variant, "rounds": 0, "level": 2, "contact_stage": "open"})
            self.assertEqual(json.loads(static.companions[0].content)["settings"], {"variant": variant})
            self.assertNotIn("script", Page(static.content).tags)
            self.assertNotIn("challenge", static.summary)
