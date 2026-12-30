tasks.set("timeline", review => {
  const format=minutes=>String(Math.floor(minutes/60)).padStart(2,"0")+":"+String(minutes%60).padStart(2,"0");
  const zones=shuffle(["AP-01","EU-02","US-03","AP-04"]);
  zones.unshift(...zones.splice(zones.indexOf(review.site), 1));
  const cutoff=300+random(990);
  const last=cutoff-12-random(50);
  const tag=pick(["ARC","BKP","DB","SNP"]);
  const ready=t("検証済","Verified");
  heading(t("利用できる最新の復旧ポイントを選択","Select the latest usable recovery point"),
    t("指定の拠点で、障害発生時刻より前に検証済みとなったものを1件選びます。","Choose one verified snapshot from the specified site strictly before the incident."));
  const details=element(stage,"dl","","record");
  element(details,"dt",t("復旧申請","Recovery request"));
  element(details,"dd",review.ticket);
  element(details,"dt",t("拠点","Site"));
  element(details,"dd",zones[0]);
  element(details,"dt",t("障害発生","Incident"));
  element(details,"dd",format(cutoff)+" UTC");
  const options=[
    {time:last, site:zones[0], status:ready},
    {time:last-12-random(70), site:zones[0], status:ready},
    {time:last+3, site:zones[1], status:ready},
    {time:cutoff-1, site:zones[0], status:t("保留","Pending")},
    {time:cutoff+random(70), site:zones[0], status:ready}
  ];
  for(let i=1;i<difficulty;i++) {
    options.push({time:last-i*9, site:zones[0], status:ready},
                 {time:cutoff+i, site:zones[i], status:t("検証中","Review")});
  }
  const records=shuffle(options);
  const first=100+random(800);
  const snapshot=i=>tag+"-"+(first+i);
  let selected=null;
  const buttons=records.map((item,i)=>{
    const row=button(stage,"",()=>{
      selected=item;
      buttons.forEach(b=>b.setAttribute("aria-pressed",String(b===row)));
      feedback.textContent="";
    },"row");
    row.setAttribute("aria-pressed","false");
    element(row,"span",snapshot(i)+" · "+item.site);
    element(row,"strong",format(item.time));
    element(row,"small",item.status);
    return row;
  });
  check(()=>{
    if (selected!==options[0]) return false;
    review.snapshot=snapshot(records.indexOf(selected));
    return true;
  },t("拠点・時刻・検証状態を確認してください。","Check the site, time and verification status."));
});
