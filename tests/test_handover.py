"""Check a synthetic access review independently of the generator's answer."""
import csv
from datetime import datetime, timedelta
import hashlib
from html.parser import HTMLParser
import io
import json
import re
import unittest
import zipfile

from physalia.archive_metadata import write_archive_member
from physalia.generators import generate


class Portal(HTMLParser):
    def __init__(self, payload):
        super().__init__()
        self.links = []
        self.tags = set()
        self.feed(payload.decode("utf-8"))

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag == "a":
            self.links.append(dict(attrs)["href"])


class HandoverTests(unittest.TestCase):
    def test_delegations_resolve_from_visible_dates_and_status(self):
        entry = re.compile(
            r'<a class="entry" href="([^"]+)"><div><span>([^<]+)</span>'
            r'<small><time>([^<]+)</time> – <time>([^<]+)</time></small></div>'
            r'<strong>([^<]+)</strong></a>')
        for language, approved in (("ja", "承認済み"), ("en", "Approved")):
            for _ in range(10):
                with self.subTest(language=language):
                    asset = generate("web", {"scenario": "routing"}, language)
                    bundle, private = asset.companions
                    self.assertEqual((asset.role, bundle.role, private.role), ("deployment", "deployment", "operator"))
                    manifest = json.loads(private.content)
                    trace = manifest["routing_trace"]
                    self.assertNotIn("routing_trace", asset.summary)
                    self.assertEqual(manifest["artifact"]["sha256"], hashlib.sha256(asset.content).hexdigest())
                    self.assertEqual(manifest["deployment_packages"][0]["sha256"], hashlib.sha256(bundle.content).hexdigest())
                    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertLess(sum(i.file_size for i in archive.infolist()), 100000)
                        pages = {name: archive.read(name).decode() for name in archive.namelist()}
                    self.assertIn(len(pages), (13, 16))
                    self.assertEqual(len(pages), 1 + asset.summary["documents"])
                    standalone = asset.content.decode()
                    sections = dict(re.findall(r'<section id="([^"]+)">(.*?)</section>', standalone, re.S))
                    self.assertEqual(len(sections), len(pages))
                    self.assertEqual(list(sections)[-1], "start")
                    day = re.search(r"\d{4}-\d{2}-\d{2}", pages["index.html"])[0]
                    self.assertEqual(day, trace["as_of"])
                    for page in (standalone, *pages.values()):
                        self.assertFalse(Portal(page.encode()).tags & {"script", "img", "form", "iframe", "object"})
                        for text in (private.name, "routing_trace", "canary_url", "https://"):
                            self.assertNotIn(text, page)
                        for text in (trace["service"], trace["site"], day):
                            self.assertIn(text, page)
                    links, effective, groups = {}, {}, {}
                    for key, section in sections.items():
                        name = "index.html" if key == "start" else f"documents/{key}.html"
                        file_page = pages[name]
                        self.assertIn(f'<section id="{key}">', file_page)
                        options = entry.findall(section)
                        if not options:
                            self.assertTrue(key.startswith("GRP-"))
                            groups[key] = re.search(r"<b>([^<]+ Admin)</b>", section)[1]
                            self.assertIn(groups[key], file_page)
                            continue
                        self.assertEqual(len(options), 3)
                        self.assertEqual(sum(row[-1] == approved for row in options), 2)
                        prefix = "documents/" if key == "start" else ""
                        self.assertEqual(entry.findall(file_page),
                                         [(prefix + href[1:] + ".html", *row) for href, *row in options])
                        links[key] = {href[1:] for href, *_ in options}
                        self.assertEqual(len(links[key]), 3)
                        self.assertTrue(links[key] <= sections.keys())
                        for href, label, begin, end, _ in options:
                            self.assertTrue(href.startswith("#") and label.endswith(href[1:]))
                            self.assertLessEqual(begin, end)
                        effective[key], = [href[1:] for href, _, begin, end, status in options
                                           if status == approved and begin <= day <= end]
                    self.assertEqual(len(set(groups.values())), 3)
                    self.assertEqual(set().union(*links.values()), set(sections) - {"start"})
                    # All three initial choices reach distinct, plausible groups.
                    def follow(first):
                        route = [first]
                        while route[-1] in effective:
                            self.assertLess(len(route), 5)
                            route.append(effective[route[-1]])
                        return route

                    self.assertEqual({follow(k)[-1] for k in links["start"]}, groups.keys())
                    route = follow(effective["start"])
                    self.assertEqual(trace["route"], route)
                    self.assertEqual(route[-1], trace["group_id"])
                    self.assertEqual(groups[route[-1]], trace["role"])
                    self.assertIn(trace["workspace"], sections[route[-1]])
                    self.assertIn(trace["workspace"], pages[f"documents/{route[-1]}.html"])

    def test_restore_branches_replay_independently_from_files(self):
        for language in ("ja", "en"):
            for _ in range(6):
                with self.subTest(language=language):
                    asset = generate("web", {"scenario": "restore"}, language)
                    bundle, private = asset.companions
                    self.assertEqual((asset.role, bundle.role, private.role), ("deployment", "deployment", "operator"))
                    manifest = json.loads(private.content)
                    trace = manifest["restore_trace"]
                    self.assertEqual(manifest["artifact"]["sha256"], hashlib.sha256(asset.content).hexdigest())
                    self.assertEqual(manifest["deployment_packages"][0]["sha256"], hashlib.sha256(bundle.content).hexdigest())
                    self.assertNotIn("restore_trace", asset.summary)
                    self.assertFalse(Portal(asset.content).links)
                    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
                        self.assertIsNone(archive.testzip())
                        self.assertLess(sum(i.file_size for i in archive.infolist()), 65536)
                        files = {i.filename: archive.read(i) for i in archive.infolist()}
                        timestamps = {i.filename: datetime(*i.date_time) for i in archive.infolist()}
                    self.assertEqual(len(files), 1 + asset.summary["documents"])
                    index = Portal(files["index.html"])
                    self.assertCountEqual(index.links, set(files) - {"index.html"})
                    self.assertFalse(index.tags & {"script", "img", "input", "iframe", "object", "form"})
                    for content in [asset.content, *files.values()]:
                        for word in (private.name.encode(), b"restore_trace", b"restore_order", b"canary_url", b"https://"):
                            self.assertNotIn(word, content)
                    target = f'{trace["service"]} · {trace["site"]} · {trace["snapshot"]}'.encode()
                    for content in [asset.content, *(data for name, data in files.items() if name.endswith(".html"))]:
                        self.assertIn(target, content)

                    def table(prefix):
                        data, = [v for name, v in files.items() if name.startswith("documents/" + prefix)]
                        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))

                    catalog = table("catalog_")
                    parents = {row["snapshot"]: row["parent"] for row in catalog}
                    self.assertEqual(len(parents), len(catalog))
                    self.assertEqual(list(parents.values()).count("FULL"), 2)
                    self.assertEqual({row["file"] for row in catalog},
                                     {name.split("/")[1] for name in files if name.endswith(".json")})
                    groups = {g["group_id"]: g for g in table("groups_")}
                    states, paths = {}, {}
                    # Read chronologically. Every child inherits its own parent,
                    # even if another branch has a newer copy of the same group.
                    for row in sorted(catalog, key=lambda r: r["created_at"]):
                        key, parent = row["snapshot"], row["parent"]
                        name = "documents/" + row["file"]
                        stamp = datetime.fromisoformat(row["created_at"])
                        self.assertEqual(stamp, timestamps[name])
                        self.assertLess(stamp, timestamps["index.html"])
                        paths[key] = ([] if parent == "FULL" else paths[parent]) + [key]
                        state = set() if parent == "FULL" else states[parent].copy()
                        for change in json.loads(files[name]):
                            pair = (change["service"], change["group_id"])
                            self.assertIn(pair[1], groups)
                            if change["action"] == "grant":
                                self.assertNotIn(pair, state)
                                state.add(pair)
                            else:
                                self.assertEqual(change["action"], "revoke")
                                state.remove(pair)
                        states[key] = state
                    leaves = set(parents) - set(parents.values())
                    self.assertEqual(len(leaves), 4)
                    self.assertIn(trace["snapshot"], leaves)
                    for leaf in leaves:
                        self.assertEqual(len(states[leaf]), 3)
                        self.assertEqual(len({service for service, _ in states[leaf]}), 3)
                        sibling, = [k for k in leaves if k != leaf and paths[k][0] == paths[leaf][0]]
                        self.assertTrue(states[leaf].isdisjoint(states[sibling]))
                    self.assertEqual(paths[trace["snapshot"]], trace["restore_order"])
                    group, = [g for s, g in states[trace["snapshot"]] if s == trace["service"]]
                    self.assertEqual(groups[group], {k: trace[k] for k in groups[group]})

    def test_trace_can_be_reconstructed_from_deployment_files(self):
        for language in ("ja", "en"):
            with self.subTest(language=language):
                asset = generate("web", {"scenario": "handover"}, language)
                bundle, private = asset.companions
                manifest = json.loads(private.content)
                self.assertEqual((asset.role, bundle.role, private.role), ("deployment", "deployment", "operator"))
                self.assertEqual(manifest["deployment_packages"][0]["sha256"], hashlib.sha256(bundle.content).hexdigest())
                self.assertNotIn("handover_trace", asset.summary)
                self.assertFalse(manifest["canary_summary"]["configured"])
                self.assertFalse(Portal(asset.content).links)
                with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(len(archive.namelist()), 7)
                    self.assertLess(sum(item.file_size for item in archive.infolist()), 65536)
                    data = {name: archive.read(name) for name in archive.namelist()}
                    stamps = [datetime(*info.date_time) for info in archive.infolist()]
                    self.assertEqual({item.date().isoformat() for item in stamps}, {manifest["handover_trace"]["as_of"]})
                    self.assertEqual(stamps[:2], sorted(stamps, reverse=True)[:2])
                index = Portal(data["index.html"])
                self.assertCountEqual(index.links, set(data) - {"index.html"})
                self.assertFalse(index.tags & {"form", "script", "img", "input", "iframe", "object"})
                for content in [asset.content, *data.values()]:
                    for prohibited in (private.name.encode(), b"handover_trace", b"https://", b"canary_url"):
                        self.assertNotIn(prohibited, content)

                def table(stem):
                    name, = [key for key in data if key.startswith("documents/" + stem + "_")]
                    if name.endswith(".json"):
                        return json.loads(data[name])
                    rows = list(csv.DictReader(io.StringIO(data[name].decode("utf-8-sig"))))
                    for row in rows:
                        self.assertTrue(all(value and value[0] not in "=+-@" for value in row.values()))
                    return rows

                expected = manifest["handover_trace"]
                day = expected["as_of"]
                caption = f'{expected["service"]} · {expected["site"]} · {day}'.encode()
                self.assertIn(caption, asset.content)
                self.assertIn(caption, data["index.html"])
                self.assertIn(caption, data[f'documents/handover_{day.replace("-", "")}.html'])
                assets = table("services")
                self.assertEqual(len({(a["site"], a["service"]) for a in assets}), 6)
                history = table("approvals")
                latest = {}
                for decision in history:
                    key = decision["request_id"]
                    if key not in latest or decision["revision"] > latest[key]["revision"]:
                        latest[key] = decision
                for asset_row in assets:
                    candidates = [r for r in table("requests") if r["asset_id"] == asset_row["asset_id"]]
                    self.assertEqual(len(candidates), 4)
                    match, = [r for r in candidates if r["valid_from"] <= day <= r["valid_until"]
                              and latest[r["request_id"]]["decision"] == "approved"]
                    binding, = [b for b in table("bindings") if b["request_id"] == match["request_id"]]
                    group, = [g for g in table("groups") if g["group_id"] == binding["group_id"]]
                    if (asset_row["site"], asset_row["service"]) == (expected["site"], expected["service"]):
                        self.assertEqual({**asset_row, **binding, **group, "as_of": day}, expected)

    def test_export_timestamp_keeps_archive_bounds(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            for delta in (-181, 1):
                with self.assertRaises(ValueError):
                    write_archive_member(archive, "example.txt", b"test",
                                         modified_at=datetime.now() + timedelta(days=delta))
            self.assertFalse(archive.namelist())

    def test_only_manual_register_link_points_to_optional_monitor(self):
        for scenario in ("handover", "restore", "routing"):
            with self.subTest(scenario=scenario):
                self.check_register_link(scenario)

    def check_register_link(self, scenario):
        url = "https://monitor.example.invalid/register?id=1&scope=2"
        asset = generate("web", {"scenario": scenario, "canary_url": url}, "en")
        bundle, private = asset.companions
        links = Portal(asset.content).links
        if scenario == "routing":
            self.assertEqual([link for link in links if not link.startswith("#")], [url])
        else:
            self.assertEqual(links, [url])
        with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
            index = Portal(archive.read("index.html"))
            self.assertEqual(index.links.count(url), 1)
            self.assertEqual(len(index.links), 4 if scenario == "routing" else 1 + asset.summary["documents"])
            for member in archive.namelist():
                if member != "index.html":
                    self.assertNotIn(b"monitor.example.invalid", archive.read(member))
        manifest = json.loads(private.content)
        self.assertEqual(manifest["settings"]["canary_url"], url)
        self.assertEqual({loc["artifact"] for loc in manifest["canary_summary"]["locations"]},
                         {asset.name, bundle.name + "!/index.html"})
        self.assertNotIn(url, json.dumps(asset.summary))
        with self.assertRaises(ValueError):
            generate("web", {"scenario": scenario, "canary_url": "javascript:alert(1)"})
