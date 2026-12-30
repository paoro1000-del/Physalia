// Draw the artwork locally, including lighting, road markings and street furniture.
function street(c, subject) {
  const w = 300;
  c.save();
  c.scale(c.canvas.width / w, c.canvas.height / w);
  const sky = c.createLinearGradient(0, 0, 0, 210);
  const [zenith, horizon, wall, shadow] = pick([
    ["#77b8d9", "#ffe4c5", "#d7b8a3", "#6a657b"],
    ["#7faacc", "#d1f1ff", "#bcdbd9", "#547583"],
    ["#9c9ecd", "#ffcc92", "#f0b080", "#695c78"]
  ]);
  sky.addColorStop(0, zenith);
  sky.addColorStop(1, horizon);
  function rect(color, x, y, width, height) {
    c.fillStyle = color;
    c.fillRect(x,y,width,height);
  }
  function disk(color, x, y, radius) {
    c.fillStyle = color;
    c.beginPath();
    c.arc(x,y,radius,0,2*Math.PI);
    c.fill();
  }
  function poly(color, ...coords) {
    c.fillStyle = color;
    c.beginPath();
    for(let i=0; i<coords.length; i+=2) c.lineTo(coords[i],coords[i+1]);
    c.fill();
  }
  rect(sky,0,0,w,w);
  disk("#ffedc4",60+random(170),40+random(40),26);
  for(let i=0;i<9;i++) {
    const x = random(300), y = random(96);
    rect("#ffffff55",x,y,15+random(44),5);
    rect("#ffffff66",x+17,y-4,25,5);
  }
  for(let i=0;i<15;i++) {
    const y = 112+random(68);
    rect("#76899b8c",i*22,y,22,210-y);
  }
  const point = 130 + random(40);
  rect("#576270",0,207,300,93);
  poly("#e3ded4",0,210,point-20,207,0,295);
  poly("#c7beba",300,212,point+16,207,300,285);
  for (const side of [-1,1]) {
    c.save();
    if (side===1) { c.translate(300,0); c.scale(-1,1); }
    for (let i=3;i>=0;i--) {
      const x=i*32-8, y=10+random(47)+i*35;
      const bottom=227-i*6;
      rect(shadow,x,y,43,bottom-y);
      rect(wall,x,y,31,bottom-y);
      rect("#faf5df",x,y,31,3);
      rect("#477381",x+3,bottom-28,24,25);
      rect(i%2 ? "#c47554":"#2b6266",x,bottom-31,32,7);
      for (let row=y+10;row<bottom-43;row+=18) {
        for (const dx of [4,17]) {
          rect("#f5dac2",x+dx,row+1,9,12);
          rect(pick([shadow,"#466682","#f7dfac"]),x+dx,row,8,11);
        }
      }
    }
    const trunk = 17+random(57);
    rect("#765546",trunk,171,6,64);
    for (let i=0;i<14;i++) disk(pick(["#387c69","#6c9460","#96af70"]),trunk+random(35)-16,137+random(48),13+random(9));
    c.restore();
  }
  poly("#fff2cb",point-2,224,point,224,point-1,244,point-5,244);
  for(let i=-3;i<=3;i++) {
    const x = point+i*18;
    poly("#e0e0d6",x,254,x+11,254,x+15+i*6,272,x+i*6,272);
  }
  const x = pick([62, 78, 217, 232]);
  const y = 23+random(38);
  if (subject!=="vehicle") {
    rect("#243641",x-4,y+7,10,260-y);
    rect("#637985",x-3,y+10,3,255-y);
    rect("#313f4d",x-8,256,18,13);
  }
  c.translate(x,y);
  c.rotate((random(9)-4)/100);
  if (subject==="signal") {
    const frame = pick(["#223343","#273533","#d49030"]);
    rect(frame,-27,0,54,140);
    rect("#192b32",-23,4,46,132);
    const active = random(3);
    for(let i=0;i<3;i++) {
      const cy = 28+i*42;
      disk("#091723",0,cy,20);
      disk(["#853f41","#957540","#276658"][i],0,cy,15);
      if(active===i) {
        c.save();
        c.shadowColor=c.fillStyle=["#ff6156","#ffce63","#47ffa8"][i];
        c.shadowBlur=17;
        disk(c.fillStyle,0,cy,15);
        c.restore();
      }
      disk("#ffffff55",-5,cy-5,4);
    }
  } else if (subject==="stop") {
    disk("#f9efe4",0,59,47);
    disk("#cc4736",0,59,43);
    rect("#fff9ee",-31,50,62,18);
  } else if (subject==="direction") {
    disk("#f7f6e9",0,62,48);
    disk("#2564a3",0,62,43);
    poly("white",-7,89,-7,62,-23,62,0,34,23,62,7,62,7,89);
  } else if (subject==="lamp") {
    rect("#2e414e",-5,0,64,8);
    rect("#2e414e",-56,0,60,8);
    for(const dx of [-51,51]) {
      disk("#263c4b",dx,11,9);
      disk("#fff4cc",dx,33,19);
      rect("#263c4b",dx-20,14,40,8);
    }
  } else {
    c.translate(x>150?-42:40,220-y);
    rect("#243648",-55,12,20,33);
    rect("#243648",35,12,20,33);
    const paint=pick(["#d48745","#37838b","#b3574d"]);
    poly(paint,-64,30,-64,-8,-41,-54,41,-54,64,-8,64,30);
    poly("#234456",-48,-11,-35,-45,35,-45,48,-11);
    rect("#c6e0ea",-32,-40,60,5);
    rect("#172b33",-23,13,46,12);
    for (const dx of [-45,45]) disk("#fff4cf",dx,7,10);
  }
  c.restore();
}
