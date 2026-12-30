const imageSubjects = {
  stop: t("赤い進入禁止の標識", "red no-entry signs"),
  direction: t("青い矢印標識", "blue arrow signs"),
  lamp: t("街灯", "street lamps"),
  vehicle: t("自動車", "cars"),
  signal: t("信号機", "traffic lights")
};
const nextSubject = rotation(Object.keys(imageSubjects), "signal");
tasks.set(mode === "signal_refresh" ? mode : "signals", () => {
  const side = difficulty + 2;
  const n = side * side;
  const replacement = mode === "signal_refresh";
  const subject = mode === "adaptive_check" && difficulty > 1 ? nextSubject() : "signal";
  const alternatives = Object.keys(imageSubjects).filter(value => value !== subject);
  const other = () => pick(alternatives);
  let remaining = replacement ? difficulty + 1 : 0;
  let target = 1 + random(side + 1);
  const tiles = shuffle(range(n).map(i => i < target ? subject : other()));
  const name = imageSubjects[subject];
  let hint = subject === "signal" ? t("標識と街灯は含めません。", "Exclude traffic signs and street lamps.")
    : t("当てはまる画像が複数ある場合があります。", "There may be more than one match.");
  if (replacement) {
    hint = t("「確認」で選んだ画像が入れ替わります。信号機がなくなったら、何も選ばず「確認」を押してください。",
             "Verify to replace the selected images. When no traffic lights remain, choose Verify with nothing selected.");
  }
  heading(t(name + "のある画像をすべて選択", "Select all images with " + name), hint);
  const updateText = () => t("画像の更新 ", "Image updates ") + (difficulty + 1 - remaining) + " / " + (difficulty + 1);
  const notice = replacement ? element(stage, "p", updateText(), "change-note") : null;
  if (notice) notice.setAttribute("role", "status");
  const grid = element(stage, "div", "", "grid");
  grid.style.setProperty("--cols", side);
  const selected = new Set();
  const cells = tiles.map((kind, index) => {
    const tile = selectable(grid, "", on => on ? selected.add(index) : selected.delete(index), "scene");
    tile.setAttribute("aria-label", t("画像 ", "Image ") + (index+1));
    const context = canvas(tile, 280, 280);
    street(context, kind);
    return {tile, context};
  });
  function advance() {
    if (!remaining) return pass();
    // Reuse the same canvases and controls. Only checked cells change, and
    // the last batch contains no lights so the final empty check can succeed.
    remaining--;
    const replacements = shuffle([...selected]);
    target = remaining ? 1 + random(selected.size) : 0;
    cells.forEach(({tile}) => tile.classList.remove("changed"));
    replacements.forEach((index, position) => {
      const {tile, context} = cells[index];
      tiles[index] = position < target ? subject : other();
      street(context, tiles[index]);
      tile.setAttribute("aria-pressed", "false");
      tile.classList.add("changed");
    });
    selected.clear();
    feedback.textContent = "";
    notice.textContent = updateText();
    report("replacement");
    cells.find(({tile}) => tile.classList.contains("changed")).tile.focus();
  }
  check(() => selected.size === target && [...selected].every(i => tiles[i] === subject),
        undefined, advance);
});
