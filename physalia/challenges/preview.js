// Present only on the local demo route. Keep fixed-size counters in this tab.
{
  const panel = document.createElement("details");
  panel.id = "preview-metrics";
  document.querySelector("main").prepend(panel);
  const title = element(panel, "summary");
  const list = element(panel, "dl", "", "record");
  function metric(label) {
    element(list, "dt", label);
    return element(list, "dd", "0");
  }
  const done = metric(t("クリア数", "Passed"));
  const errors = metric(t("不正解・失敗", "Failed attempts"));
  const changes = metric(t("問題の変更", "New challenges requested"));
  const shown = metric(t("出題数", "Tasks shown"));
  const attempts = metric(t("着手数", "Tasks attempted"));
  const replaced = mode === "signal_refresh" ? metric(t("画像の入れ替え回数", "Image replacements")) : null;
  const time = metric(t("最終操作まで", "Time to last event"));
  element(panel, "p", t(
    "着手は1問につき1回です。時間には待機も含みます。集計は再読み込みで消えます。",
    "One attempt per task. Elapsed time includes idle periods. Reload to reset."
  ), "hint");
  element(panel, "h2", t("監視を設定した場合の接続タイミング", "When monitoring would have triggered"));
  const milestones = element(panel, "ol", "", "milestones");
  const gates = new Map();
  function gate(event, label) {
    const row = element(milestones, "li");
    element(row, "span", label);
    const value = element(row, "b", t("未到達", "Not reached"));
    value.dataset.event = event;
    gates.set(event, value);
  }
  gate("open", t("ページ表示", "Page load"));
  gate("started", t("最初の着手", "First attempt"));
  gate("passed", t("初回クリア", "First pass"));
  if (limit) gate("complete", t("全問クリア", "Completion"));
  function mark(event, text) {
    const value = gates.get(event);
    if (!value) return;
    value.textContent = text;
    value.parentElement.classList.add("reached");
    gates.delete(event);
  }
  mark("open", t("開始時", "At the start"));
  element(panel, "p", t(
    "試用では送信しません。表示時刻はこのタブの操作に基づきます。",
    "These are local actions. The demo sends nothing."
  ), "hint");
  const seconds = ms => (ms / 1000).toFixed(2) + t(" 秒", " s");
  const totals = new Map();
  let current = null;
  function recordTime({event, task, elapsedMs}) {
    if (event === "presented" && tasks.has(task)) {
      if (!totals.has(task)) {
        const label = mode === "adaptive_check" && task === "signals"
          ? t("画像の選択", "Image selection") : stage.querySelector("h2").textContent;
        totals.set(task, {label, shown:0, passed:0, ms:0});
      }
      const row = totals.get(task);
      row.shown++;
      current = {row, at:elapsedMs};
    } else if (current && ["passed", "refresh", "exit"].includes(event)) {
      current.row.ms += elapsedMs - current.at;
      if (event === "passed") current.row.passed++;
      current = null;
    }
  }
  function showTimes() {
    const box = element(panel, "section", "", "task-times");
    element(box, "h2", t("課題別の所要時間", "Time by task"));
    element(box, "p", t(
      "表示からクリア、変更、中断までの合計です。解答中の待機を含み、「次へ」を待つ時間は除きます。",
      "Totals run from presentation until a pass, refresh or exit. They include idle time on a task and exclude waiting for Continue."
    ), "hint");
    const rows = [...totals.values()];
    const total = rows.reduce((sum, row) => sum + row.ms, 0);
    for (const row of rows) {
      const item = element(box, "div", "", "task-time");
      element(item, "b", row.label);
      const counts = row.passed + " / " + row.shown;
      element(item, "span", t("クリア ", "Passed ") + counts);
      element(item, "strong", seconds(row.ms));
      if (rows.length > 1 && total) {
        const share = element(item, "meter");
        share.max = total;
        share.value = row.ms;
        share.setAttribute("aria-hidden", "true");
      }
    }
  }
  let retries = 0, refreshes = 0, presentations = 0, starts = 0, replacements = 0;
  document.addEventListener("review-progress", ({detail}) => {
    const {event, completed, elapsedMs} = detail;
    const duration = seconds(elapsedMs);
    recordTime(detail);
    if (event === "retry") retries++;
    if (event === "refresh") refreshes++;
    if (event === "presented") shown.textContent = String(++presentations);
    if (event === "started") attempts.textContent = String(++starts);
    if (event === "replacement" && replaced) replaced.textContent = String(++replacements);
    mark(event, duration);
    done.textContent = String(completed);
    errors.textContent = String(retries);
    changes.textContent = String(refreshes);
    time.textContent = duration;
    const status = event === "complete" ? t("完了", "Completed")
      : event === "exit" ? t("中断", "Ended") : t("試用中", "In progress");
    title.textContent = t("監視なしの試用記録", "Local demo stats") + " · " + status;
    if (event === "complete" || event === "exit") {
      showTimes();
      document.querySelector(".sheet").after(panel);
      panel.open = true;
    }
  });
}
