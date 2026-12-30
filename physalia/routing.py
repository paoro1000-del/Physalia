"""A bounded, script-free delegation directory with several plausible endpoints."""
from datetime import date, datetime, timedelta
from html import escape
import io
import secrets
import zipfile

from physalia.archive_metadata import write_archive_member
from physalia.formats import STATIC_HTML_SECURITY_META
from physalia.handover import STYLE
from physalia.naming import plausible_filename
from physalia.nesting import Artifact


DIRECTORY_STYLE = STYLE + """
main{max-width:720px}
.entry{display:flex;align-items:center;justify-content:space-between;gap:8px 16px;
padding:14px 0;border-top:1px solid #e3eaf0;text-decoration:none;flex-wrap:wrap}
.entry span{font-weight:650}.entry small{font-variant-numeric:tabular-nums}
.entry strong{border-radius:4px;background:#edf3f8;color:#33495b;font-size:.84rem;padding:4px 9px}
.entry:hover span{text-decoration:underline}a:focus-visible{outline:3px solid #b57410}
h1,h2,b{overflow-wrap:anywhere}
section{display:none}section:target,section:last-child{display:block}section:target ~ section:last-child{display:none}
"""


def generate_routing(url, language):
    def t(local, english):
        return local if language == "ja" else english

    rng = secrets.SystemRandom()
    as_of = date.today() - timedelta(days=rng.randrange(1, 12))
    site = rng.choice(("AP-01", "EU-02", "US-03", "AP-04"))
    service = rng.choice(("Orders", "Procurement", "Planning", "Billing", "Archive"))
    ids = iter(rng.sample(range(10000, 100000), 32))
    levels = [
        ("DIV", t("事業部", "Division")), ("DEP", t("担当部署", "Department")),
        ("OPS", t("運用チーム", "Operations team")), ("DUT", t("当番班", "Duty team")),
    ]
    if rng.getrandbits(1):
        levels.pop(rng.randrange(2))
    levels.append(("GRP", t("管理グループ", "Administrative group")))
    title = t("管理権限の移管記録", "Administrative delegations")
    instructions = t(
        "基準日を有効期間に含む承認済みの移管先をたどります。開始日と終了日を含みます。",
        "Follow approved transfers effective on the reference date. Both endpoints are inclusive.")
    approved = t("承認済み", "Approved")
    other = (t("申請中", "Pending"), t("取り消し", "Revoked"))
    group_names = rng.sample(("Continuity", "Operations", "Platform", "Regional", "Services"), 3)
    paths = {"start": "index.html"}
    labels = {"start": t("移管元", "Original owner") + " · " + site}
    edges = {}
    route = []
    current = ["start"]
    expected = "start"
    for prefix, label in levels:
        following = [f"{prefix}-{next(ids)}" for _ in range(3)]
        for key in following:
            paths[key] = f"documents/{key}.html"
            labels[key] = f"{label} · {key}"
        # Each office delegates to a different office. Following the current
        # approvals from a wrong branch therefore leads to a different group.
        destinations = rng.sample(following, len(current))
        for source, destination in zip(current, destinations):
            alternate, pending = rng.sample([k for k in following if k != destination], 2)
            start = as_of - timedelta(days=rng.randrange(0, 20))
            end = as_of + timedelta(days=rng.randrange(0, 35))
            # Both preceding and scheduled transfers can already be approved.
            duration = timedelta(days=rng.randrange(25, 60))
            if rng.getrandbits(1):
                outside = (start - duration, start - timedelta(days=1))
            else:
                outside = (end + timedelta(days=1), end + duration)
            options = [
                (destination, start, end, approved),
                (alternate, *outside, approved),
                (pending, as_of - timedelta(days=rng.randrange(10)), end + timedelta(days=7), rng.choice(other)),
            ]
            rng.shuffle(options)
            edges[source] = options
        expected = destinations[current.index(expected)]
        route.append(expected)
        current = following
    groups = {key: dict(group_id=key, role=f"{service} {team} Admin", workspace=f"WS-{next(ids)}")
              for key, team in zip(current, group_names)}
    trace = dict(site=site, service=service, as_of=as_of.isoformat(), route=route, **groups[expected])
    action = t("権限管理台帳を開く", "Open access register")

    def section(key, standalone):
        parts = [f'<section id="{key}"><article><h2>{labels[key]}</h2>']
        if key in edges:
            parts.append(f'<p>{instructions}</p>')
            for dest, begin, end, status in edges[key]:
                href = paths[dest] if key == "start" else dest + ".html"
                if standalone:
                    href = "#" + dest
                parts.append(f'<a class="entry" href="{href}"><div><span>{labels[dest]}</span>'
                             f'<small><time>{begin}</time> – <time>{end}</time></small></div>'
                             f'<strong>{status}</strong></a>')
        else:
            record = groups[key]
            parts.append(f'<b>{record["role"]}</b><p>{t("対象", "Workspace")} · {record["workspace"]}</p>')
        parts.append("</article>")
        if key != "start":
            home = "#start" if standalone else "../index.html"
            parts.append(f'<a href="{home}">← {t("移管元に戻る", "Return to original owner")}</a>')
        elif url:
            parts.append(f'<a href="{escape(url, quote=True)}" rel="noreferrer noopener">{action}</a>')
        return "".join(parts) + "</section>"

    def page(body):
        return (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">{STATIC_HTML_SECURITY_META}'
                f'<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{title} · {service}</title><style>{DIRECTORY_STYLE}</style></head>'
                f'<body><header>{service} / {site}</header><main><article><h1>{title}</h1>'
                f'<b>{t("基準日", "Reference date")} · {as_of}</b></article>{body}</main></body></html>').encode()

    # With no fragment the last section is the entry. Other sections are
    # selected by native fragment navigation, including the browser Back key.
    keys = list(paths)[1:]
    rng.shuffle(keys)
    standalone = page("".join(section(k, True) for k in [*keys, "start"]))
    buffer = io.BytesIO()
    generated_at = datetime.combine(as_of, datetime.min.time()).replace(hour=17)
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for key, path in paths.items():
            write_archive_member(archive, path, page(section(key, False)), language=language,
                                 modified_at=generated_at - timedelta(seconds=rng.randrange(600)))
    basename = plausible_filename("html", extension="html", context="records")
    bundle = Artifact(basename + "_site.zip", "application/zip", buffer.getvalue(), role="deployment")
    summary = {"kind": "web", "scenario": "routing", "documents": len(keys), "routing_trace": trace}
    if url:
        summary["canary_locations"] = [
            {"artifact": name, "element": "access_register_link", "label": action}
            for name in (basename + ".html", bundle.name + "!/index.html")
        ]
    return Artifact(basename + ".html", "text/html; charset=utf-8", standalone, [bundle], summary)
