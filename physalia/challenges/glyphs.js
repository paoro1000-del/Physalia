tasks.set("glyphs", () => {
  const alphabet = shuffle([..."346789ACDEFHJKMNPRTWXY"]).slice(0, 10);
  const code = range(3+difficulty).map(() => pick(alphabet)).join("");
  heading(t("画像の文字を順に選択", "Select the characters in order"),
          t("下のキーだけを使います。", "Use the keypad below."));
  const c = canvas(stage,720,210);
  c.canvas.id = "code";
  for (let i=0;i<500;i++) {
    c.fillStyle=pick(["#47997c77","#4a74956b","#a7845a6b"]);
    c.fillRect(random(720),random(210),random(8)+1,random(6)+1);
  }
  c.textBaseline="middle";
  c.textAlign="center";
  [...code].forEach((glyph,i) => {
    c.save();
    c.translate(360+(i-(code.length-1)/2)*108,108+random(32)-16);
    c.rotate((Math.random()-.5)*(.3+.17*difficulty));
    c.transform(1, (Math.random()-.5)*.32, (Math.random()-.5)*.34, 1, 0, 0);
    c.font=pick(["bold 125px monospace","bold 124px sans-serif"]);
    c.fillStyle=pick(["#275474","#6c314a","#12494a"]);
    c.fillText(glyph,0,0);
    c.restore();
  });
  for(let i=0;i<difficulty+1;i++) {
    c.strokeStyle=pick(["#366a90a0","#904f4599","#348462aa"]);
    c.lineWidth=3+random(3);
    c.beginPath();
    c.moveTo(0,random(210));
    c.bezierCurveTo(210,random(330)-50,480,random(330)-50,720,random(210));
    c.stroke();
  }
  let value="";
  const answer=element(stage,"div","","answer");
  const display=element(answer,"span");
  display.setAttribute("aria-live","polite");
  const back=button(answer,t("一字消す","Undo"), () => update(value.slice(0,-1)));
  const keys=element(stage,"div","","grid keys");
  for (const letter of alphabet) {
    button(keys,letter,() => { if (value.length < code.length) update(value+letter); });
  }
  const submit=check(() => {
    if (value === code) return true;
    update("");
    return false;
  });
  function update(input) {
    value=input;
    display.textContent=value.padEnd(code.length,"·");
    back.disabled=!value;
    submit.disabled=value.length!==code.length;
    feedback.textContent="";
  }
  update("");
});
