tasks.set("jigsaw", () => {
  heading(t("ピースを入れ替えて画像を復元", "Swap pieces to restore the picture"),
    t("入れ替える2枚を順に選びます。下の見本と同じにしてください。", "Select any two pieces to swap. Match the reference below."));
  const n = difficulty + 1, size = 720, unit = size / n;
  const positions = range(n*n);
  const pieces = shuffle(positions);
  if (pieces.every((piece,i) => piece === i)) pieces.reverse();
  const board = element(stage, "div", "", "puzzle");
  const c = canvas(board, size, size);
  const grid = element(board,"div","","grid");
  grid.style.setProperty("--cols",n);
  const reference=element(stage,"div","","reference");
  element(reference,"span",t("完成見本","Reference"));
  const art=canvas(reference,size,size);
  street(art,pick(["lamp","vehicle","signal","direction"]));
  let selected=-1;
  function outline(piece) {
    const path=new Path2D();
    path.moveTo(0,0);
    // Opposite edges of each adjoining pair use the same tab in reverse.
    const row=Math.floor(piece/n), col=piece%n;
    const edges=[row ? -1:0, col<n-1 ? 1:0, row<n-1 ? 1:0, col ? -1:0];
    const line=[[1,0,0,0],[0,1,1,0],[-1,0,1,1],[0,-1,0,1]];
    edges.forEach((sign,i) => {
      const [dx,dy,x,y]=line[i];
      const point=(u,v) => [unit*(x+dx*u+dy*v*sign),unit*(y+dy*u-dx*v*sign)];
      path.lineTo(...point(.42,0));
      if (sign) {
        path.bezierCurveTo(...point(.47,.05),...point(.32,.16),...point(.5,.16));
        path.bezierCurveTo(...point(.68,.16),...point(.53,.05),...point(.58,0));
      }
      path.lineTo(...point(1,0));
    });
    path.closePath();
    return path;
  }
  const shapes=positions.map(outline);
  function paint() {
    c.fillStyle="#d2dfdd";
    c.fillRect(0,0,size,size);
    const order=positions.filter(i=>i!==selected);
    if (selected!==-1) order.push(selected);
    for(const i of order) {
      const tile=pieces[i];
      c.save();
      c.translate(i%n*unit, Math.floor(i/n)*unit);
      c.clip(shapes[tile]);
      c.drawImage(art.canvas,-tile%n*unit,-Math.floor(tile/n)*unit);
      c.lineWidth=5;
      c.strokeStyle="#ffffffdb";
      c.stroke(shapes[tile]);
      c.restore();
    }
  }
  function choose(i) {
    if(selected<0) selected=i;
    else {
      [pieces[selected],pieces[i]]=[pieces[i],pieces[selected]];
      selected=-1;
    }
    cells.forEach((cell,k)=>cell.setAttribute("aria-pressed",String(k===selected)));
    paint();
    feedback.textContent="";
  }
  const cells=positions.map(i => {
    const cell=button(grid,"",()=>choose(i));
    cell.setAttribute("aria-label", t("ピース ","Piece ") + (i+1));
    cell.setAttribute("aria-pressed","false");
    return cell;
  });
  paint();
  check(()=>pieces.every((piece,i)=>piece===i));
});
