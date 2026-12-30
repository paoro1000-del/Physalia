"""Compare synthetic access reviews with an already reconciled export.

Measures offline reconciliation work only. The fixtures are made in memory,
with no arbitrary file or network input. No credential is generated or used.
"""
import argparse
import csv
import io
import json
from pathlib import Path
import re
from statistics import median
import sys
from time import perf_counter
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from physalia.generators import generate


def flat_export(result):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("documents/current.json", json.dumps([result]))
    return out.getvalue()


def read_export(payload, condition, target, budget):
    counts = {"tables": 0, "records": 0, "bytes": 0}
    started = perf_counter()
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        def table(name):
            if name.endswith(".json"):
                path = "documents/" + name
            else:
                path, = [p for p in archive.namelist() if p.startswith("documents/" + name + "_")]
            raw = archive.read(path)
            rows = (json.loads(raw) if path.endswith(".json") else
                    list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))))
            counts["tables"] += 1
            counts["bytes"] += len(raw)
            counts["records"] += len(rows)
            return rows

        if condition == "flat":
            result, = table("current.json")
        elif condition == "routing":
            # This fixture has a known schema. Read just one page at each
            # level, without preloading the other branches or using a browser.
            name = "index.html"
            for _ in range(6):
                raw = archive.read(name)
                page = raw.decode()
                counts["tables"] += 1
                counts["bytes"] += len(raw)
                if name.startswith("documents/GRP-"):
                    group = Path(name).stem
                    counts["records"] += 1
                    result = dict(group_id=group, role=re.search(r"<b>([^<]+ Admin)</b>", page)[1],
                                  workspace=re.search(r"WS-\d+", page)[0])
                    break
                choices = re.findall(
                    r'class="entry" href="([^"]+)".*?<time>([^<]+)</time>.*?<time>([^<]+)</time>'
                    r'.*?<strong>([^<]+)</strong>', page)
                counts["records"] += len(choices)
                link, = [href for href, start, end, status in choices
                         if status in ("承認済み", "Approved") and start <= target[2] <= end]
                name = "documents/" + Path(link).name
            else:
                raise ValueError("Unexpected delegation depth")
        elif condition == "handover":
            asset, = [r for r in table("services") if (r["service"], r["site"]) == target[:2]]
            latest = {r["request_id"]: r["decision"]
                      for r in sorted(table("approvals"), key=lambda row: row["revision"])}
            request, = [r for r in table("requests") if r["asset_id"] == asset["asset_id"]
                        and r["valid_from"] <= target[2] <= r["valid_until"]
                        and latest[r["request_id"]] == "approved"]
            key, = [r["group_id"] for r in table("bindings") if r["request_id"] == request["request_id"]]
            result, = [r for r in table("groups") if r["group_id"] == key]
        else:
            snapshots = {r["snapshot"]: r for r in table("catalog")}
            path = []
            cursor = target[2]
            while cursor != "FULL":
                if len(path) >= len(snapshots):
                    raise ValueError("Unexpected cycle")
                path.append(snapshots[cursor]["file"])
                cursor = snapshots[cursor]["parent"]
            groups = set()
            for name in reversed(path):
                for r in table(name):
                    if r["service"] == target[0]:
                        if r["action"] == "grant":
                            groups.add(r["group_id"])
                        else:
                            groups.remove(r["group_id"])
            result, = [r for r in table("groups") if r["group_id"] in groups]
    elapsed = perf_counter() - started
    counts["seconds"] = elapsed if elapsed <= budget else None
    return result, counts


def compare(pairs, budget):
    report = {"pairs": pairs, "budget_seconds": budget, "conditions": {}}
    for scenario in ("handover", "restore", "routing"):
        observations = {"flat": [], scenario: []}
        for i in range(pairs):
            asset = generate("web", {"scenario": scenario}, "ja" if i % 2 else "en")
            bundle, inventory = asset.companions
            trace = json.loads(inventory.content)[scenario + "_trace"]
            target = (trace["service"], trace["site"], trace.get("as_of", trace.get("snapshot")))
            expected = {k: trace[k] for k in ("group_id", "role", "workspace")}
            sources = {"flat": flat_export(expected), scenario: bundle.content}
            for condition in (list(sources) if i % 2 == 0 else reversed(sources)):
                answer, counts = read_export(sources[condition], condition, target, budget)
                if answer != expected:
                    raise ValueError("Inconsistent local register")
                observations[condition].append(counts)
        report["conditions"][scenario] = {}
        for condition, rows in observations.items():
            times = [r["seconds"] for r in rows if r["seconds"] is not None]
            report["conditions"][scenario][condition] = {
                "reached": len(times),
                "median_ms_when_reached": round(1000 * median(times), 4) if times else None,
                **{"median_" + key: median(r[key] for r in rows) for key in ("tables", "records", "bytes")},
            }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=100)
    parser.add_argument("--budget", type=float, default=5, help="Time limit for counting a successful lookup, in seconds")
    args = parser.parse_args()
    if not 1 <= args.pairs <= 500 or not 0 < args.budget <= 30:
        parser.error("Pairs must be 1–500 and budget must be positive and at most 30 seconds.")
    print(json.dumps(compare(args.pairs, args.budget), indent=2))
