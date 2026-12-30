// A turn-based gravity game. Equal connected tokens discharge as a group.
tasks.set(mode, () => {
  const moving = mode === "relay";
  const width=6, height=7, colors=difficulty+1;
  const symbols=["◆","●","▲","✚"];
  const columns=range(width).map(()=>[]);
  const queue=[];
  const goal=3*(difficulty+1);
  let removed=0, moves=0;
  const direction = () => difficulty===1 ? 1 : pick(difficulty===2 ? [-1,1] : [-2,-1,1,2]);
  let shift = moving ? direction() : 0;
  heading(t("同じ記号を3つ以上つなげる", "Connect three matching symbols"),
    moving ? t("列を選んで記号を落とすと、全列が矢印の方向に移動します。端を越えた列は反対側へ回ります。縦横に並べて目標数を消してください。",
      "Drop a signal to move all columns as shown. Columns wrap at the edge. Clear matching groups horizontally or vertically.")
    : t("列を選んで記号を落とし、同じ記号を縦横につなげて消します。左右キーと Enter でも操作できます。",
        "Pick a column to drop a signal. Match groups horizontally or vertically. You can also use ← → and Enter."));
  const bar=element(stage,"div","","console");
  const count=element(bar,"span");
  const nextSignals=element(bar,"span");
  const meter=element(stage,"progress","","meter");
  meter.max=goal;
  meter.setAttribute("aria-label", t("消去数","Signals cleared"));
  const motion=moving ? element(stage,"div","","console shift") : null;
  if (motion) {
    element(motion,"span",t("次の移動","Next shift"));
    element(motion,"b").setAttribute("aria-live","polite");
  }
  const grid=element(stage,"div","","grid well");
  grid.style.setProperty("--cols",width);
  const buttons=columns.map((col,i)=>{
    const control=button(grid,"",()=>drop(i));
    for(let row=0;row<height;row++) element(control,"span");
    return control;
  });
  const turns=element(stage,"p","","moves");
  function refill() {
    // Each batch contains enough of each symbol for a match.
    if(queue.length<3) queue.push(...shuffle(range(colors*3).map(i=>i%colors)));
  }
  function paint() {
    if (motion) motion.lastElementChild.textContent=(shift>0 ? "→ " : "← ")+Math.abs(shift);
    meter.value=removed;
    turns.textContent=t("手数 ","Moves ")+moves;
    count.textContent=t("消去 ","Cleared ") + removed + " / " + goal;
    nextSignals.textContent=t("次","Next");
    for(const v of queue.slice(0,3)) {
      const chip=element(nextSignals,"span",symbols[v],"chip");
      chip.dataset.color=v;
    }
    const focus=buttons.indexOf(document.activeElement);
    columns.forEach((col,i)=>{
      const control=buttons[i];
      control.disabled=col.length===height;
      control.setAttribute("aria-label",t("列 ","Column ")+(i+1)+" · "+(col.map(v=>symbols[v]).join(" ")||"–"));
      [...control.children].forEach((node,j)=>{
        const token=col[height-1-j];
        if (j===height-1-col.length) node.dataset.landing=symbols[queue[0]];
        else delete node.dataset.landing;
        node.textContent=symbols[token]||"";
        if(token===undefined) delete node.dataset.color;
        else node.dataset.color=token;
      });
    });
    if (focus>=0 && buttons[focus].disabled) {
      const available=buttons.find((b,j)=>j>focus && !b.disabled) || buttons.find(b=>!b.disabled);
      (available || actions.querySelector(".subtle")).focus();
    }
  }
  function discharge() {
    const visited=new Set(), gone=new Set();
    columns.forEach((column,x)=>column.forEach((token,y)=>{
      const origin=x*height+y;
      if(visited.has(origin)) return;
      const group=[origin];
      visited.add(origin);
      for(const pos of group) {
        const col=Math.floor(pos/height), row=pos%height;
        for(const [a,b] of [[col-1,row],[col+1,row],[col,row-1],[col,row+1]]) {
          const key=a*height+b;
          if(columns[a]?.[b]!==token || visited.has(key)) continue;
          group.push(key);
          visited.add(key);
        }
      }
      if(group.length>=3) group.forEach(k=>gone.add(k));
    }));
    if(!gone.size) return 0;
    columns.forEach((col,x)=>{columns[x]=col.filter((_,y)=>!gone.has(x*height+y));});
    return gone.size;
  }
  function drop(i) {
    if(!active || columns[i].length>=height) return;
    moves++;
    columns[i].push(queue.shift());
    refill();
    let chain=0, total=0, cleared;
    while((cleared=discharge())>0) {total+=cleared; chain++;}
    const distanceMoved=shift;
    if (moving) {
      // Rotate whole stacks, then check the new neighbors across the old seam.
      columns.push(...columns.splice(0,(width-shift)%width));
      while((cleared=discharge())>0) {total+=cleared; chain++;}
      shift=direction();
    }
    removed+=total;
    paint();
    const cell=buttons[i].children[height-columns[i].length];
    const reduceMotion=matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (moving && !reduceMotion) {
      for (const token of grid.querySelectorAll("[data-color]")) {
        token.animate([{transform:"translateX("+(-distanceMoved*55)+"%)",opacity:.4},
          {transform:"none",opacity:1}], {duration:180,easing:"ease-out"});
      }
    } else if (cell && !total && !reduceMotion) {
      const distance=buttons[i].getBoundingClientRect().top-cell.getBoundingClientRect().top;
      cell.animate([{transform:"translateY("+distance+"px)",opacity:.5},{transform:"none",opacity:1}],
                   {duration:180,easing:"ease-in"});
    }
    feedback.textContent=chain>1 ? t("連鎖 ","Chain ") + "×"+chain+"   +"+total : total ? "+"+total : "";
    if(removed>=goal) pass();
    else if(columns.every(col=>col.length===height)) {
      feedback.textContent=t("空きがありません。もう一度挑戦してください。","Board full. Start a new challenge.");
      report("retry");
    }
  }
  refill();
  paint();
});
