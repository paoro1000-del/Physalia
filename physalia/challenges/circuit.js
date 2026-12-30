tasks.set("circuit", () => {
  const n=difficulty+2, total=n*n;
  const ids=range(total);
  const delta=[-n,1,n,-1];
  const linked=(id,d)=> {
    const dest=id+delta[d];
    return dest>=0 && dest<total && (d!==1 || id%n!==n-1) && (d!==3 || id%n!==0);
  };
  // Build a connected tree, then rotate its nodes. A solved orientation always exists.
  const masks=ids.map(()=>0);
  const known=new Set([0]);
  while(known.size<total) {
    const edges=[];
    for(const id of known) {
      delta.forEach((step,d)=>{
        if(linked(id,d) && !known.has(id+step)) edges.push([id,d]);
      });
    }
    const [id,d]=pick(edges), dest=id+delta[d];
    masks[id]|=1<<d;
    masks[dest]|=1<<((d+2)%4);
    known.add(dest);
  }
  function rotate(i) { masks[i]=((masks[i]<<1)&15)|(masks[i]>>3); }
  for(const id of ids) {
    const turns=random(4);
    for(let j=0;j<turns;j++) rotate(id);
  }
  function connected() {
    const on=new Set([0]);
    for(const id of on) {
      delta.forEach((step,d)=>{
        const dest=id+step;
        if(linked(id,d) && masks[id]&(1<<d) && masks[dest]&(1<<((d+2)%4))) on.add(dest);
      });
    }
    return on;
  }
  if(connected().size===total) rotate(0);
  heading(t("すべての端末を接続","Reconnect all nodes"),
    t("タイルを押すと右に90度回転します。左上の起点から全端末につないでください。",
      "Turn tiles clockwise by tapping them. Connect every node to the top-left source."));
  const status=element(stage,"p","","console");
  const board=element(stage,"div","","grid circuit");
  board.style.setProperty("--cols",n);
  const tiles=ids.map(id=>{
    const tile=button(board,"",()=>{rotate(id);paint();feedback.textContent="";});
    return canvas(tile,148,148);
  });
  function paint() {
    const on=connected();
    status.textContent=t("接続済み ","Connected ")+on.size+" / "+total;
    tiles.forEach((c,id)=>{
      const lit=on.has(id);
      c.clearRect(0,0,148,148);
      c.save();
      c.translate(74,74);
      c.strokeStyle=lit?"#62e6cd":"#738ea9";
      c.lineWidth=12;
      const directions=[];
      for(let d=0;d<4;d++) {
        if(masks[id]&(1<<d)) {
          directions.push(["↑","→","↓","←"][d]);
          c.beginPath(); c.moveTo(0,0); c.lineTo(0,-74); c.stroke();
        }
        c.rotate(Math.PI/2);
      }
      c.fillStyle="#14273d";
      c.beginPath(); c.arc(0,0,id===0?31:19,0,2*Math.PI); c.fill(); c.stroke();
      if(lit) {
        c.fillStyle=id===0?"#ffb46c":"#62e6cd";
        c.beginPath(); c.arc(0,0,id===0?15:6,0,2*Math.PI); c.fill();
      }
      c.restore();
      const description=t("端末 ","Node ")+(id+1)+" "+directions.join("")+(lit?" ✓":"");
      c.canvas.parentElement.setAttribute("aria-label",description);
    });
  }
  paint();
  check(()=>connected().size===total, t("起点に未接続の端末があります。","Some nodes are still disconnected."));
});
