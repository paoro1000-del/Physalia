tasks.set("restore_chain", review => {
  const length = 2 + difficulty;
  const target = review.snapshot || pick(["BKP", "SNP", "ARC"]) + "-" + (100 + random(900));
  const prefix = target.split("-")[0] + "-";
  const start = random(800);
  const ids = shuffle(range(40).map(i => prefix + (100 + start + i)).filter(id => id !== target));
  const path = [...ids.splice(0, length - 1), target];
  const rows = path.map((id, i) => ({id, parent: path[i - 1]}));
  // Keep an independent full backup and a fork from the requested history.
  let alternate = ids.pop();
  rows.push({id: alternate});
  for (let i = 0; i < difficulty; i++) {
    const id = ids.pop();
    rows.push({id, parent: alternate}, {id: ids.pop(), parent: path[i]});
    alternate = id;
  }

  heading(t("復元に必要なバックアップを順番に選択", "Select backups in restore order"),
    t("復旧先から親をたどり、必要なものだけを完全版から順に選びます。選択済みの行を押すと取り消せます。",
      "Trace the target back through its parents. Select only the required backups, starting with the full copy. Press again to remove a selection."));
  const details = element(stage, "dl", "", "record");
  element(details, "dt", t("復旧申請", "Recovery request"));
  element(details, "dd", review.ticket + " · " + review.site);
  element(details, "dt", t("復旧先", "Target"));
  element(details, "dd", target);
  const chosen = [];
  const entries = shuffle(rows).map(({id, parent}) => {
    const row = button(stage, "", () => {
      const index = chosen.indexOf(id);
      if (index === -1) chosen.push(id);
      else chosen.splice(index, 1);
      paint();
      feedback.textContent = "";
    }, "row restore");
    const position = element(row, "b");
    element(row, "span", id);
    element(row, "small", parent ? t("親 ", "Parent ") + parent : t("完全版", "Full copy"));
    return {id, row, position};
  });
  // A long selection can wrap to several lines. Keep the live summary
  // below the choices so it never moves a row under the user's pointer.
  const selection = element(stage, "dl", "", "record");
  element(selection, "dt", t("適用順", "Restore order"));
  const order = element(selection, "dd", "—");
  order.setAttribute("aria-live", "polite");
  function paint() {
    order.textContent = chosen.join(" → ") || "—";
    for (const {id, row, position} of entries) {
      const index = chosen.indexOf(id);
      row.setAttribute("aria-pressed", String(index !== -1));
      position.textContent = index === -1 ? "" : String(index + 1);
    }
  }
  paint();
  check(() => {
    if (chosen.length !== length || !path.every((id, i) => chosen[i] === id)) return false;
    review.snapshot = target;
    return true;
  },
    t("完全版から復旧先までの親子関係と順序を確認してください。",
      "Check the links and order from the full copy to the target."));
});
