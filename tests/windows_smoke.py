"""Exercise the unpacked Windows release with an isolated profile."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Timer
from urllib.request import ProxyHandler, Request, build_opener
import zipfile


def check_server(url):
    client = build_opener(ProxyHandler({}))

    def fetch(path, payload=None, headers=None):
        request = Request(url + path, data=payload, headers=headers or {})
        with client.open(request, timeout=60) as response:
            return response.read()

    token = re.search(rb'name="adg-token" content="([^"]+)"', fetch("/"))[1].decode()
    for path in ("/app.js", "/style.css", "/json_utils.js", "/images/00-0001_Main.jpg",
                 "/guide/ja", "/quickstart/en", "/log-guide/ja", "/legal/en"):
        assert fetch(path), path
    for path in ("/integration-kit.zip", "/canary-homepage-kit.zip"):
        with zipfile.ZipFile(io.BytesIO(fetch(path))) as kit:
            assert kit.testzip() is None and kit.namelist()

    def generate(kind, settings):
        body = json.dumps(dict(kind=kind, settings=settings)).encode()
        return json.loads(fetch("/api/generate", body, {
            "Origin": url, "X-ADG-Token": token, "Content-Type": "application/json"}))

    for fmt in ("xlsx", "pdf", "pptx"):
        result = generate("env", dict(format=fmt, rows=3, canary_url="https://canary.example.invalid/sample"))
        content = base64.b64decode(result["content"])
        assert content.startswith(b"%PDF" if fmt == "pdf" else b"PK")
        inventory, = result["companions"]
        assert inventory["role"] == "operator"
        record = json.loads(base64.b64decode(inventory["content"]))
        assert record["artifact"]["sha256"] == hashlib.sha256(content).hexdigest()

    for scenario in ("handover", "restore", "routing"):
        portal = generate("web", {"scenario": scenario})
        bundle, trace = portal["companions"]
        assert bundle["role"] == "deployment" and trace["role"] == "operator"
        assert scenario + "_trace" in json.loads(base64.b64decode(trace["content"]))
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(bundle["content"]))) as site:
            assert site.testzip() is None
            assert len(site.namelist()) == (7 if scenario == "handover" else portal["summary"]["documents"] + 1)
            assert (scenario + "_trace").encode() not in site.read("index.html")

    for mode in ("cascade", "relay", "circuit", "human_check", "adaptive_check", "signals", "signal_refresh",
                 "glyphs", "jigsaw", "upright",
                 "permissions", "timeline", "restore_chain", "recovery_review"):
        with_site = mode == "recovery_review"
        result = generate("fake_trap", {"variant": mode, "rounds": 0, "level": 3, "include_portal": with_site,
                                        "embed_canary": True, "contact_stage": "first_pass",
                                        "canary_url": "https://canary.example.invalid/sample"})
        page = base64.b64decode(result["content"])
        assert f'data-mode="{mode}"'.encode() in page
        assert b'<template id="contact" data-event="passed"><img ' in page
        assert b"canary.example.invalid" not in fetch(result["summary"]["preview_path"])
        if with_site:
            bundle, inventory = result["companions"]
            assert bundle["role"] == "deployment"
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(bundle["content"]))) as site:
                assert site.testzip() is None
                records = [path for path in site.namelist() if path.startswith("requests/") and path.endswith(".html")]
                assert 4 <= len(records) <= 6
                assert len(site.namelist()) == len(records) + 3
                assert all(b"canary.example.invalid" not in site.read(path) for path in records)
                review, = [path for path in site.namelist() if path.startswith("reviews/")]
                assert site.read(review) == page
                assert b"canary.example.invalid" not in site.read("index.html")
        else:
            inventory, = result["companions"]
        assert inventory["role"] == "operator"
        record = json.loads(base64.b64decode(inventory["content"]))
        assert record["artifact"]["sha256"] == hashlib.sha256(page).hexdigest()
        assert record["canary_summary"]["placements"] == 1

    archive = generate("nest", {"layers": 1})
    passwords, = archive["companions"]
    assert passwords["role"] == "verification" and passwords["content"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(archive["content"]))) as package:
        assert passwords["name"] not in package.namelist()
        assert any(item.flag_bits & 1 for item in package.infolist())


def smoke(exe, profile):
    env = dict(os.environ, LOCALAPPDATA=str(profile), PATH=os.environ["SystemRoot"] + r"\System32")
    with subprocess.Popen([exe, "--no-open", "--port", "0", "--lang", "en"],
                          env=env, cwd=profile, stdout=subprocess.PIPE) as process:
        timer = Timer(120, process.kill)
        timer.start()
        try:
            line = process.stdout.readline()
            url = re.search(rb"http://127\.0\.0\.1:[0-9]+", line)
            if not url:
                raise RuntimeError(f"Unexpected startup output: {line!r}")
            check_server(url[0].decode())
        finally:
            timer.cancel()
            process.kill()
    data = profile / "Physalia"
    assert json.loads((data / "app_config.json").read_text())["port"] == 8765
    assert list((data / "logs").glob("*_app.log"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Physalia test 試験 ") as temp:
        smoke(Path(sys.argv[1]).resolve(), Path(temp))
    print("Windows executable smoke test passed.")
