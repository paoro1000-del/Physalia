"""Verify contact timing along local, synthetic paths, with every GET intercepted.

The counts test the wiring of optional monitoring. They cannot estimate how
often a real person or agent would enter, attempt or complete a challenge.
"""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import tempfile
import zipfile

from playwright.sync_api import sync_playwright

from challenge_browser import COMPLETE_FIXTURE, OBSERVER, VARIANTS, generate


MARKER = "https://fixture.example.invalid/review?case=matrix"
STAGES = ("off", "open", "first_action", "first_pass", "complete")
VISITS = ("history", "queue_only", "no_script", "exit", "touch", "one_round", "complete")
EXPECTED = {
    "off": set(),
    "open": {"no_script", "exit", "touch", "one_round", "complete"},
    "first_action": {"touch", "one_round", "complete"},
    "first_pass": {"one_round", "complete"},
    "complete": {"complete"},
}


def visit(page, index, action):
    page.goto(index.as_uri())
    if action == "history":
        page.locator("a.history").first.click()
        assert page.locator("article dd").count() == 3
        assert page.locator("img, script, .open").count() == 0
        page.locator("a").click()
        assert page.url == index.as_uri()
        return
    page.locator("a.open").click()
    if action == "queue_only":
        return
    page.locator("a.open").click()
    if action == "no_script":
        assert page.locator("#stage button").count() == 0
        return
    page.locator("#stage h2").wait_for()
    if action == "exit":
        page.locator("#actions .subtle").click()
    elif action == "touch":
        page.locator("#stage button:enabled").first.click()
    else:
        assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "passed"
        if action == "complete":
            page.locator("#actions .primary").click()
            assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "complete"
            return
    page.keyboard.press("Escape")
    assert page.evaluate("reviews.at(-1).event") == "exit"


def run(browser, modes, languages):
    requests, errors = [], []
    counts = {stage: Counter() for stage in STAGES}
    total = 0

    def intercept(route):
        request = route.request
        if request.url.startswith("file:"):
            return route.continue_()
        requests.append((request.url, request.method, request.resource_type,
                         request.headers.get("referer"), request.post_data))
        route.fulfill(status=204, headers={"Cache-Control": "no-store"})

    pages = {enabled: browser.new_page(java_script_enabled=enabled, service_workers="block")
             for enabled in (True, False)}
    for page in pages.values():
        page.route("**/*", intercept)
        page.set_default_timeout(8000)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.add_init_script(OBSERVER + "Math.random = () => 0;")
    for language in languages:
        for mode in modes:
            for stage in STAGES:
                settings = dict(variant=mode, rounds=2, level=2, include_portal=True,
                                canary_url=MARKER, embed_canary=stage != "off",
                                contact_stage=stage if stage != "off" else "open")
                bundle, private = generate("fake_trap", settings, language).companions
                assert bundle.role == "deployment" and private.role == "operator"
                with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(io.BytesIO(bundle.content)) as site:
                    site.extractall(temp)
                    for action in VISITS:
                        page = pages[action != "no_script"]
                        requests.clear()
                        visit(page, Path(temp) / "index.html", action)
                        # Wait for pending image requests before counting or
                        # starting another visit. No remote server is involved.
                        page.wait_for_load_state("networkidle")
                        expected = [(MARKER, "GET", "image", None, None)] if action in EXPECTED[stage] else []
                        assert not errors and requests == expected, (language, mode, stage, action, requests, errors)
                        total += 1
                        counts[stage][action] += len(requests)
            print(f"PASS {language}/{mode}, {total} visits so far", flush=True)
    for page in pages.values():
        page.close()
    print(json.dumps({"visits": total, "intercepted": counts}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", nargs="+", choices=tuple(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--languages", nargs="+", choices=("ja", "en"), default=["ja", "en"])
    args = parser.parse_args()
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, **({"executable_path": str(edge)} if edge.exists() else {}))
        try:
            run(browser, args.variants, args.languages)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
