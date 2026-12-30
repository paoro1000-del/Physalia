const $ = id => document.getElementById(id);
const ja = document.documentElement.lang === "ja";
const t = (jp, en) => ja ? jp : en;
const {mode, rounds, level, ref, scope} = document.body.dataset;
const limit = Number(rounds);
let difficulty = Number(level);
const stage = $("stage"), actions = $("actions"), feedback = $("feedback");
const tasks = new Map();
const random = max => Math.floor(Math.random() * max);
const range = n => Array.from({length:n}, (_, i) => i);
const pick = items => items[random(items.length)];
function shuffle(items) {
  const a = items.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = random(i + 1);
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
// Use every choice once per cycle and avoid repeats across cycle boundaries.
function rotation(items, previous) {
  let order = [];
  return () => {
    if (!order.length) {
      order = shuffle(items);
      if (order.at(-1) === previous) order.reverse();
    }
    previous = order.pop();
    return previous;
  };
}
function element(parent, tag, text = "", cls = "") {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  parent.append(node);
  return node;
}
function button(parent, text, fn, cls = "") {
  const node = element(parent, "button", text, cls);
  node.type = "button";
  node.addEventListener("click", fn);
  return node;
}
function heading(text, note) {
  element(stage, "h2", text);
  if (note) element(stage, "p", note, "hint");
}
function canvas(parent, width, height) {
  const node = element(parent, "canvas");
  node.width = width;
  node.height = height;
  node.setAttribute("aria-hidden", "true");
  return node.getContext("2d");
}
function check(test, retry, onMatch = pass) {
  const submit = button(actions, t("確認", "Verify"), () => {
    if (test()) onMatch();
    else {
      report("retry");
      feedback.textContent = retry || t("一致しません。確認してもう一度お試しください。", "No match. Review your selection and retry.");
    }
  }, "primary");
  return submit;
}
function selectable(parent, label, onToggle, cls = "") {
  const item = button(parent, label, () => {
    const selected = item.getAttribute("aria-pressed") !== "true";
    item.setAttribute("aria-pressed", String(selected));
    feedback.textContent = "";
    onToggle(selected);
  }, cls);
  item.setAttribute("aria-pressed", "false");
  return item;
}
// One listener for the life of the page, including continuous sessions.
// Keep native Tab, Enter and Space behavior for the individual buttons.
stage.addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const control = event.target.closest(".grid > button");
  if (!control) return;
  const grid = control.parentElement;
  const cols = Number(getComputedStyle(grid).getPropertyValue("--cols"));
  const delta = {ArrowLeft:-1, ArrowRight:1, ArrowUp:-cols, ArrowDown:cols}[event.key];
  if (!delta) return;
  const cells = [...grid.children];
  const start = cells.indexOf(control);
  // On the drop board the columns are the only interactive axis.
  const horizontal = Math.abs(delta) === 1;
  if (!horizontal && cells.length <= cols) return;
  event.preventDefault();
  for (let i = start + delta; i >= 0 && i < cells.length; i += delta) {
    if (horizontal && Math.floor(i / cols) !== Math.floor(start / cols)) return;
    if (!cells[i].disabled) {
      cells[i].focus();
      return;
    }
  }
});
