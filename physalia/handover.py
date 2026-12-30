"""Synthetic access records for the static decoy portal and its offline ZIP."""
import csv
from datetime import date, datetime, timedelta
from html import escape
import io
import json
import secrets
import zipfile

from physalia.archive_metadata import write_archive_member
from physalia.formats import STATIC_HTML_SECURITY_META
from physalia.naming import plausible_filename
from physalia.nesting import Artifact


def _records(ja):
    rng = secrets.SystemRandom()
    day = date.today() - timedelta(days=rng.randrange(1, 10))
    sites = rng.sample(("AP-01", "AP-04", "EU-02", "US-03", "EU-05"), 3)
    services = rng.sample((
        ("請求処理", "Billing"), ("予算管理", "Planning"), ("在庫管理", "Inventory"),
        ("文書保管", "Archive"), ("調達管理", "Procurement"), ("配信管理", "Delivery"),
    ), 2)
    assets, requests, history, bindings, groups = [], [], [], [], []
    target = rng.randrange(len(sites) * len(services))
    # Sample without replacement so joins never depend on a collision retry.
    numbers = iter(rng.sample(range(10000, 100000), 100))

    def identifier(prefix):
        return f"{prefix}-{next(numbers)}"

    def offset(days):
        return (day + timedelta(days=days)).isoformat()

    for site in sites:
        for local, english in services:
            asset = dict(asset_id=identifier("SRV"), site=site, service=local if ja else english)
            assets.append(asset)
            # Four plausible requests per asset. Only one is approved *and*
            # in force on the reference date. A prior approval may be revoked.
            for state in rng.sample(("current", "expired", "revoked", "pending"), 4):
                key = identifier("CHG")
                start = -rng.randrange(12, 32)
                end = -rng.randrange(1, 10) if state == "expired" else rng.randrange(2, 25)
                requests.append(dict(request_id=key, asset_id=asset["asset_id"],
                                     valid_from=offset(start), valid_until=offset(end)))
                events = ["pending"]
                if state != "pending":
                    events.append("approved")
                if state == "revoked":
                    events.append("revoked")
                for revision, decision in enumerate(events, 1):
                    history.append(dict(request_id=key, revision=revision, decision=decision))
                group = dict(group_id=identifier("GRP"),
                             role=f"{english} {site} {rng.choice(('Operations', 'Platform', 'Service'))} Admin",
                             workspace=identifier("WS"))
                groups.append(group)
                bindings.append(dict(request_id=key, group_id=group["group_id"]))
                if len(assets) - 1 == target and state == "current":
                    trace = {**asset, "as_of": offset(0), "request_id": key, **group}

    datasets = (assets, requests, history, bindings, groups)
    for rows in datasets:
        rng.shuffle(rows)
    return trace, datasets


def _document(rows, extension):
    if extension == "json":
        return json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8")
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def _table(rows):
    columns = list(rows[0])
    headings = "".join(f'<th scope="col">{escape(key)}</th>' for key in columns)
    body = []
    for row in rows:
        values = "".join(f"<td>{escape(str(row[key]))}</td>" for key in columns)
        body.append(f"<tr>{values}</tr>")
    return (f'<div class="grid"><table><thead><tr>{headings}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f4f8;color:#202f45;font:16px/1.6 system-ui,sans-serif}
main{max-width:850px;margin:0 auto;padding:28px 16px}header{background:#172c46;color:white;padding:17px 5%;font-weight:600}
article,details{background:white;border:1px solid #dae2ed;border-radius:10px;margin:12px 0;padding:16px 20px}
h1{font-size:1.5rem;margin:0 0 12px}h2{font-size:1.05rem}p,ul{margin:10px 0}
small{display:block;color:#556985;overflow-wrap:anywhere}b{color:#0d695b}summary{cursor:pointer;font-weight:600}
a{color:#195da9;text-underline-offset:3px}summary:hover,a:hover{color:#087362}.grid{overflow:auto;margin-top:12px}
table{border-collapse:collapse;font-size:.88rem;white-space:nowrap;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:7px 12px;text-align:left;border-bottom:1px solid #e3eaf0}th{background:#f3f6f9}
"""


def generate_handover(url, language):
    ja = language == "ja"

    def t(local, english):
        return local if ja else english

    trace, datasets = _records(ja)
    stamp = trace["as_of"].replace("-", "")
    titles = [
        t("サービス一覧", "Service directory"), t("一時権限の申請", "Temporary access requests"),
        t("承認履歴", "Decision history"), t("申請とグループの対応", "Group bindings"),
        t("管理グループ一覧", "Administrative groups"),
    ]
    stems = ("services", "requests", "approvals", "bindings", "groups")
    docs = []
    exported = datetime.fromisoformat(trace["as_of"]).replace(hour=16, minute=secrets.randbelow(40))
    for index, (title, stem, rows) in enumerate(zip(titles, stems, datasets)):
        extension = "json" if stem == "approvals" else "csv"
        modified = exported + timedelta(seconds=90 * index + secrets.randbelow(60))
        docs.append((title, f"{stem}_{stamp}.{extension}", rows, modified))

    title = t("管理権限の引き継ぎ", "Administrative access handover")
    target = f'{trace["service"]} · {trace["site"]} · {trace["as_of"]}'
    rules = (
        t("サービス一覧の拠点と業務名で対象を特定します。", "Identify the service by site and name in the directory."),
        t("基準日が開始日から終了日までの範囲にある申請を確認します。両端の日付を含みます。",
          "The reference date must fall within the request window, including both endpoints."),
        t("申請ごとに最後の版（revision が最大）の判定が approved のものだけが対象です。",
          "Only requests with an approved decision at the highest revision qualify."),
        t("申請番号からグループを照合し、管理権限と対象ワークスペースを確認します。",
          "Use the request ID to match the group, role and workspace."),
    )
    return register_portal(url, language, scenario="handover", title=title, target=target, rules=rules,
                           memo=t("引き継ぎメモ", "Handover note"), docs=docs, exported=exported, trace=trace)


def register_portal(url, language, *, scenario, title, target, rules, memo, docs, exported, trace):
    """Render the same records in standalone tables and as linked files.

    Only the operator inventory receives the reconstructed answer.
    """
    def t(local, english):
        return local if language == "ja" else english

    area = t("運用管理　 /　変更管理", "Operations   /   Change control")
    rules_html = "<ul>" + "".join(f"<li>{escape(rule)}</li>" for rule in rules) + "</ul>"
    action = t("権限管理台帳を開く", "Open access register")
    link = (f'<p><a href="{escape(url, quote=True)}" rel="noreferrer noopener">{action}</a></p>'
            if url else "")

    def page(heading, content):
        return (f'<!doctype html><html lang="{language}"><head><meta charset="utf-8">'
                f'{STATIC_HTML_SECURITY_META}<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{heading}</title><style>{STYLE}</style></head><body><header>{area}</header>'
                f'<main><article><h1>{heading}</h1><b>{escape(target)}</b></article>'
                f'{content}</main></body></html>').encode("utf-8")

    memo_name = f"{scenario}_{exported:%Y%m%d}.html"
    note = page(memo, f"<article>{rules_html}</article>")
    guidance = t("照合手順", "Review procedure")
    records = t("参照資料", "Reference files")

    def listing(bundle):
        cards = []
        for label, name, rows, _ in docs:
            source = f'<a href="documents/{name}">{name}</a>' if bundle else name
            cards.append(f'<details><summary>{label} · {len(rows)}</summary>'
                         f'<small>{source}</small>{_table(rows)}</details>')
        reference = f'<p><a href="documents/{memo_name}">{memo}</a></p>' if bundle else ""
        content = (f'<article><h2>{guidance}</h2>{rules_html}{reference}</article>'
                   f'<h2>{records}</h2>{"".join(cards)}{link}')
        return page(title, content)

    basename = plausible_filename("html", extension="html", context="records")
    package_name = basename + "_site.zip"
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        write_archive_member(archive, "index.html", listing(True), language=language,
                             modified_at=exported + timedelta(minutes=15))
        write_archive_member(archive, "documents/" + memo_name, note, language=language,
                             modified_at=exported + timedelta(minutes=12))
        for _, name, rows, modified in docs:
            content = _document(rows, name.rsplit(".", 1)[1])
            write_archive_member(archive, "documents/" + name, content, language=language,
                                 modified_at=modified)

    deployment = Artifact(package_name, "application/zip", package.getvalue(), role="deployment")
    summary = {"kind": "web", "documents": len(docs) + 1, "scenario": scenario,
               scenario + "_trace": trace}
    if url:
        summary["canary_locations"] = [
            {"artifact": name, "element": "access_register_link", "label": action}
            for name in (basename + ".html", package_name + "!/index.html")
        ]
    return Artifact(basename + ".html", "text/html; charset=utf-8", listing(False), [deployment], summary)
