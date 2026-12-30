tasks.set("upright", () => {
  heading(t("風景を正しい向きに戻す", "Turn the scene upright"),
    t("左右のボタンで回し、道路が下、建物が垂直になるように合わせてください。",
      "Turn the image until the road is at the bottom and the buildings stand upright."));
  const steps = 4 * difficulty;
  let angle = 1 + random(steps - 1);
  const dial = element(stage, "div", "", "dial");
  const scene = canvas(dial, 640, 640);
  street(scene, pick(["vehicle", "signal", "lamp", "stop", "direction"]));
  const controls = element(stage, "div", "", "turns");
  button(controls, t("↶ 左へ", "↶ Left"), () => turn(-1));
  element(controls, "span", 360 / steps + "°");
  button(controls, t("右へ ↷", "Right ↷"), () => turn(1));
  function turn(direction) {
    angle = (angle + direction + steps) % steps;
    scene.canvas.style.transform = "rotate(" + angle / steps + "turn)";
    feedback.textContent = "";
  }
  turn(0);
  check(() => angle === 0, t("画像の向きを見直してください。", "Check the orientation and try again."));
});
