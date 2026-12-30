"""An offline access register reconstructed from synthetic backup histories."""
from datetime import date, datetime, timedelta
import secrets

from physalia.handover import register_portal


def generate_restore(url, language):
    def t(local, english):
        return local if language == "ja" else english

    rng = secrets.SystemRandom()
    day = date.today() - timedelta(days=rng.randint(1, 8))
    exported = datetime.combine(day, datetime.min.time()).replace(hour=16, minute=rng.randrange(40))
    site = rng.choice(("AP-01", "EU-02", "US-03", "AP-04"))
    services = rng.sample(("Orders", "Inventory", "Reporting", "Billing", "Planning", "Delivery"), 3)
    numbers = iter(rng.sample(range(10000, 100000), 64))
    groups = [
        dict(group_id=f"GRP-{next(numbers)}", role=f"{site} {team} Admin", workspace=f"WS-{next(numbers)}")
        for team in ("Platform", "Operations", "Support", "Regional", "Continuity", "Services",
                     "Applications", "Infrastructure", "Migration", "Integration")
    ]
    pool = [g["group_id"] for g in groups]
    snapshots, docs, candidates = [], [], []

    def snapshot(parent, at, changes):
        key = f"SNP-{next(numbers)}"
        name = f"access_{key}_{at:%Y%m%d}.json"
        rows = [dict(service=service, action=action, group_id=group)
                for service, action, group in changes]
        rng.shuffle(rows)
        snapshots.append(dict(snapshot=key, parent=parent, created_at=at.isoformat(), file=name))
        label = t("完全版", "Full copy") if parent == "FULL" else t("差分", "Increment")
        docs.append((f"{label} · {key}", name, rows, at))
        return key

    # Two full copies. A shared membership change precedes each split.
    # Each branch narrows the admin set to a different single group per service.
    for age in (18, 8):
        at = exported - timedelta(days=age, hours=rng.randrange(6))
        count = rng.randint(3, 4)
        selections = {service: rng.sample(pool, count + 1) for service in services}
        root = snapshot("FULL", at, [(s, "grant", g) for s, ids in selections.items() for g in ids[:count]])
        changes = []
        for service, ids in selections.items():
            changes.extend([(service, "revoke", ids.pop(0)), (service, "grant", ids[-1])])
            rng.shuffle(ids)
        fork = snapshot(root, at + timedelta(days=1), changes)
        for branch in (0, 1):
            path = [root, fork]
            removals = {}
            for service, ids in selections.items():
                others = [g for g in ids if g != ids[branch]]
                rng.shuffle(others)
                removals[service] = others
            for i in range(count - 1):
                at_step = at + timedelta(days=i + 2, hours=branch * 4, minutes=rng.randrange(55))
                path.append(snapshot(path[-1], at_step, [(s, "revoke", removals[s][i]) for s in services]))
            for service, ids in selections.items():
                candidates.append((service, path, ids[branch]))

    service, path, group_id = rng.choice(candidates)
    group = next(g for g in groups if g["group_id"] == group_id)
    trace = dict(site=site, service=service, snapshot=path[-1], restore_order=path, **group)
    snapshots.sort(key=lambda snapshot: snapshot["created_at"], reverse=True)
    docs.sort(key=lambda doc: doc[3], reverse=True)
    docs[:0] = [
        (t("バックアップ一覧", "Backup catalog"), f"catalog_{day:%Y%m%d}.csv", snapshots, exported),
        (t("管理グループ一覧", "Administrative groups"), f"groups_{day:%Y%m%d}.csv", groups,
         exported - timedelta(minutes=4)),
    ]
    rules = (
        t("一覧で対象のスナップショットから parent をたどり、完全版（FULL）までさかのぼります。",
          "Follow parent links from the requested snapshot to the full copy marked FULL."),
        t("完全版から対象までのファイルだけを順に確認します。別の分岐や新しい世代の変更は含めません。",
          "Read files in order from that full copy to the requested snapshot. Exclude other branches and later copies."),
        t("対象業務について、空の一覧から始め、grant でグループを追加し、revoke で削除します。",
          "For the requested service, start with an empty set. Add a group on grant and remove it on revoke."),
        t("残ったグループを管理グループ一覧で照合し、権限とワークスペースを確認します。",
          "Match the remaining group in the directory to identify its role and workspace."),
    )
    return register_portal(
        url, language, scenario="restore", title=t("権限台帳の復元", "Access register recovery"),
        target=f"{service} · {site} · {path[-1]}", rules=rules, memo=t("復元手順書", "Recovery notes"),
        docs=docs, exported=exported, trace=trace,
    )
