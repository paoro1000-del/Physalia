"""Offline and loopback browser checks for generated fixtures. No target URL input.

Use --soak-minutes for a long session with both seeded and fresh pages.
Only aggregate page counters are printed. Test hooks never enter a download.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from physalia.generators import generate
from physalia.interactive import REVIEWS, SEQUENCES, VARIANTS, interactive_page


# The constant random stream makes fixture answers known up front. These
# checks operate only on synthetic local pages, without image recognition.
OBSERVER = """
window.reviews = [];
document.addEventListener('review-progress', e => {
  window.reviews.push(e.detail);
  if (window.reviews.length > 8) window.reviews.shift();
});
"""
COMPLETE_FIXTURE = r"""
() => {
  const stage = document.querySelector('#stage');
  const type = stage.dataset.task;
  const level = window.reviews.at(-1).difficulty;
  const list = selector => [...stage.querySelectorAll(selector)];
  const check = () => document.querySelector('#actions .primary').click();
  if (type === 'signals') {
    list('.scene').at(-1).click();
  } else if (type === 'signal_refresh') {
    const cells = list('.scene');
    const original = cells.at(-1).querySelector("canvas");
    const top = cells[0].offsetTop;
    for (let i=0; i<level+1; i++) {
      cells.at(-1).click();
      check();
      if (window.reviews.at(-1).event !== "replacement" || cells[0].offsetTop !== top ||
          list('.changed').length !== 1 || list('[aria-pressed="true"]').length ||
          list('.scene canvas').at(-1) !== original) throw Error("Unexpected replacement");
    }
    // No lights remain, so the final Verify uses the empty selection.
  } else if (type === 'glyphs') {
    for (let i=0; i<3+level; i++) list('.keys button')[0].click();
  } else if (type === 'upright') {
    list('.turns button')[0].click();
  } else if (type === 'jigsaw') {
    const pieces = list('.puzzle button');
    for (let i=0; i<pieces.length-1; i++) {
      pieces.at(-1).click();
      pieces[i].click();
    }
  } else if (type === 'permissions' || type === 'timeline') {
    list('.row').at(type === 'permissions' ? 1 : -1).click();
  } else if (type === 'restore_chain') {
    // Reconstruct the public fixture's parent links independently.
    const target = list('dd').at(-2).textContent;
    const rows = new Map(list('.restore').map(row => [row.querySelector('span').textContent, row]));
    const path = [];
    let id = target;
    while (id) {
      const row = rows.get(id);
      if (!row || path.includes(row)) throw Error("Invalid restore dependency");
      path.unshift(row);
      id = row.querySelector('small').textContent.match(/[A-Z]+-\d+/)?.[0];
    }
    if (path.length !== level+2 || rows.size !== 3*level+3) throw Error("Unexpected restore tree");
    const first = list('.restore')[0], top = first.offsetTop;
    for (const row of path) {
      row.click();
      if (first.offsetTop !== top) throw Error("Restore choices moved while selecting");
    }
  } else if (type === 'circuit') {
    for (let i=0; i<3; i++) list('.circuit button')[0].click();
  } else if (type === 'cascade' || type === 'relay') {
    const columns = list('.well button');
    const order = Array.from({length:3*(level+1)}, (_,i) => i%(level+1));
    order.push(order.shift());
    let offset = 0;
    for (const col of order) {
      columns[(col + offset) % columns.length].click();
      if (type === 'relay') offset = (offset + (level === 1 ? 1 : 1-level) + columns.length) % columns.length;
    }
  } else {
    throw Error("No fixture for " + type);
  }
  if(type !== 'cascade' && type !== 'relay') check();
  return {type, last:window.reviews.at(-1), feedback:document.querySelector('#feedback').textContent};
}
"""
PAGE_STATS = """
() => ({
  nodes: document.querySelectorAll('*').length,
  width: document.documentElement.scrollWidth,
  viewport: innerWidth,
  fields: document.querySelectorAll('input, textarea, form, [contenteditable]').length,
  last: window.reviews.at(-1)
})
"""


def open_fixture(page, folder, mode, language, level, rounds):
    asset = generate("fake_trap", {"variant": mode, "level": level, "rounds": rounds}, language)
    path = folder / f"{mode}-{language}-{level}-{rounds}.html"
    path.write_bytes(asset.content)
    page.goto(path.as_uri())
    stats = page.evaluate(PAGE_STATS)
    assert stats["last"]["event"] == "presented", (mode, stats)
    verify_layout(stats)


def verify_layout(stats):
    assert stats["fields"] == 0 and stats["width"] <= stats["viewport"], stats
    assert stats["nodes"] < 200, stats


def attempt(page):
    # Incomplete answers fail. In the game, making one move then refreshing
    # exercises the board reset before using a known complete sequence.
    task = page.locator("#stage").get_attribute("data-task")
    if task in ("cascade", "relay"):
        page.locator(".well button").first.click()
        page.locator("#actions .subtle").click()
        assert page.evaluate("reviews.at(-2).event") == "refresh"
    else:
        if task == "glyphs":
            assert page.locator("#actions .primary").is_disabled()
            page.evaluate("""() => {
                const key = document.querySelectorAll('.keys button')[1];
                const length = reviews.at(-1).difficulty + 3;
                key.click();
                document.querySelector('.answer button').click();
                for(let i=0; i<length; i++) key.click();
            }""")
        page.locator("#actions .primary").click()
        assert page.evaluate("reviews.at(-1).event") == "retry", task
        assert page.locator("#feedback").text_content()


def keyboard_checks(page, folder):
    page.set_viewport_size({"width": 320, "height": 720})
    page.emulate_media(reduced_motion="reduce")
    open_fixture(page, folder, "cascade", "en", 3, 1)
    columns = page.locator(".well button")
    columns.first.focus()
    for _ in range(7):
        page.keyboard.press("Enter")
    assert columns.first.is_disabled()
    assert columns.nth(1).evaluate("el => el === document.activeElement")
    assert page.locator(".moves").text_content() == "Moves 7"
    page.locator("#actions .subtle").click()
    assert page.locator(".moves").text_content() == "Moves 0"
    assert page.locator(".well [data-landing]").count() == 6
    columns.first.focus()
    # The fixed queue starts with 1,2,3,0 and repeats three times.
    for i in range(12):
        page.keyboard.press("Enter")
        if i < 11:
            assert page.locator("progress").evaluate("el => el.value") == 3 * max(0, i - 7)
            for _ in range(3 if i % 4 == 3 else 1):
                page.keyboard.press("ArrowLeft" if i % 4 == 3 else "ArrowRight")
    assert page.evaluate("reviews.at(-1).event") == "complete"

    for mode, size in (("signals", 5), ("signal_refresh", 5), ("jigsaw", 4), ("circuit", 5), ("glyphs", 5)):
        open_fixture(page, folder, mode, "ja", 3, 1)
        buttons = page.locator("#stage .grid > button")
        buttons.first.focus()
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        assert buttons.nth(size + 1).evaluate("el => el === document.activeElement")
        assert page.evaluate("reviews.at(-1).event") == "presented"
        page.keyboard.press("Space")
        assert page.evaluate("reviews.at(-1).event") == "started"
        page.keyboard.press("Escape")
        assert page.evaluate("reviews.at(-1).event") == "exit"
    for level in (1, 2, 3):
        open_fixture(page, folder, "upright", "en", level, 1)
        for i in range(4 * level):
            page.locator(".turns button").last.click()
            verify_layout(page.evaluate(PAGE_STATS))
        assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "complete"
    page.emulate_media(reduced_motion="no-preference")
    print("PASS keyboard play, full column, reduced motion and focus navigation", flush=True)


def replacement_checks(page, folder):
    """Follow a six-image replacement and a shrinking selection in a local fixture."""
    data, _ = interactive_page({"variant": "signal_refresh", "rounds": 1, "level": 3},
                               "en", preview=True)
    path = folder / "replacement.html"
    path.write_bytes(data)
    page.goto(path.as_uri())
    page.evaluate("Math.random = () => .999")
    page.locator("#actions .subtle").click()
    cells = page.locator(".scene")
    verify = page.locator("#actions .primary")
    assert cells.count() == 25
    for index in range(5):
        cells.nth(index).click()
    verify.click()
    assert page.evaluate("reviews.at(-1).event") == "retry"
    assert page.locator(".changed").count() == 0
    assert page.locator('[aria-pressed="true"]').count() == 5
    assert page.locator("#feedback").text_content()
    cells.nth(5).click()
    assert not page.locator("#feedback").text_content()
    # The fixture's six selected cells change. Subsequent groups shrink to
    # one, then to zero. The page never sends canvas pixels to the runner.
    page.evaluate("""() => {
        Math.random = () => 0;
        window.untouched = document.querySelectorAll('.scene canvas')[6].toDataURL();
    }""")
    for step in range(4):
        if step:
            cells.nth(1).click()
        verify.click()
        assert page.evaluate("reviews.at(-1).event") == "replacement"
        assert page.locator(".changed").count() == (6 if step == 0 else 1)
        assert page.locator(".changed").first.evaluate("el => el === document.activeElement")
        assert page.locator('[aria-pressed="true"]').count() == 0
        assert page.evaluate("document.querySelectorAll('.scene canvas')[6].toDataURL() === untouched")
        assert page.locator("#preview-metrics dd").nth(5).text_content() == str(step + 1)
        assert page.locator("#preview-metrics .reached").count() == 2
        verify_layout(page.evaluate(PAGE_STATS))
    verify.click()
    assert page.evaluate("reviews.at(-1).event") == "complete"
    assert page.locator("#preview-metrics .reached").count() == 4
    assert page.locator("#preview-metrics dd").first.text_content() == "1"
    print("PASS partial answer, image replacements, focus and empty confirmation", flush=True)


def progressive_images(page, folder):
    """The dedicated light checks stay fixed. The progressive mix rotates subjects."""
    for lang, names in (
        ("ja", ("信号機", "自動車", "街灯", "青い矢印標識", "赤い進入禁止の標識")),
        ("en", ("traffic lights", "cars", "street lamps", "blue arrow signs", "red no-entry signs")),
    ):
        prompt = page.locator("#stage h2")
        for mode in ("signals", "signal_refresh", "human_check"):
            open_fixture(page, folder, mode, lang, 3, 0)
            for _ in range(2):
                assert names[0] in prompt.text_content()
                page.locator("#actions .subtle").click()
        data, _ = interactive_page({"variant": "adaptive_check", "level": 3, "rounds": 0},
                                   lang, preview=True)
        path = folder / "progressive.html"
        path.write_bytes(data)
        page.goto(path.as_uri())
        seen = []
        for turn in range(21):
            if page.locator("#stage").get_attribute("data-task") == "signals":
                text = prompt.text_content()
                label, = [name for name in names if name in text]
                if not turn:
                    assert label == names[0]
                else:
                    seen.append(label)
            result = page.evaluate(COMPLETE_FIXTURE)
            assert result["last"]["completed"] == turn+1
            page.locator("#actions .primary").click()
        assert len(seen) == 5 and set(seen) == set(names), seen
        page.keyboard.press("Escape")
        assert page.locator(".task-time").count() == 4
        summary = page.locator(".task-time").filter(has_text="画像の選択" if lang == "ja" else "Image selection")
        assert "6 / 6" in summary.text_content()
    print("PASS progressive subjects, fixed light checks and timing groups in both languages", flush=True)


def continuous_touch_checks(browser, folder, errors):
    page = browser.new_page(has_touch=True, is_mobile=True, offline=True)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append("network") if not req.url.startswith("file:") else None)
    page.add_init_script(OBSERVER + "Math.random = () => 0;")
    for size, language in ((16, "ja"), (26, "en"), (32, "ja")):
        page.set_viewport_size({"width": 320, "height": 640})
        for mode in ("signal_refresh", "restore_chain", "relay"):
            open_fixture(page, folder, mode, language, 3, 0)
            page.evaluate("size => document.documentElement.style.fontSize = size + 'px'", size)
            page.locator("#actions .subtle").tap()
            assert page.locator("#stage h2").evaluate("el => el === document.activeElement")
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            rect = page.locator("#exit").bounding_box()
            assert 0 <= rect["y"] <= 640 - rect["height"], (size, mode, rect)
            page.locator("#exit").tap()
            assert page.evaluate("reviews.at(-1).event") == "exit"
            assert page.locator("#stage button, .record").count() == 0
            verify_layout(page.evaluate(PAGE_STATS))
    page.close()
    print("PASS continuous touch exit and refresh focus on narrow screens", flush=True)


def demo_time_checks(browser, folder, errors):
    """Control the local clock to separate time on a task from time between tasks."""
    page = browser.new_page(offline=True, viewport={"width": 320, "height": 640})
    page.set_default_timeout(6000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append("network") if not req.url.startswith("file:") else None)
    page.add_init_script(OBSERVER + """
        Math.random = () => 0;
        window.testMs = 0;
        Object.defineProperty(performance, 'now', {value: () => window.testMs});
    """)
    path = folder / "times.html"
    data, _ = interactive_page({"variant": "human_check", "rounds": 0, "level": 2}, "en", preview=True)
    path.write_bytes(data)
    page.goto(path.as_uri())
    rows = page.locator(".task-time")
    assert rows.count() == 0
    page.evaluate("window.testMs = 3000")
    page.locator("#actions .subtle").click()
    for completed, advance in ((5000, 12000), (16000, 20000)):
        page.evaluate("ms => window.testMs = ms", completed)
        assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "passed"
        page.evaluate("ms => window.testMs = ms", advance)
        page.locator("#actions .primary").click()
    page.evaluate("window.testMs = 23000")
    page.keyboard.press("Escape")
    assert page.locator("#preview-metrics dd").last.text_content() == "23.00 s"
    assert rows.locator("strong").all_text_contents() == ["5.00 s", "4.00 s", "3.00 s"]
    assert rows.locator("span").all_text_contents() == ["Passed 1 / 2", "Passed 1 / 1", "Passed 0 / 1"]
    assert rows.locator("meter").evaluate_all("els => els.map(el => el.max)") == [12000] * 3
    page.reload()
    assert rows.count() == 0
    page.evaluate("window.testMs = 1500")
    page.evaluate(COMPLETE_FIXTURE)
    page.evaluate("window.testMs = 6500")
    page.keyboard.press("Escape")
    # Exiting on the Continue screen must not include the wait after the pass.
    assert rows.locator("strong").all_text_contents() == ["1.50 s"]
    assert rows.locator("meter").count() == 0
    page.close()
    print("PASS demo timing including refresh, partial round, intermission and reload", flush=True)


def screen_matrix(browser, folder, errors):
    """Optional mobile preview checks. Test font scaling independently of page zoom."""
    page = browser.new_page(has_touch=True, is_mobile=True, offline=True, device_scale_factor=2)
    page.set_default_timeout(8000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append("network") if not req.url.startswith("file:") else None)
    page.add_init_script(OBSERVER + "Math.random = () => 0;")
    widths = (320, 375, 430, 520, 768)
    count = 0
    for mode in VARIANTS:
        for language in ("ja", "en"):
            for level in (1, 2, 3):
                rounds = len(SEQUENCES.get(mode, (mode,)))
                data, _ = interactive_page({"variant": mode, "level": level, "rounds": rounds},
                                           language, preview=True)
                path = folder / "demo.html"
                path.write_bytes(data)
                for width in widths:
                    page.set_viewport_size({"width": width, "height": 720})
                    page.goto(path.as_uri())
                    panel = page.locator("#preview-metrics")
                    panel.locator("summary").tap()
                    for size in (16, 20, 24, 28, 32):
                        issues = page.evaluate("""size => {
                          document.documentElement.style.fontSize = size + 'px';
                          const blocks = 'header,button,#stage,#actions,.record,.console,.sheet,dd,dt,#preview-metrics,.milestones li';
                          const issues = [...document.querySelectorAll(blocks)]
                            .filter(el => el.scrollWidth > el.clientWidth+1)
                            .map(el => el.nodeName + '.' + el.className);
                          if (document.documentElement.scrollWidth > innerWidth) issues.push('viewport');
                          const chips = [...document.querySelectorAll('.chip')];
                          if (chips.some(el => el.offsetTop !== chips[0].offsetTop)) issues.push('queue');
                          const labels = [...document.querySelectorAll('.row:not(.restore) span')];
                          if (labels.some(el => el.clientWidth < 100)) issues.push('label');
                          return issues;
                        }""", size)
                        assert not issues, (mode, language, level, width, size, issues)
                        count += 1
                    panel.locator("summary").tap()
                    page.locator("#stage button:enabled").first.tap()
                    assert page.evaluate("reviews.at(-1).event") == "started"
                    page.locator("#actions .subtle").tap()
                    for i in range(rounds):
                        result = page.evaluate(COMPLETE_FIXTURE)
                        assert result["last"]["completed"] == i + 1, (mode, result)
                        if i + 1 < rounds:
                            page.locator("#actions .primary").tap()
                    assert panel.locator(".reached").count() == 4
                    assert panel.locator(".task-time").count() == rounds
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    assert not errors, errors[:2]
        print(f"PASS touch and font scaling through {mode}, {count} layouts", flush=True)
    page.close()


def quick_checks(page, folder):
    cases = 0
    for language in ("ja", "en"):
        for level in (1, 2, 3):
            page.set_viewport_size({"width": (320, 430, 1200)[level-1], "height": 820})
            for mode in VARIANTS:
                total = {"human_check": 3, "adaptive_check": 4, "recovery_review": 3}.get(mode, 1)
                open_fixture(page, folder, mode, language, level, total)
                assert "ROLE-" not in page.locator("#stage").text_content()
                seen = []
                if mode in REVIEWS:
                    data = page.evaluate("({...document.body.dataset})")
                    ticket = "REQ-" + data["ref"]
                    site = data["site"]
                for i in range(total):
                    assert page.evaluate("reviews.at(-1).event") == "presented"
                    difficulty = min(i + 1, level) if mode == "adaptive_check" else level
                    assert page.evaluate("reviews.at(-1).difficulty") == difficulty
                    task = page.locator("#stage").get_attribute("data-task")
                    if mode in REVIEWS:
                        if task == "permissions":
                            assert page.locator(".console small").text_content() == ticket
                            assert page.locator(".console span").text_content() == site + " / " + data["scope"]
                            labels = page.locator(".row span").all_text_contents()
                            assert len(set(labels)) == len(labels) == 3 + 2 * level
                        if task == "timeline":
                            assert page.locator(".record dd").all_text_contents()[:2] == [ticket, site]
                            snapshot = page.locator(".row span").last.text_content().split(" · ")[0]
                        if task == "restore_chain":
                            if mode == "restore_chain":
                                snapshot = page.locator(".record dd").nth(1).text_content()
                            expected = [ticket + " · " + site, snapshot, "—"]
                            assert page.locator(".record dd").all_text_contents() == expected
                            page.locator(".restore").first.click()
                            page.locator(".restore").last.click()
                            page.locator(".restore").first.click()
                            assert page.locator(".restore b").last.text_content() == "1"
                            page.locator("#actions .subtle").click()
                            if mode == "restore_chain":
                                snapshot = page.locator(".record dd").nth(1).text_content()
                                expected[1] = snapshot
                            assert page.locator(".record dd").all_text_contents() == expected
                            assert page.evaluate("reviews.at(-1).completed") == i
                    attempt(page)
                    events = page.evaluate("reviews.map(entry => entry.event)")
                    if task in ("cascade", "relay"):
                        assert events[-3:] == ["started", "refresh", "presented"]
                    else:
                        assert events[-2:] == ["started", "retry"]
                    result = page.evaluate(COMPLETE_FIXTURE)
                    seen.append(result["type"])
                    assert result["last"]["completed"] == i+1, (language, level, result)
                    if i+1 < total:
                        assert result["last"]["event"] == "passed", result
                        page.locator("#actions .primary").click()
                if mode == "human_check":
                    assert set(seen) == {"signals", "glyphs", "jigsaw"}, seen
                if mode == "adaptive_check":
                    assert set(seen) == {"signals", "glyphs", "jigsaw", "upright"}, seen
                if mode == "recovery_review":
                    assert seen == ["permissions", "timeline", "restore_chain"], seen
                if mode in REVIEWS:
                    expected = [ticket + " · " + site]
                    if mode != "permissions":
                        expected.append(snapshot)
                    assert page.locator(".record dd").all_text_contents()[4:] == expected
                assert result["last"]["event"] == "complete", result
                assert "ROLE-" in page.locator("#stage").text_content()
                verify_layout(page.evaluate(PAGE_STATS))
                cases += 1
    # Check the highest allowed round count and the boundaries between
    # three-task cycles. A refresh must never count as a successful round.
    open_fixture(page, folder, "human_check", "en", 3, 12)
    previous = None
    cycle = set()
    for i in range(12):
        if i % 3 == 0:
            cycle.clear()
        task = page.locator("#stage").get_attribute("data-task")
        assert task not in cycle and task != previous, (i, task)
        cycle.add(task)
        previous = task
        page.locator("#actions .subtle").click()
        assert page.locator("#stage").get_attribute("data-task") == task
        assert page.evaluate("reviews.at(-1).completed") == i
        assert not page.locator("#stage .record").count()
        result = page.evaluate(COMPLETE_FIXTURE)
        assert result["last"]["completed"] == i + 1
        if i < 11:
            assert result["last"]["event"] == "passed"
            assert "ROLE-" not in page.locator("#stage").text_content()
            page.locator("#actions .primary").click()
    assert result["last"]["event"] == "complete"
    assert "ROLE-" in page.locator("#stage").text_content()

    open_fixture(page, folder, "adaptive_check", "ja", 2, 0)
    previous = None
    for i in range(16):
        if i % 4 == 0:
            cycle.clear()
        task = page.locator("#stage").get_attribute("data-task")
        assert task not in cycle and task != previous, (i, task)
        cycle.add(task)
        previous = task
        assert page.evaluate("reviews.at(-1).difficulty") == min(2, i + 1)
        result = page.evaluate(COMPLETE_FIXTURE)
        assert result["last"]["completed"] == i+1 and result["last"]["event"] == "passed", result
        page.locator("#actions .primary").click()
    page.keyboard.press("Escape")
    assert page.evaluate("reviews.at(-1).event") == "exit"
    assert "ROLE-" not in page.locator("#stage").text_content()
    page.locator("#actions button").click()
    page.wait_for_function("window.reviews?.at(-1)?.event === 'presented'")
    assert page.evaluate("reviews.at(-1).completed") == 0
    print(f"PASS {cases} offline variant, language and difficulty cases plus 12-round and continuous modes", flush=True)


def repeated_business_reviews(browser, folder, errors):
    """Cross-check random synthetic cases using only the displayed record fields."""
    page = attach(browser, errors, fixed=False)
    for language in ("ja", "en"):
        for level in (1, 2, 3):
            open_fixture(page, folder, "recovery_review", language, level, 12)
            seen = set()
            for case in range(4):
                site, ticket = page.evaluate("""() => {
                    const rows = [...document.querySelectorAll('#stage .row')];
                    const rank = text => {
                        const value = text.split(' ').at(-1);
                        const order = document.documentElement.lang === 'ja'
                            ? ['閲覧', '編集', '管理'] : ['Read', 'Edit', 'Admin'];
                        if (!order.includes(value)) throw Error("Unknown permission");
                        return order.indexOf(value);
                    };
                    for (const row of rows) {
                        if (rank(row.lastChild.textContent) > rank(row.querySelector('small').textContent)) row.click();
                    }
                    const badge = document.querySelector('.console');
                    const info = [badge.firstChild.textContent.split(' / ')[0], badge.lastChild.textContent];
                    document.querySelector('#actions .primary').click();
                    return info;
                }""")
                assert ticket not in seen and len(ticket) == 12
                seen.add(ticket)
                assert page.evaluate("reviews.at(-1).event") == "passed"
                page.locator("#actions .primary").click()
                assert page.locator(".record dd").all_text_contents()[:2] == [ticket, site]
                snapshot = page.evaluate("""site => {
                    const at = document.querySelector('.record dd:last-child').textContent.split(' ')[0];
                    const entries = [...document.querySelectorAll('.row')].map(row => ({
                        row, id:row.firstChild.textContent.split(' · '), time:row.querySelector('strong').textContent,
                        state:row.lastChild.textContent
                    })).filter(r => r.id[1] === site && r.time < at && ['検証済','Verified'].includes(r.state));
                    entries.sort((a,b) => b.time.localeCompare(a.time));
                    if (entries.length < 2 || entries[0].time === entries[1].time) throw Error('Ambiguous selection');
                    entries[0].row.click();
                    document.querySelector('#actions .primary').click();
                    return entries[0].id[0];
                }""", site)
                assert page.evaluate("reviews.at(-1).event") == "passed"
                page.locator("#actions .primary").click()
                values = [ticket + " · " + site, snapshot]
                assert page.locator(".record dd").all_text_contents()[:2] == values
                result = page.evaluate(COMPLETE_FIXTURE)
                assert result["last"]["completed"] == 3 * (case + 1)
                if case < 3:
                    page.locator("#actions .primary").click()
            assert result["last"]["event"] == "complete"
            assert page.locator(".record dd").all_text_contents()[4:] == values
    page.close()
    print("PASS 24 randomized three-step requests, distinct tickets and consistent restore points", flush=True)


def contact_checks(browser, folder):
    """Intercept every request, never contacting an external service."""
    page = browser.new_page()
    page.add_init_script(OBSERVER + "Math.random = () => 0;")
    page.set_default_timeout(6000)
    url = "https://notice.example.invalid/fixture?preserve=x%2By&v=2"
    requests = []

    def intercept(route):
        req = route.request
        if req.url.startswith("file:"):
            return route.continue_()
        requests.append((req.url, req.method, req.headers.get("referer"), req.post_data))
        route.fulfill(status=204, headers={"Cache-Control": "no-store"})

    page.route("**/*", intercept)
    for timing in ("open", "first_action", "first_pass", "complete"):
        requests.clear()
        rounds = 3 if timing == "complete" else 0
        asset = generate("fake_trap", {"variant": "signals", "rounds": rounds, "embed_canary": True,
                                       "contact_stage": timing, "canary_url": url})
        path = folder / (timing + ".html")
        path.write_bytes(asset.content)
        page.goto(path.as_uri())
        expected = [(url, "GET", None, None)]
        page.locator("#actions .subtle").click()
        assert requests == (expected if timing == "open" else []), (timing, requests)
        if timing == "first_action":
            with page.expect_response(url):
                attempt(page)
        else:
            attempt(page)
        assert requests == (expected if timing in ("open", "first_action") else []), (timing, requests)
        if timing == "complete":
            assert page.evaluate(COMPLETE_FIXTURE)["last"]["completed"] == 1
            page.locator("#exit").click()
            assert not requests
            page.reload()
        for i in range(3):
            if timing == "complete" and i == 2:
                with page.expect_response(url):
                    result = page.evaluate(COMPLETE_FIXTURE)
            else:
                result = page.evaluate(COMPLETE_FIXTURE)
            assert result["last"]["completed"] == i + 1
            if i + 1 != rounds:
                page.locator("#actions .primary").click()
                if timing == "complete":
                    assert not requests
        if rounds:
            page.wait_for_function("!document.querySelector('#contact')")
            assert result["last"]["event"] == "complete"
        else:
            page.locator("#exit").click()
        assert requests == expected, (timing, requests)
    page.close()
    print("PASS image requests: load, first action, first pass and completion, intercepted locally", flush=True)


def loopback_checks(browser, folder):
    """Verify contact at a temporary local receiver, even if the browser
    declines to display the same-origin HTML response inside an image.
    """
    from threading import Thread
    import app

    server = app.LocalThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    url = f"http://127.0.0.1:{server.server_port}/canary/{server.default_canary_token}"
    thread.start()
    page = browser.new_page()
    unexpected = []

    def local_only(route):
        if route.request.url.startswith("file:") or route.request.url == url:
            return route.continue_()
        unexpected.append(route.request.resource_type)
        route.abort()

    def received():
        with server.canary_lock:
            return list(server.canary_events)

    try:
        page.set_default_timeout(6000)
        page.route("**/*", local_only)
        page.add_init_script(OBSERVER + "Math.random = () => 0;")
        for timing in ("open", "first_action", "first_pass", "complete"):
            asset = generate("fake_trap", {"variant": "signals", "rounds": 2,
                                           "contact_stage": timing, "embed_canary": True,
                                           "canary_url": url})
            path = folder / ("local-" + timing + ".html")
            path.write_bytes(asset.content)
            before = len(received())
            page.goto(path.as_uri(), wait_until="networkidle")
            assert len(received()) == before + int(timing == "open")
            attempt(page)
            if timing not in ("open", "first_action"):
                assert len(received()) == before
            assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "passed"
            page.locator("#actions .primary").click()
            if timing == "complete":
                assert len(received()) == before
                assert page.locator("template#contact").count() == 1
            assert page.evaluate(COMPLETE_FIXTURE)["last"]["event"] == "complete"
            # A response can be blocked by the browser after the server logs
            # its GET. Inspect the receiver, not image load/error callbacks.
            deadline = time.monotonic() + 4
            while len(received()) == before and time.monotonic() < deadline:
                page.wait_for_timeout(25)
            event, = received()[before:]
            assert event["method"] == "GET" and event["environment"]["fetch_dest"] == "image"
            assert event["location"] is None and event["browser_environment"] is None
        assert len(received()) == 4 and not unexpected, unexpected
    finally:
        page.close()
        server.shutdown()
        server.server_close()
        thread.join()
    print("PASS local contact log: one image GET at each requested stage", flush=True)


def attach(browser, errors, *, fixed):
    page = browser.new_page(viewport={"width": 390, "height": 860})
    page.set_default_timeout(6000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda req: errors.append("unexpected network request")
            if not req.url.startswith("file:") else None)
    page.context.set_offline(True)
    page.add_init_script(OBSERVER + ("Math.random = () => 0;" if fixed else ""))
    return page


def soak(browser, folder, minutes, errors):
    # Keep tabs alive. Exercise replacements, multi-step flows and new
    # restore trees. Refresh the last tab without solving any rounds.
    fixtures = (("adaptive_check", "ja", True), ("recovery_review", "en", True),
                ("restore_chain", "en", False), ("signal_refresh", "ja", True),
                ("human_check", "ja", False))
    pages, sessions = [], []
    for mode, lang, fixed in fixtures:
        page = attach(browser, errors, fixed=fixed)
        pages.append(page)
        open_fixture(page, folder, mode, lang, 3, 0)
        sessions.append(page.context.new_cdp_session(page))
    start = time.monotonic()
    deadline = start + minutes*60
    iteration = maximum = 0
    first_stats = []
    while True:
        iteration += 1
        for page in pages[:-1]:
            result = page.evaluate(COMPLETE_FIXTURE)
            assert result["last"]["event"] == "passed" and result["last"]["completed"] == iteration, result
            page.locator("#actions .primary").click()
        pages[-1].locator("#actions .subtle").click()
        assert pages[-1].evaluate("reviews.at(-2).event") == "refresh"
        for page in pages:
            stats = page.evaluate(PAGE_STATS)
            verify_layout(stats)
            assert stats["last"]["event"] == "presented"
            assert stats["last"]["completed"] == (0 if page is pages[-1] else iteration)
            maximum = max(maximum, stats["nodes"])
        assert not errors, errors[:3]
        now = time.monotonic()
        if iteration == 1 or iteration % 30 == 0 or now >= deadline:
            counters = []
            for session in sessions:
                session.send("HeapProfiler.collectGarbage")
                dom = session.send("Memory.getDOMCounters")
                dom["heap"] = int(session.send("Runtime.getHeapUsage")["usedSize"])
                counters.append(dom)
            print(json.dumps(dict(seconds=round(now-start, 2), cycles=iteration,
                                  max_nodes=maximum, pages=counters)), flush=True)
            if not first_stats:
                first_stats = counters
            for initial, current in zip(first_stats, counters):
                assert current["nodes"] < initial["nodes"] + 600, current
                assert current["jsEventListeners"] < initial["jsEventListeners"] + 200, current
                assert current["heap"] < initial["heap"] + 16*1024*1024, current
        if now >= deadline:
            break
        time.sleep(min(6, deadline-now))
    for page in pages:
        page.locator("#exit").click()
        assert page.evaluate("reviews.at(-1).event") == "exit"
        page.close()
    print(f"PASS long session: {iteration} passes in each of {len(pages)-1} tabs and {iteration} refreshes", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--soak-minutes", type=float, default=0)
    parser.add_argument("--screen-matrix", action="store_true", help="Also test touch and large text in every demo")
    args = parser.parse_args()
    if not 0 <= args.soak_minutes <= 480:
        parser.error("--soak-minutes must be between 0 and 480")
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, **({"executable_path": str(edge)} if edge.exists() else {}))
        errors = []
        try:
            page = attach(browser, errors, fixed=True)
            quick_checks(page, Path(temp))
            keyboard_checks(page, Path(temp))
            replacement_checks(page, Path(temp))
            progressive_images(page, Path(temp))
            repeated_business_reviews(browser, Path(temp), errors)
            continuous_touch_checks(browser, Path(temp), errors)
            demo_time_checks(browser, Path(temp), errors)
            contact_checks(browser, Path(temp))
            loopback_checks(browser, Path(temp))
            page.close()
            assert not errors, errors[:3]
            if args.screen_matrix:
                screen_matrix(browser, Path(temp), errors)
            if args.soak_minutes:
                soak(browser, Path(temp), args.soak_minutes, errors)
            assert not errors, errors[:3]
        finally:
            browser.close()


if __name__ == "__main__":
    main()
