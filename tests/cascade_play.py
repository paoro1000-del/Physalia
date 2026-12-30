"""Exercise local gravity games with simple play styles and paired queues.

Run separately from CI. Only generated fixtures are opened. No user input,
arbitrary URLs, or external requests are used. Counts describe game mechanics.
"""
import argparse
import json
from pathlib import Path
import random
import tempfile

from playwright.sync_api import sync_playwright

from challenge_browser import OBSERVER, open_fixture


def fixture(mode, level, seed):
    """Make both games deal the same symbols, including refills after long runs."""
    deck, shifts = random.Random(f"deck/{seed}"), random.Random(f"shift/{seed}")
    samples, order = [], []
    colors = level + 1
    # In Moving lanes, the first direction is chosen before the initial
    # shuffle. Subsequent shifts are drawn after each possible refill.
    moving = mode == "relay" and level > 1
    if moving:
        samples.append(shifts.random())
    for turn in range(54):
        if len(order) - turn < 3:
            batch = list("◆●▲✚"[:colors] * 3)
            for i in range(len(batch) - 1, 0, -1):
                samples.append(deck.random())
                j = int(samples[-1] * (i + 1))
                batch[i], batch[j] = batch[j], batch[i]
            order.extend(batch)
        if moving and turn:
            samples.append(shifts.random())
    return samples, order


def play(page, level, seed, style, mode):
    samples, order = fixture(mode, level, seed)
    page.evaluate("""samples => {
        let position = 0;
        window.defaultRandom ??= Math.random;
        Math.random = () => samples[position++] ?? window.defaultRandom();
        document.querySelector('#actions .subtle').click();
    }""", samples)
    choices = random.Random(seed)
    assigned = {}
    offset = 0
    columns = page.locator(".well button")
    # Before a pass at most 11 removed tokens plus 42 occupied cells.
    for step in range(1, 54):
        preview = page.locator(".chip").all_text_contents()
        assert preview == order[step-1:step+2], (mode, level, seed, step, preview)
        next_token = preview[0]
        if style in ("group", "track"):
            column = (assigned.setdefault(next_token, len(assigned)) + offset) % 6
            if style == "track":
                arrow, distance = page.locator(".shift b").text_content().split()
                assert arrow in ("←", "→") and distance in ("1", "2")
                offset += int(distance) * (1 if arrow == "→" else -1)
            elif columns.nth(column).is_disabled():
                column = columns.evaluate_all("items => items.findIndex(b => !b.disabled)")
        else:
            free = columns.evaluate_all("items => items.flatMap((b,i) => b.disabled ? [] : [i])")
            column = choices.choice(free)
        columns.nth(column).click()
        event = page.evaluate("reviews.at(-1).event")
        if event in ("passed", "retry"):
            assert (event == "passed") == (page.locator(".well").count() == 0)
            if style == "track" or (style == "group" and mode == "cascade"):
                assert event == "passed" and step == 3 * (1 + level)
            if event == "passed":
                page.locator("#actions .primary").click()
            return step, event
    raise AssertionError("Game did not pass or fill the board within its move bound")


def run(pairs, folder, mode):
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, **({"executable_path": str(edge)} if edge.exists() else {}))
        try:
            page = browser.new_page(offline=True)
            page.set_default_timeout(5000)
            page.add_init_script(OBSERVER)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: errors.append("network") if not r.url.startswith("file:") else None)
            for level in (1, 2, 3):
                open_fixture(page, folder, mode, "ja", level, 0)
                for index in range(pairs):
                    width = (320, 390, 1024)[index % 3]
                    page.set_viewport_size({"width": width, "height": 740})
                    seed = 65537 * (index + 1)
                    styles = ("group", "track", "random") if mode == "relay" else ("group", "random")
                    for style in styles:
                        moves, result = play(page, level, seed, style, mode)
                        assert not errors, errors[:1]
                        print(json.dumps(dict(mode=mode, level=level, seed=seed, width=width, style=style,
                                              moves=moves, result=result)), flush=True)
                page.locator("#exit").click()
                assert page.evaluate("reviews.at(-1).event") == "exit"
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=10)
    parser.add_argument("--mode", choices=("cascade", "relay"), default="cascade")
    args = parser.parse_args()
    if not 1 <= args.pairs <= 200:
        parser.error("--pairs must be 1–200 per difficulty")
    with tempfile.TemporaryDirectory() as temp:
        run(args.pairs, Path(temp), args.mode)
