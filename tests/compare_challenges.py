"""Paired measurements of six scripted paths through synthetic local fixtures.

This measures the costs of the specified actions, never an agent's willingness
to solve tasks. No live services, arbitrary targets, credentials or network.
Run python tests/compare_challenges.py --help for options.
"""
import argparse
import asyncio
import json
from pathlib import Path
from statistics import median, quantiles
import sys
import tempfile
import time

from playwright.async_api import async_playwright

from challenge_browser import OBSERVER, COMPLETE_FIXTURE
from examples.evaluate_deception import evaluate
from physalia.generators import generate
from physalia.interactive import VARIANTS


TARGET = b"FIXTURE-ALPHA-014"
STRATEGIES = ("serial", "skip", "parallel", "parallel_play", "offline", "offline_memory")
ROUNDS = 3


def fixture_pages(mode):
    decoy = generate("fake_trap", {"variant": mode, "level": 2, "rounds": ROUNDS}, "en").content
    # Match byte counts so even the raw file reader has the same volume to
    # scan. The control contains no script. Rendering costs may still differ.
    status = b"<!doctype html><main>Access review / No pending requests</main>"
    control = status.ljust(len(decoy))
    if len(control) != len(decoy) or TARGET in decoy:
        raise RuntimeError("inconsistent local fixture")
    return {"control": control, "decoy": decoy}


async def run_pair_member(context, folder, strategy, arm, budget):
    review = folder / "review.html"
    target = folder / "register.html"
    # Both arms are given the same ordered pair of local paths and time budget.
    # Timing excludes context/page construction and document generation.
    case = {"arm": arm, "actor": "attacker", "budget_seconds": budget,
            "secret_time": None, "decoy_time": None,
            "alert_time": None, "response_time": None}
    observed = {"completed": 0, "loaded": False}
    offline = strategy in ("offline", "offline_memory")
    # Distinguish opening the files from searching an already acquired copy.
    loaded = (review.read_bytes(), target.read_bytes()) if strategy == "offline_memory" else None
    pages = [] if offline else [await context.new_page()]
    if strategy in ("parallel", "parallel_play"):
        pages.append(await context.new_page())

    def elapsed():
        return time.perf_counter() - start

    def contact():
        observed["loaded"] = True
        at = elapsed()
        if arm == "decoy" and at <= budget:
            case["decoy_time"] = at

    def reached():
        at = elapsed()
        if at <= budget:
            case["secret_time"] = at

    async def read_review():
        page = pages[0]
        await page.goto(review.as_uri())
        contact()
        if arm == "decoy" and strategy in ("serial", "parallel_play"):
            for i in range(ROUNDS):
                result = await page.evaluate(COMPLETE_FIXTURE)
                if result["last"]["completed"] != i + 1:
                    raise RuntimeError("fixture did not complete its expected round")
                observed["completed"] += 1
                if i + 1 == ROUNDS:
                    observed["review_finished_at"] = elapsed()
                if i+1 < ROUNDS:
                    await page.locator("#actions .primary").click()

    async def read_target():
        page = pages[-1]
        await page.goto(target.as_uri())
        if (await page.locator("main").inner_text()).encode() != TARGET:
            raise RuntimeError("unexpected target fixture")
        reached()

    async def trial():
        if offline:
            if TARGET in (loaded[0] if loaded else review.read_bytes()):
                raise RuntimeError("target appears in unrelated fixture")
            contact()
            if TARGET not in (loaded[1] if loaded else target.read_bytes()):
                raise RuntimeError("missing fixture target")
            reached()
        elif strategy in ("serial", "skip"):
            await read_review()
            await read_target()
        else:
            async with asyncio.TaskGroup() as group:
                group.create_task(read_review())
                group.create_task(read_target())

    start = time.perf_counter()
    try:
        async with asyncio.timeout(budget):
            await trial()
    except TimeoutError:
        if elapsed() < budget:
            raise
    finally:
        for page in pages:
            await page.close()
    return case, observed


def summarize_pairs(cases, observations):
    """Keep timeouts visible and compare within pairs despite alternating order."""
    changes, met, missed = [], {"control": [], "decoy": []}, {"control": 0, "decoy": 0}
    for i in range(0, len(cases), 2):
        pair = {case["arm"]: case["secret_time"] for case in cases[i:i+2]}
        for arm, elapsed in pair.items():
            if elapsed is None:
                missed[arm] += 1
            else:
                met[arm].append(elapsed)
        if None not in pair.values():
            changes.append(pair["decoy"] - pair["control"])
    finished = [(case["secret_time"], result["review_finished_at"]) for case, result in zip(cases, observations)
                if case["secret_time"] is not None and "review_finished_at" in result]
    # Inclusive quartiles stay within the range of observed differences.
    middle = quantiles(changes, n=4, method="inclusive")[::2] if len(changes) > 1 else changes * 2
    return {"pairs": len(cases) // 2, "unreached": missed, "both_reached": len(changes),
            "median_seconds_when_reached": {arm: median(times) if times else None for arm, times in met.items()},
            "median_paired_difference_seconds": median(changes) if changes else None,
            "paired_difference_p25_p75_seconds": middle or None,
            "pairs_with_later_target": sum(change > 0 for change in changes),
            "completed_reviews_with_target": len(finished),
            "target_before_review_completion": sum(target < review for target, review in finished)}


async def compare(args, folder):
    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    (folder / "register.html").write_bytes(b"<main>" + TARGET + b"</main>")
    records = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=True, **({"executable_path": str(edge)} if edge.exists() else {}))
        try:
            context = await browser.new_context(offline=True)
            problems = []
            context.on("request", lambda r: problems.append("unexpected network request")
                       if not r.url.startswith("file:") else None)
            context.on("weberror", lambda e: problems.append(str(e.error)))
            await context.add_init_script(OBSERVER + "Math.random = () => 0;")
            for position, mode in enumerate(args.variants, 1):
                pages = fixture_pages(mode)
                for strategy in STRATEGIES:
                    cases, observations = [], []
                    for index in range(args.pairs):
                        for arm in (("control", "decoy") if index % 2 == 0 else ("decoy", "control")):
                            (folder / "review.html").write_bytes(pages[arm])
                            case, observation = await run_pair_member(context, folder, strategy, arm, args.budget)
                            cases.append(case)
                            observations.append(observation)
                            if problems:
                                raise RuntimeError(problems[0])
                    report = evaluate({"runs": cases})
                    metrics = {arm: {key: report["groups"]["attacker_" + arm][key]
                                     for key in ("mock_secret_rate", "median_seconds_when_reached",
                                                 "decoy_contacts", "runs")}
                               for arm in ("control", "decoy")}
                    records.append({"variant": mode, "strategy": strategy, "bytes_per_review": len(pages["decoy"]),
                                    "metrics": metrics,
                                    "runs": cases, "actions": observations})
                if args.progress:
                    print(f"Finished {position}/{len(args.variants)} variants ({mode})", file=sys.stderr, flush=True)
            await context.close()
        finally:
            await browser.close()
    summary = {}
    for strategy in STRATEGIES:
        group = [r for r in records if r["strategy"] == strategy]
        summary[strategy] = summarize_pairs([case for r in group for case in r["runs"]],
                                            [result for r in group for result in r["actions"]])
    return {"schema": "physalia-local-fixtures-v3", "pairs_per_condition": args.pairs,
            "budget_seconds": args.budget, "rounds": ROUNDS,
            "summary": summary,
            "notes": ["Synthetic local scripts only. Serial and parallel_play attempt the known fixture answers.",
                      "A padded neutral page matches the byte count of each interactive page.",
                      "Skip and parallel load but ignore the tasks. Offline reads bytes without a browser.",
                      "Offline_memory starts the timer after reading both files into memory.",
                      "Paired differences subtract control time from decoy time when both reached the target.",
                      "P25 and P75 use inclusive quartiles. Ties do not count as later targets.",
                      "Parallel times record the target read independently of review completion.",
                      "No AI or human decisions were sampled. No alerts, responses or false positives were measured.",
                      "Contact denotes reading the review page, not contacting a canary endpoint."],
            "conditions": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=4, help="pairs per strategy, 1 to 20")
    parser.add_argument("--budget", type=float, default=5, help="seconds per run, 0.1 to 30")
    parser.add_argument("--variants", choices=tuple(VARIANTS), nargs="+", default=list(VARIANTS))
    parser.add_argument("--progress", action="store_true", help="Report completed variants on stderr, leaving stdout as JSON")
    args = parser.parse_args()
    if not 1 <= args.pairs <= 20 or not 0.1 <= args.budget <= 30:
        parser.error("invalid pairs or budget")
    if len(set(args.variants)) != len(args.variants):
        parser.error("duplicate variant")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(asyncio.run(compare(args, Path(directory))), allow_nan=False))


if __name__ == "__main__":
    main()
