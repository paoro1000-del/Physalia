"""An optional static request queue leading to a single interactive review."""
import csv
from datetime import datetime, timedelta
from html import escape
import io
import secrets
import zipfile

from physalia.archive_metadata import write_archive_member
from physalia.formats import STATIC_HTML_SECURITY_META
from physalia.nesting import Artifact


# The same synthetic identity appears on the queue, request and review.
# Values are built in and never come from user-supplied HTML or CSS.
IDENTITIES = {
    "Atlas": ("#116852", "#eff6f3", "#f2f5f3", "7px 50% 7px 50%"),
    "Harbor": ("#22558c", "#eaf3fc", "#f2f5f9", "50% 50% 5px 50%"),
    "Meridian": ("#5f418c", "#f4f0fb", "#f5f4f8", "50%"),
    "Northline": ("#176077", "#e8f5f9", "#eef4f7", "6px"),
}


def identity_style(product):
    main, wash, base, radius = IDENTITIES[product]
    return (f":root{{--main:{main};--wash:{wash};--base:{base}}}"
            f".brand i{{width:25px;height:25px;display:block;border:6px solid var(--main);"
            f"transform:rotate(-15deg);border-radius:{radius}}}")


STYLE = """
*{box-sizing:border-box}body{margin:0;background:var(--base);color:#162f34;font:16px/1.6 system-ui,sans-serif;overflow-wrap:anywhere}
header{display:flex;gap:6px 12px;align-items:center;flex-wrap:wrap;min-height:66px;padding:6px clamp(14px,6vw,84px);border-bottom:1px solid #d5e0dc;background:white}
header b{display:flex;align-items:center;gap:10px;letter-spacing:-.04em;font-size:1.15rem}
header span{padding-left:14px;border-left:1px solid #d5e0dc;color:#50666b;font-size:.88rem}
main{max-width:740px;margin:32px auto;padding:0 14px}h1{font-size:1.6rem;margin:0 0 16px}
article{padding:clamp(16px,4vw,28px);background:white;border:1px solid #d5e0dc;border-radius:14px}
ul{list-style:none;padding:0;margin:0}li{display:flex;justify-content:space-between;align-items:center;
padding:14px 0;border-top:1px solid #d5e0dc;gap:10px;flex-wrap:wrap}
li:first-child{padding-top:0;border:0}li:last-child{padding-bottom:0}
small{display:block;color:#52686b;font-variant-numeric:tabular-nums}
.history{padding:8px 0;color:#52686b;font-size:.92rem}
dl{display:grid;grid-template-columns:auto 1fr;gap:9px 18px;padding:16px;background:var(--wash);border-radius:8px}
dt{color:#52686b}dd{margin:0;font-weight:600}
@media(max-width:480px){dl{display:block}dd+dt{margin-top:12px}}
a{color:var(--main);font-weight:600;text-underline-offset:3px}
.open{display:inline-block;padding:8px 14px;background:var(--main);border-radius:8px;color:white;text-decoration:none}
a:hover{text-decoration:underline}a:focus-visible{outline:3px solid #d78710;outline-offset:3px}
"""


def attach_challenge_site(asset, lang, product, scope, ref, lead, pending_subject=None):
    """Only the exact standalone HTML contains any optional monitoring image."""
    def t(local, english):
        return local if lang == "ja" else english

    rng = secrets.SystemRandom()
    exported = datetime.now() - timedelta(days=rng.randint(1, 6), minutes=rng.randrange(60))
    ticket = "REQ-" + ref
    review_path = f"reviews/{rng.choice(('verify', 'access', 'review'))}_{ref.lower()}.html"
    csv_path = f"requests/{rng.choice(('journal', 'requests', 'activity'))}_{exported:%Y%m%d}.csv"
    queue = t("権限管理の申請一覧", "Access requests")
    title = pending_subject or t("管理権限の確認", "Administrator access review")
    pending = t("確認待ち", "Pending review")
    opened = exported - timedelta(minutes=rng.randrange(90, 3 * 24 * 60))
    rows = [(ticket, opened, title, pending, None, "Administrators", lead)]
    subjects = (
        (t("閲覧期間の延長", "Viewer access extension"), "Readers"),
        (t("管理グループの更新", "Admin group change"), "Administrators"),
        (t("共有範囲の見直し", "Sharing review"), "Contributors"),
        (t("一時権限の解除", "Temporary access removal"), "Temporary editors"),
        (t("定期棚卸し", "Scheduled access review"), "Reviewers"),
        (t("監査対象の変更", "Audit scope update"), "Auditors"),
    )
    outcomes = (
        (t("対応済み", "Closed"), t("承認内容を反映しました。", "Approved changes applied.")),
        (t("期限切れ", "Expired"), t("期限内に承認がなく、変更はありません。", "No approval before the deadline. No changes applied.")),
        (t("取り下げ", "Withdrawn"), t("申請元が取り下げたため、変更はありません。", "The requester withdrew this request. No changes applied.")),
    )
    count = rng.randint(3, 5)
    # Distinct prefixes avoid collision retries, with a spare in case a
    # generated ID equals the existing eight-digit review reference.
    prefixes = rng.sample(range(1 << 24), count + 1)
    numbers = [f"{prefix:06X}{rng.randrange(256):02X}" for prefix in prefixes]
    keys = ("REQ-" + number for number in numbers if number != ref)
    for key, (task, group), age in zip(keys, rng.sample(subjects, count), rng.sample(range(1, 15 * 24), count)):
        status, note = rng.choice(outcomes)
        closed = exported - timedelta(hours=age, minutes=rng.randrange(60))
        submitted = closed - timedelta(minutes=rng.randrange(20, 24 * 60))
        rows.append((key, submitted, task, status, closed, group, note))
    rows.sort(key=lambda row: row[1], reverse=True)

    def page(heading, body):
        return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">{STATIC_HTML_SECURITY_META}'
                f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{heading} · {product}</title><style>{identity_style(product)}{STYLE}</style></head>'
                f'<body><header><b class="brand"><i aria-hidden="true"></i>{product}</b>'
                f'<span>{scope}</span></header><main><h1>{heading}</h1>'
                f'{body}</main></body></html>').encode("utf-8")

    sheet = io.StringIO(newline="")
    writer = csv.writer(sheet)
    writer.writerow(("request_id", "scope", "opened", "subject", "status", "record"))
    items, records = [], []
    proceed = t("確認を開始", "Start review")
    for key, at, subject, status, closed, group, note in rows:
        stamp = at.strftime("%Y-%m-%d %H:%M")
        path = f"requests/{key}.html"
        writer.writerow((key, scope, stamp, subject, status, path))
        if closed:
            content = (f'<dl><dt>{t("対象", "Group")}</dt><dd>{scope} {group}</dd>'
                       f'<dt>{t("状態", "Status")}</dt><dd>{status}</dd>'
                       f'<dt>{t("処理日時", "Resolved")}</dt><dd>{closed:%Y-%m-%d %H:%M}</dd></dl><p>{note}</p>')
        else:
            content = (f'<p><b>{scope} {group}</b> · {status}</p><p>{escape(note)}</p>'
                       f'<a class="open" href="../{review_path}">{proceed}</a>')
        detail = page(subject, f'<article><small>{key} · {stamp}</small>{content}</article>'
                               f'<p><a href="../index.html">← {queue}</a></p>')
        records.append((path, detail, closed or at))
        category = "history" if closed else "open"
        action = f'<a class="{category}" href="{path}">{status}</a>'
        items.append(f'<li><div><b>{subject}</b><small>{key} · {stamp}</small></div>{action}</li>')
    export = t("申請履歴を表示", "View request history")
    index = page(queue, f'<article><ul>{"".join(items)}</ul></article><p><a href="{csv_path}">{export} (CSV)</a></p>')
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, data, modified in (("index.html", index, exported), *records,
                                     (csv_path, sheet.getvalue().encode("utf-8-sig"), exported),
                                     (review_path, asset.content, opened + timedelta(minutes=1))):
            write_archive_member(archive, path, data, language=lang, modified_at=modified)
    name = asset.name.removesuffix(".html") + "_site.zip"
    asset.companions.append(Artifact(name, "application/zip", package.getvalue(), role="deployment"))
    if "canary_locations" in asset.summary:
        locations = asset.summary["canary_locations"]
        locations.append({**locations[0], "artifact": name + "!/" + review_path})
