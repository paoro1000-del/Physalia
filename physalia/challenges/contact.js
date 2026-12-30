// The inert image is mounted at most once per document. Never add answers,
// task IDs, timing, or other interaction details to the operator's URL.
document.addEventListener("review-progress", function onContactEvent(event) {
  const template = $("contact");
  if (event.detail?.event !== template.dataset.event) return;
  document.removeEventListener("review-progress", onContactEvent);
  template.replaceWith(template.content);
});
