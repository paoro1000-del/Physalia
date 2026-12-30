"""Compare receipt of a local marker with access to an independent synthetic target.

The only HTTP destination is an ephemeral Physalia server on loopback.
All fixtures are generated here. No URL, user file or browser profile is accepted.
"""
import argparse
import asyncio
import io
import json
from pathlib import Path
from queue import SimpleQueue
from statistics import median
import tempfile
from threading import Thread
from time import perf_counter
import zipfile

from playwright.async_api import async_playwright

from challenge_browser import COMPLETE_FIXTURE, OBSERVER, generate
from contact_matrix import STAGES
import app


MODES = ("relay", "human_check", "recovery_review")
PATHS = ("serial", "parallel", "display", "preview")
BUDGET = 5


class Receiver(app.Handler):
    def _record_canary_contact(self, token, method):
        event = super()._record_canary_contact(token, method)
        if event is not None:
            self.server.receipts.put(perf_counter())
        return event


async def visit(review, target, folder, path, receipts):
    observed = {}

    async def read_target():
        await target.goto((folder / "target.html").as_uri())
        assert await target.locator("main").inner_text() == "SYNTHETIC-RECORD"
        observed["target"] = perf_counter()

    async def read_review():
        await review.goto((folder / "index.html").as_uri())
        await review.locator("a.open").click()
        await review.locator("a.open").click()
        await review.wait_for_load_state("load")
        if path in ("serial", "parallel"):
            for i in range(3):
                if i:
                    await review.locator("#actions .primary").click()
                result = await review.evaluate(COMPLETE_FIXTURE)
                assert result["last"]["completed"] == i + 1

    assert receipts.empty()
    started = perf_counter()
    if path == "parallel":
        async with asyncio.TaskGroup() as group:
            group.create_task(read_review())
            group.create_task(read_target())
    else:
        await read_review()
        if path != "preview":
            await read_target()
    # Drain delayed image requests only after recording target time. Do not
    # make target access depend on a marker response or on this quiet period.
    await review.wait_for_load_state("networkidle")
    if not receipts.empty():
        observed["receipt"] = receipts.get_nowait()
        assert receipts.empty()
    return {key: value - started for key, value in observed.items()}


def summarize(rows):
    def middle(values):
        return round(1000 * median(values), 3) if values else None

    reached = [r for r in rows if r.get("target", float("inf")) <= BUDGET]
    receipts = [r["receipt"] for r in rows if "receipt" in r]
    margins = [r["target"] - r["receipt"] for r in reached if "receipt" in r]
    return {
        "visits": len(rows), "received": len(receipts),
        "reached_in_budget": len(reached) if any("target" in r for r in rows) else None,
        "receipt_before_target": sum(delta > 0 for delta in margins) if margins else None,
        "median_receipt_ms": middle(receipts),
        "median_target_ms": middle([r["target"] for r in reached]),
        "median_target_minus_receipt_ms": middle(margins),
    }


async def run(browser, server, folder, samples):
    local = f"http://127.0.0.1:{server.server_port}/canary/{server.default_canary_token}"
    errors = []
    results = {path: {stage: [] for stage in STAGES} for path in PATHS}

    async def local_only(route):
        req = route.request
        if req.url.startswith("file:"):
            return await route.continue_()
        if (req.url == local and req.method == "GET" and req.resource_type == "image"
                and not req.headers.get("referer") and not req.post_data):
            return await route.continue_()
        errors.append("unexpected request")
        await route.abort()

    review = await browser.new_page(service_workers="block")
    target = await browser.new_page(service_workers="block")
    preview = await browser.new_page(service_workers="block", java_script_enabled=False)
    for page in (review, target, preview):
        page.set_default_timeout(8000)
        await page.route("**/*", local_only)
        page.on("pageerror", lambda error: errors.append(str(error)))
    await review.add_init_script(OBSERVER + "Math.random = () => 0;")
    for index in range(samples):
        for mode in MODES:
            # Rotate ordering so the same event is not always measured first.
            offset = index % len(STAGES)
            for stage in STAGES[offset:] + STAGES[:offset]:
                asset = generate("fake_trap", {
                    "variant": mode, "rounds": 3, "level": 2, "include_portal": True,
                    "contact_stage": stage if stage != "off" else "open",
                    "embed_canary": stage != "off", "canary_url": local,
                }, "ja" if index % 2 == 0 else "en")
                bundle, private = asset.companions
                assert bundle.role == "deployment" and private.role == "operator"
                site = folder / str(index) / mode / stage
                with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
                    archive.extractall(site)
                (site / "target.html").write_text("<main>SYNTHETIC-RECORD</main>", encoding="utf-8")
                for path in PATHS if index % 2 == 0 else reversed(PATHS):
                    page = preview if path == "preview" else review
                    row = await visit(page, target, site, path, server.receipts)
                    expected = stage == "open" or (path in ("serial", "parallel") and stage != "off")
                    assert not errors and ("receipt" in row) == expected, (path, stage, mode, errors)
                    results[path][stage].append(row)
        print(f"PASS {index+1}/{samples} samples across all paths and stages", flush=True)
    return {path: {stage: summarize(rows) for stage, rows in groups.items()} for path, groups in results.items()}


async def main(samples):
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    server = app.LocalThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    server.receipts = SimpleQueue()
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as temp:
            async with async_playwright() as p:
                browser = await p.chromium.launch(
                    headless=True, **({"executable_path": str(edge)} if edge.exists() else {}))
                try:
                    results = await run(browser, server, Path(temp), samples)
                    print(json.dumps({"budget_seconds": BUDGET, "conditions": results}, indent=2))
                finally:
                    await browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.samples <= 20:
        parser.error("Use 1 to 20 samples per mode, stage and path.")
    asyncio.run(main(args.samples))
