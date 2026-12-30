"""Small real-browser smoke test for the local generation flow.

Install requirements-dev.txt first. Uses installed Edge or Playwright Chromium.
Generated files and browser data stay in temporary storage.
"""

import base64
import json
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import expect, sync_playwright

import app


def main():
    server = app.LocalThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
            edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
            browser = playwright.chromium.launch(
                headless=True,
                **({"executable_path": str(edge)} if edge.exists() else {}),
            )
            try:
                page = browser.new_page(accept_downloads=True)
                errors, external = [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on(
                    "request",
                    lambda request: (
                        external.append(request.url)
                        if not request.url.startswith(("http://127.0.0.1:", "blob:"))
                        else None
                    ),
                )
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                page.locator('[data-page-target="generator"]').first.click()
                page.locator("#language").select_option("en")
                expect(page.locator("#page-generator")).to_be_visible()
                page.locator('input[name="kind"][value="env"]').check()
                page.locator("#canary-format").select_option("html")
                page.locator("#env-url").fill(
                    "https://canary.example.invalid/browser-smoke"
                )
                page.locator("#submit").click()
                expect(page.locator("#downloads")).to_be_visible()
                with page.expect_download() as download_event:
                    page.locator("#downloads a[download]").first.click()
                download = download_event.value
                assert download.suggested_filename.startswith("Physalia_")
                assert download.suggested_filename.endswith(".html")
                target = Path(temp) / download.suggested_filename
                download.save_as(target)
                document = target.read_text(encoding="utf-8")
                assert "<!doctype html>" in document.lower()
                assert "https://canary.example.invalid/browser-smoke" in document
                requests = []
                page.on("request", lambda request: requests.append(request.post_data_json)
                        if request.method == "POST" and request.url.endswith("/api/generate") else None)
                page.locator('input[name="kind"][value="web"]').check()
                page.locator("#web-scenario").select_option("handover")
                expect(page.locator("#web-help")).to_contain_text("handover_trace")
                page.locator("#web-url").fill("")
                with page.expect_response("**/api/generate") as generated:
                    page.locator("#submit").click()
                assert generated.value.ok
                handover = generated.value.json()
                assert handover["summary"]["scenario"] == "handover"
                assert not handover["summary"]["has_monitoring_url"]
                assert "handover_trace" not in handover["summary"]
                assert [item["role"] for item in handover["companions"]] == ["deployment", "operator"]
                answer = page.locator("#downloads .register-answer")
                expect(answer.locator("dl")).to_have_count(0)
                answer.locator("summary").click()
                expected = json.loads(base64.b64decode(handover["companions"][-1]["content"]))["handover_trace"]
                for key in ("request_id", "as_of", "group_id", "role", "workspace"):
                    expect(answer).to_contain_text(expected[key])
                with page.expect_popup() as archive_preview:
                    page.locator("#downloads a.preview-link").click()
                portal = archive_preview.value
                expect(portal.locator("details")).to_have_count(5)
                portal.locator("summary").first.click()
                expect(portal.locator("table").first).to_be_visible()
                expect(portal.locator("a, img, script")).to_have_count(0)
                portal.close()
                page.locator("#web-scenario").select_option("restore")
                expect(page.locator("#web-help")).to_contain_text("restore_trace")
                with page.expect_response("**/api/generate") as generated:
                    page.locator("#submit").click()
                assert generated.value.ok
                restore = generated.value.json()["summary"]
                assert restore["scenario"] == "restore" and "restore_trace" not in restore
                assert not restore["has_monitoring_url"]
                answer.locator("summary").click()
                private = generated.value.json()["companions"][-1]
                expected = json.loads(base64.b64decode(private["content"]))["restore_trace"]
                expect(answer).to_contain_text(" → ".join(expected["restore_order"]))
                expect(answer).to_contain_text(expected["workspace"])
                expect(answer).not_to_contain_text("canary_url")
                with page.expect_popup() as restore_preview:
                    page.locator("#downloads a.preview-link").click()
                portal = restore_preview.value
                expect(portal.locator("details")).to_have_count(restore["documents"] - 1)
                portal.locator("summary").first.click()
                expect(portal.locator("table").first).to_contain_text("FULL")
                expect(portal.locator("a, img, script")).to_have_count(0)
                portal.close()
                page.locator("#web-url").fill("https://canary.example.invalid/review-test")
                with page.expect_response("**/api/generate") as generated:
                    page.locator("#submit").click()
                assert generated.value.ok
                answer.locator("summary").click()
                expect(answer.locator("dd")).to_have_count(4)
                expect(answer).not_to_contain_text("canary.example.invalid")
                page.locator("#web-url").fill("")
                page.locator("#web-scenario").select_option("routing")
                expect(page.locator("#web-help")).to_contain_text("routing_trace")
                with page.expect_response("**/api/generate") as generated:
                    page.locator("#submit").click()
                assert generated.value.ok
                routing = generated.value.json()
                assert routing["summary"]["scenario"] == "routing"
                assert "routing_trace" not in routing["summary"]
                assert not routing["summary"]["has_monitoring_url"]
                trace = json.loads(base64.b64decode(routing["companions"][-1]["content"]))["routing_trace"]
                answer.locator("summary").click()
                expect(answer).to_contain_text(" → ".join(trace["route"]))
                expect(answer).to_contain_text(trace["as_of"])
                expect(answer).to_contain_text(trace["workspace"])
                with page.expect_popup() as route_preview:
                    page.locator("#downloads a.preview-link").click()
                portal = route_preview.value
                expect(portal.locator("script, img, form")).to_have_count(0)
                current = portal.locator("section:visible")
                expect(current).to_have_attribute("id", "start")
                for key in trace["route"]:
                    expect(current.locator("a.entry")).to_have_count(3)
                    current.locator(f'a[href="#{key}"]').click()
                    expect(current).to_have_attribute("id", key)
                expect(current).to_contain_text(trace["role"])
                expect(current).to_contain_text(trace["workspace"])
                portal.go_back()
                expect(current).to_have_attribute("id", trace["route"][-2])
                current.locator('a[href="#start"]').click()
                expect(current).to_have_attribute("id", "start")
                portal.close()
                # Use a trusted edit so the last result is invalidated.
                page.locator("#web-scenario").press("Home")
                expect(page.locator("#web-scenario")).to_have_value("operations")
                expect(answer).to_have_count(0)
                expect(page.locator("#web-help")).not_to_contain_text("handover_trace")
                expect(page.locator("#web-help")).not_to_contain_text("routing_trace")
                page.locator('input[name="kind"][value="fake_trap"]').check()
                groups = page.locator("#fake-variant optgroup")
                assert groups.evaluate_all("items => items.map(g => g.label)") == [
                    "Status pages", "Games", "Human checks", "Business reviews"]
                variants = page.locator("#fake-variant [data-interactive] option").evaluate_all(
                    "options => options.map(o => o.value)")
                assert sorted(variants) == sorted(app.CHALLENGE_VARIANTS)
                for enabled, url in ((False, "https://canary.example.invalid/private"),
                                     (True, ""),
                                     (True, "https://canary.example.invalid/fake-trap")):
                    page.locator("#fake-embed-canary").check()
                    page.locator("#fake-canary-url").fill(url)
                    if not enabled:
                        page.locator("#fake-embed-canary").uncheck()
                    page.locator("#submit").click()
                    expect(page.locator("#downloads")).to_be_visible()
                    with page.expect_download() as download_event:
                        page.locator("#downloads a[download]").first.click()
                    trap_file = Path(temp) / "fake-trap.html"
                    download_event.value.save_as(trap_file)
                    trap_html = trap_file.read_text(encoding="utf-8")
                    settings = requests[-1]["settings"]
                    assert settings["embed_canary"] == bool(enabled and url), settings
                    assert settings["canary_url"] == (url if enabled else ""), settings
                    assert ("contact-marker\" src=" in trap_html) == bool(enabled and url)
                    if url:
                        assert (url in trap_html) == bool(enabled), trap_html
                shortcuts = page.locator(".challenge-presets")
                expect(shortcuts.locator("button")).to_have_count(3)
                expect(shortcuts.locator("button[aria-pressed=true]")).to_have_count(0)
                shortcut = shortcuts.locator('[data-challenge="cascade"]')
                shortcut.click()
                expect(shortcut).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#downloads")).to_be_hidden()
                expect(page.locator("#fake-variant")).to_have_value("cascade")
                expect(page.locator("#challenge-rounds")).to_have_value("1")
                expect(page.locator("#challenge-mode-note")).to_contain_text("one round")
                expect(page.locator("#challenge-options")).to_be_visible()
                page.locator("#challenge-contact").select_option("complete")
                page.locator("#challenge-level").select_option("3")
                shortcuts.locator('[data-challenge="recovery_review"]').click()
                expect(page.locator("#fake-variant")).to_have_value("recovery_review")
                expect(page.locator("#challenge-rounds")).to_have_value("3")
                shortcuts.locator('[data-challenge="human_check"]').press("Enter")
                expect(page.locator("#fake-variant")).to_have_value("human_check")
                expect(page.locator("#challenge-rounds")).to_have_value("0")
                expect(page.locator("#challenge-contact")).to_have_value("complete")
                expect(page.locator("#challenge-contact-error")).to_be_visible()
                timing_hint = page.locator("#challenge-contact-note")
                expect(timing_hint).to_be_hidden()
                expect(page.locator("#fake-canary-url")).to_have_value(url)
                expect(page.locator("#fake-embed-canary")).to_be_checked()
                expect(page.locator("#fake-monitoring-note")).to_be_visible()
                expect(page.locator("#challenge-level")).to_have_value("3")
                page.locator("#challenge-contact").select_option("first_pass")
                expect(page.locator("#challenge-contact-error")).to_be_hidden()
                expect(timing_hint).to_contain_text("first successful round")
                expect(page.locator("#challenge-mode-note")).to_contain_text("Continue")
                with page.expect_popup() as trial:
                    page.locator("#challenge-demo").click()
                demo = trial.value
                expect(demo.locator("#stage h2")).to_be_visible()
                assert demo.url.endswith("/challenge-preview/en/human_check/3/0")
                assert "canary.example.invalid" not in demo.content()
                assert demo.evaluate("origin") == "null"
                metrics = demo.locator("#preview-metrics")
                expect(metrics.locator("summary")).to_contain_text("Local demo stats")
                metrics.locator("summary").click()
                expect(metrics.locator("dd").nth(2)).to_have_text("0")
                demo.locator("#actions .subtle").click()
                expect(metrics.locator("dd").nth(2)).to_have_text("1")
                expect(metrics.locator("dd").nth(3)).to_have_text("2")
                expect(metrics.locator("dd").nth(4)).to_have_text("0")
                first = metrics.locator('[data-event="started"]')
                expect(first).to_have_text("Not reached")
                expect(metrics.locator('[data-event="complete"]')).to_have_count(0)
                task_button = demo.locator("#stage button:enabled").first
                task_button.click()
                task_button.click()
                expect(metrics.locator("dd").nth(4)).to_have_text("1")
                expect(first).to_contain_text(" s")
                first_time = first.inner_text()
                demo.locator("#actions .subtle").click()
                demo.locator("#stage button:enabled").first.click()
                expect(first).to_have_text(first_time)
                metrics.locator("summary").click()
                demo.keyboard.press("Escape")
                expect(metrics.locator("summary")).to_contain_text("Ended")
                expect(metrics.locator('[data-event="passed"]')).to_have_text("Not reached")
                expect(metrics.locator("dd").last).to_be_visible()
                expect(metrics.locator(".task-time span")).to_have_text("Passed 0 / 3")
                expect(demo.locator("h1")).to_have_text("Session ended")
                demo.close()
                for variant in app.CHALLENGE_VARIANTS:
                    page.locator("#fake-variant").select_option(variant)
                    if variant == "signal_refresh":
                        expect(timing_hint).to_contain_text("Image replacement")
                    else:
                        expect(timing_hint).not_to_contain_text("Image replacement")
                    with page.expect_response("**/api/generate") as issued:
                        page.locator("#submit").click()
                    assert issued.value.ok, variant
                    summary = issued.value.json()["summary"]
                    assert summary["challenge"] == variant and summary["canary_placements"] == 1
                    assert (summary["level"], summary["rounds"]) == (3, 0)
                    assert summary["canary_locations"][0]["label"] == "first_pass_contact"
                    preview = page.locator("#downloads a.preview-link")
                    expect(preview).to_have_attribute("href", f"/challenge-preview/en/{variant}/3/0")
                    with page.expect_popup() as launched:
                        preview.click()
                    trial = launched.value
                    expect(trial.locator("#stage h2")).to_be_visible()
                    assert "canary.example.invalid" not in trial.content()
                    trial.close()
                page.locator("#fake-variant").select_option("recovery_review")
                page.locator("#challenge-rounds").select_option("3")
                page.locator("#challenge-contact").select_option("complete")
                expect(timing_hint).to_contain_text("all required rounds")
                with page.expect_response("**/api/generate") as issued:
                    page.locator("#submit").click()
                assert issued.value.ok
                summary = issued.value.json()["summary"]
                assert summary["canary_locations"][0]["label"] == "complete_contact"
                page.locator("#challenge-rounds").select_option("0")
                expect(page.locator("#challenge-contact-error")).to_be_visible()
                issued_count = len(requests)
                page.locator("#submit").click()
                expect(page.locator("#challenge-contact")).to_be_focused()
                assert len(requests) == issued_count
                page.locator("#fake-embed-canary").uncheck()
                expect(page.locator("#fake-monitoring-note")).to_be_hidden()
                expect(page.locator("#challenge-portal-help")).to_be_hidden()
                page.locator("#challenge-portal").check()
                expect(page.locator("#challenge-portal-help")).to_be_visible()
                with page.expect_response("**/api/generate") as issued:
                    page.locator("#submit").click()
                assert issued.value.ok
                assert not issued.value.json()["summary"]["has_monitoring_url"]
                assert not requests[-1]["settings"]["canary_url"]
                assert requests[-1]["settings"]["include_portal"] is True
                with page.expect_download() as site_download:
                    page.locator('#downloads a[download$="_site.zip"]').click()
                assert site_download.value.suggested_filename.endswith("_site.zip")
                with zipfile.ZipFile(site_download.value.path()) as site:
                    assert site.testzip() is None and 7 <= len(site.namelist()) <= 9
                    site.extractall(Path(temp) / "site")
                queue = browser.new_page(offline=True)
                queue.goto((Path(temp) / "site/index.html").as_uri())
                previous = queue.locator("a.history")
                assert 3 <= previous.count() <= 5
                for i in range(previous.count()):
                    status = previous.nth(i).text_content()
                    previous.nth(i).click()
                    expect(queue.locator("dd").nth(1)).to_have_text(status)
                    expect(queue.locator("script, img, a.open")).to_have_count(0)
                    queue.locator("a").click()
                queue.get_by_role("link", name="Pending review").click()
                ticket = queue.locator("article small").inner_text().split()[0]
                queue.get_by_role("link", name="Start review").click()
                expect(queue.locator("#stage .console small")).to_have_text(ticket)
                assert queue.locator("img, a, form").count() == 0
                queue.close()
                expect(page.locator("#downloads")).to_contain_text("Extract the ZIP")
                page.locator("#fake-embed-canary").check()
                page.locator("#challenge-contact").select_option("open")
                expect(timing_hint).to_contain_text("Automated previews")
                expect(timing_hint).to_contain_text("host logs")
                page.locator("#challenge-contact").select_option("first_action")
                expect(timing_hint).to_contain_text("even if incorrect")
                expect(timing_hint).to_contain_text("host logs")
                page.locator("#challenge-contact").select_option("first_pass")
                expect(page.locator("#challenge-contact-error")).to_be_hidden()
                page.locator("#fake-variant").select_option("waiting")
                expect(page.locator("#challenge-options")).to_be_hidden()
                expect(page.locator("#challenge-contact-options")).to_be_hidden()
                with page.expect_response("**/api/generate") as status:
                    page.locator("#submit").click()
                assert status.value.ok
                assert not requests[-1]["settings"]["include_portal"]
                assert [item["role"] for item in status.value.json()["companions"]] == ["operator"]
                page.locator('input[name="kind"][value="database"]').check()
                add = page.locator("#add-column")
                schema = page.locator("#database-schema-details summary")
                schema.click()
                names = page.locator("#columns .column-name")
                remove = page.locator("#columns .remove-column")
                page.locator("#submit").click()
                expect(page.locator("#downloads")).to_be_visible()
                add.click()
                expect(page.locator("#downloads")).to_be_hidden()
                expect(names.last).to_be_focused()
                add.click()
                retained = names.last.input_value()
                page.locator("#submit").click()
                expect(page.locator("#downloads")).to_be_visible()
                remove.nth(-2).click()
                expect(page.locator("#downloads")).to_be_hidden()
                expect(names.last).to_be_focused()
                add.click()
                assert names.last.input_value().lower() != retained.lower()
                names.last.fill(retained.upper())
                schema.click()
                page.locator("#submit").click()
                expect(names.last).to_be_focused()
                expect(names.last).to_have_attribute("aria-invalid", "true")
                for kind in app.DEVELOPMENT_METHODS:
                    expect(page.locator(f'input[name="kind"][value="{kind}"]')).to_be_disabled()
                server.preview_methods = True
                page.reload()
                page.locator('[data-page-target="generator"]').first.click()
                for kind, language in (("directory_maze", "ja"), ("encoding_maze", "en"),
                                       ("ransomware_tripwire", "ja"), ("stream", "en")):
                    page.locator("#language").select_option(language)
                    page.locator(f'input[name="kind"][value="{kind}"]').check()
                    if kind == "encoding_maze":
                        page.locator(".encoding-advanced summary").click()
                        for checkbox in page.locator("#encoding-codecs input").all():
                            checkbox.uncheck()
                        page.locator("#submit").click()
                        expect(page.get_by_text("Select at least one encoding.", exact=True)).to_be_visible()
                        page.locator("#encoding-codecs input").first.check()
                    if kind == "stream":
                        page.locator("#stream-format").select_option("csv")
                        expect(page.locator("#stream-path")).to_have_value("/exports/archive.csv")
                    with page.expect_response("**/api/generate") as pending:
                        page.locator("#submit").click()
                    response = pending.value
                    assert response.ok, (kind, response.status, response.text()[:150])
                    data = response.json()
                    assert data["summary"]["kind"] == kind
                    links = page.locator("#downloads a[download]")
                    expect(links).to_have_count(2)
                    expect(links.first).to_have_attribute("download", data["name"])
                    operator = data["companions"][0]
                    assert operator["role"] == "operator"
                    expect(links.last).to_have_attribute("download", operator["name"])
                    if kind == "stream":
                        expect(page.locator(".stream-page-preview iframe")).to_be_visible()
                assert not errors, errors
                assert not external, external
                print(
                    f"Browser checks passed: navigation, English UI, HTML generation, {len(app.CHALLENGE_VARIANTS)} interactive challenges, four preview methods and local-only requests."
                )
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
