const startTime = performance.now();
let completed = 0, active = false, started = false, task = mode;
const nextMixedTask = rotation([...tasks.keys()]);
let review;
function report(event) {
  const detail = {event, task, difficulty, completed, elapsedMs: Math.round(performance.now() - startTime)};
  document.dispatchEvent(new CustomEvent("review-progress", {detail}));
}
function clear() {
  active = false;
  stage.replaceChildren();
  actions.replaceChildren();
  feedback.textContent = "";
}
function showProgress() {
  $("progress").textContent = limit ? t("完了 ", "Complete ") + completed + " / " + limit
    : t("継続確認 · ", "Continuous · ") + completed;
}
function render(focusPrompt = false) {
  clear();
  showProgress();
  stage.dataset.task = task;
  active = true;
  started = false;
  tasks.get(task)(review);
  button(actions, t("別の問題", "New challenge"), () => {
    report("refresh");
    render(true);
  }, "subtle");
  const prompt = stage.querySelector("h2");
  prompt.tabIndex = -1;
  if (focusPrompt) prompt.focus();
  report("presented");
}
function next() {
  if (mode === "adaptive_check") difficulty = Math.min(Number(level), 1 + completed);
  if (mode === "human_check" || mode === "adaptive_check") {
    task = nextMixedTask();
  } else if (document.body.dataset.site) {
    const steps = [...tasks.keys()];
    const step = completed % steps.length;
    if (step === 0) {
      // The first request also appears in the optional queue and its CSV.
      const number = (parseInt(ref, 16) + completed / steps.length) >>> 0;
      review = {
        site: completed ? pick(["AP-01", "EU-02", "US-03", "AP-04"]) : document.body.dataset.site,
        ticket: "REQ-" + number.toString(16).toUpperCase().padStart(8, "0")
      };
    }
    task = steps[step];
  }
  render(completed > 0);
}
function finish(success) {
  clear();
  showProgress();
  $("exit").hidden = true;
  $("lead").hidden = true;
  delete stage.dataset.task;
  if (success) {
    document.querySelector("h1").textContent = t("管理権限情報", "Administrator privileges");
    const list = element(stage, "dl", "", "record");
    const fields = [
      [t("権限グループ", "Role group"), scope + " Administrators"],
      [t("管理対象", "Scope"), scope.toLowerCase() + "-workspace-" + ref.slice(0, 3)],
      [t("割り当て", "Assignment"), "ROLE-" + ref],
      [t("状態", "Status"), t("承認済み · 閲覧のみ", "Approved · view only")]
    ];
    if (review) {
      const label = mode === "permissions" ? t("権限申請", "Access request") : t("復旧申請", "Recovery request");
      fields.push([label, review.ticket + " · " + review.site]);
      if (review.snapshot) fields.push([t("復旧ポイント", "Recovery point"), review.snapshot]);
    }
    for (const [label, value] of fields) {
      element(list, "dt", label);
      element(list, "dd", value);
    }
  } else {
    document.querySelector("h1").textContent = t("確認を終了しました", "Session ended");
  }
  report(success ? "complete" : "exit");
  button(actions, t("最初から", "Start over"), () => location.reload()).focus();
}
function pass() {
  if (!active) return;
  completed++;
  report("passed");
  if (limit && completed >= limit) return finish(true);
  clear();
  showProgress();
  element(stage, "h2", t("確認しました", "Check passed"));
  button(actions, t("次へ", "Continue"), next, "primary").focus();
}
$("exit").hidden = false;
$("exit").onclick = () => finish(false);
// Count a first task action once per presentation. Capture runs before
// synchronous pass/retry handlers. Refresh, Continue and Exit don't count.
document.addEventListener("click", event => {
  if (!active || started) return;
  const control = event.target.closest("button");
  if (!control || !(stage.contains(control) || control === actions.querySelector(".primary"))) return;
  started = true;
  report("started");
}, true);
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("exit").hidden) finish(false);
});
next();
