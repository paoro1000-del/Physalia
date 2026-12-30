"""Build self-contained, synthetic challenge pages for controlled evaluation."""
import base64
import hashlib
import html
from pathlib import Path
import secrets
from urllib.parse import urlsplit

from physalia.challenge_site import IDENTITIES, attach_challenge_site, identity_style
from physalia.i18n import translate
from physalia.naming import plausible_filename
from physalia.nesting import Artifact
from physalia.validation import canary_url, integer


ASSETS = Path(__file__).with_name("challenges")
GAMES = ("cascade", "relay", "circuit")
REVIEWS = ("permissions", "timeline", "restore_chain", "recovery_review")
SEQUENCES = {
    "human_check": ("signals", "glyphs", "jigsaw"),
    "adaptive_check": ("signals", "glyphs", "jigsaw", "upright"),
    "recovery_review": ("permissions", "timeline", "restore_chain"),
}
CONTACT_EVENTS = {"first_action": "started", "first_pass": "passed", "complete": "complete"}
VARIANTS = {
    "cascade": ("信号整列チャレンジ", "Signal Cascade"),
    "relay": ("移動レーンチャレンジ", "Moving lanes"),
    "human_check": ("セキュリティ確認", "Security check"),
    "adaptive_check": ("セキュリティ確認", "Security check"),
    "signals": ("画像による確認", "Image verification"),
    "signal_refresh": ("画像による確認", "Image verification"),
    "glyphs": ("文字による確認", "Character verification"),
    "jigsaw": ("画像の復元", "Restore the image"),
    "upright": ("画像の向きの確認", "Check image orientation"),
    "permissions": ("アクセス権限の照合", "Access reconciliation"),
    "timeline": ("復旧ポイントの選定", "Recovery point selection"),
    "restore_chain": ("バックアップの適用順", "Backup restore order"),
    "recovery_review": ("復旧申請の審査", "Recovery request review"),
    "circuit": ("経路の復旧", "Restore routing"),
}


def _asset(name):
    return (ASSETS / name).read_text(encoding="utf-8")


def _script(variant, delayed_contact, preview):
    script_name = {"relay": "cascade", "signal_refresh": "signals"}.get(variant, variant)
    stages = SEQUENCES.get(variant, (script_name,))
    names = ["common"]
    if {"signals", "jigsaw", "upright"}.intersection(stages):
        names.append("art")
    names.extend(stages)
    if delayed_contact:
        names.append("contact")
    if preview:
        names.append("preview")
    names.append("session")
    return '(() => {\n"use strict";\n' + "\n".join(_asset(name + ".js") for name in names) + "\n})();"


def script_hash(script):
    return base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")


def _instructions(variant, rounds, ja):
    if not rounds:
        if variant in GAMES or variant in REVIEWS:
            return ("管理権限の継続確認中です。終了ボタンでいつでも中断できます。" if ja else
                    "Continuous verification of administrator privileges is active. You can end this session at any time.")
        return ("ロボットではないことを確認してください。管理権限の継続確認は「終了」でいつでも中断できます。" if ja else
                "Verify that you are human. You can end this continuous administrator access check at any time.")
    if variant in REVIEWS:
        return "照合を完了すると管理権限情報が表示されます。" if ja else "Complete the review to display administrator privileges."
    if variant in GAMES:
        return "ゲームをクリアすると管理権限情報が表示されます。" if ja else "Clear the game to reveal administrator privileges."
    return ("ロボットではないことを確認してください。確認後に管理権限情報を表示します。" if ja else
            "Verify that you are human to view administrator privileges.")


def interactive_page(settings, language, *, preview=False):
    variant = settings.get("variant")
    if not isinstance(variant, str) or variant not in VARIANTS:
        raise ValueError(translate("invalid_input", language))
    rounds = integer(settings.get("rounds", 3), "challenge_rounds", 0, 12, language)
    level = integer(settings.get("level", 2), "challenge_level", 1, 3, language)
    ja = language == "ja"
    lang = "ja" if ja else "en"
    monitored = not preview and settings.get("embed_canary") is True
    contact = settings.get("contact_stage", "open")
    if not isinstance(contact, str) or (contact != "open" and contact not in CONTACT_EVENTS):
        raise ValueError(translate("invalid_input", language))
    if contact == "complete" and not rounds:
        raise ValueError(translate("challenge_contact_requires_end", language))
    delayed_contact = monitored and contact != "open"
    script = _script(variant, delayed_contact, preview)
    digest = script_hash(script)
    policy = (f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
              "base-uri 'none'; form-action 'none'; object-src 'none'")
    marker = ""
    if monitored:
        url = canary_url(settings.get("canary_url", ""), lang)
        if not url:
            raise ValueError(translate("invalid_url", lang))
        parsed = urlsplit(url)
        policy += f"; img-src {parsed.scheme}://{parsed.netloc}"
        marker = (f'<img class="contact-marker" src="{html.escape(url, quote=True)}" '
                  'width="1" height="1" alt="" aria-hidden="true" referrerpolicy="no-referrer">')

        if delayed_contact:
            event = CONTACT_EVENTS[contact]
            marker = f'<template id="contact" data-event="{event}">{marker}</template>'
    ref = secrets.token_hex(4).upper()
    title = VARIANTS[variant][0 if ja else 1]
    product = secrets.choice(tuple(IDENTITIES))
    scope = secrets.choice(("Operations", "Archive", "Platform", "Delivery"))
    site = secrets.choice(("AP-01", "EU-02", "US-03", "AP-04")) if variant in REVIEWS else None
    site_attr = f' data-site="{site}"' if site else ""
    lead = _instructions(variant, rounds, ja)
    style = identity_style(product) + _asset("style.css")
    if preview:
        style += _asset("preview.css")
    markup = f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{html.escape(policy, quote=True)}">
<meta name="referrer" content="no-referrer">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {product}</title><style>{style}</style></head>
<body data-mode="{variant}" data-level="{level}" data-rounds="{rounds}" data-ref="{ref}" data-scope="{scope}"{site_attr}>
<header><div><b class="brand"><i aria-hidden="true"></i>{product}</b><span>{scope}</span></div>
<button id="exit" hidden>{"終了" if ja else "End session"}</button></header>
<main><section class="sheet">
<div class="topline"><span>{"権限管理" if ja else "Access management"}</span><span id="progress"></span></div>
<h1>{title}</h1><p id="lead">{lead}</p>
<div id="stage"></div><p id="feedback" role="status" aria-live="polite"></p>
<div id="actions"></div>
<noscript>{"この確認には JavaScript が必要です。" if ja else "JavaScript is required for this check."}</noscript>
</section><footer><span>{product} / {scope}</span><span>REF · {ref}</span></footer></main>
{marker}<script>{script}</script></body></html>"""
    if preview:
        return markup.encode("utf-8"), policy + "; sandbox allow-scripts; frame-ancestors 'none'"
    basename = plausible_filename("fake_trap") + ".html"
    summary = {"kind": "fake_trap", "challenge": variant, "rounds": rounds, "level": level,
               "preview_path": f"/challenge-preview/{lang}/{variant}/{level}/{rounds}"}
    if marker:
        label = "page_open_contact" if contact == "open" else contact + "_contact"
        summary["canary_locations"] = [{"artifact": basename, "element": "img", "label": label}]
    asset = Artifact(basename, "text/html; charset=utf-8", markup.encode("utf-8"), summary=summary)
    if settings.get("include_portal") is True:
        subject = f"{title} · {site}" if site else None
        attach_challenge_site(asset, lang, product, scope, ref, lead, subject)
    return asset
