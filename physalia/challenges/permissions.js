tasks.set("permissions", review => {
  const access=t(["閲覧","編集","管理"],["Read","Edit","Admin"]);
  const catalogs = {
    Operations: t(
      ["月次報告","予算計画","請求明細","契約書","業務日報","請求履歴","受注一覧","支払予定","見積書","発注台帳"],
      ["Monthly reports","Budget plans","Invoice items","Contracts","Daily log","Billing history","Orders","Payment schedule","Quotes","Purchase ledger"]
    ),
    Archive: t(
      ["保存期間","保管台帳","廃棄申請","閲覧履歴","保管庫一覧","復元履歴","移管記録","索引管理","版管理","監査記録"],
      ["Retention periods","Records register","Disposal requests","Access history","Vault list","Restore history","Transfer logs","Search index","Versions","Audit records"]
    ),
    Platform: t(
      ["稼働状況","保守予定","構成管理","変更申請","監視設定","リリース履歴","障害記録","検証環境","容量計画","運用手順"],
      ["Service health","Maintenance","Configuration","Change requests","Monitoring","Release history","Incidents","Test environment","Capacity plan","Runbooks"]
    ),
    Delivery: t(
      ["出荷予定","配送依頼","荷受記録","配車計画","配送履歴","返品管理","納品明細","在庫一覧","入庫伝票","配送区分"],
      ["Dispatch plan","Delivery requests","Goods received","Fleet schedule","Shipment history","Returns","Delivery notes","Stock list","Warehouse receipts","Service levels"]
    )
  };
  const services = shuffle(catalogs[scope]).slice(0, 3 + 2*difficulty);
  heading(t("承認範囲を超える申請をすべて選択","Select all requests exceeding approval"),
    t("権限は 閲覧 → 編集 → 管理 の順に強くなります。","Permissions increase from Read to Edit to Admin."));
  const badge=element(stage,"div","","console");
  element(badge,"span",review.site+" / "+scope);
  element(badge,"small",review.ticket);
  const chosen=new Set(), excess=new Set();
  const change=new Set(shuffle(range(services.length)).slice(0,1+random(difficulty+1)));
  services.forEach((service,i)=>{
    const higher=change.has(i);
    const approved=higher ? random(2) : random(3);
    const asked=higher ? approved+1+random(2-approved) : random(approved+1);
    if(asked>approved) excess.add(i);
    const row=selectable(stage,"",on=>on?chosen.add(i):chosen.delete(i),"row");
    element(row,"span",service);
    element(row,"small",t("承認 ","Limit ")+access[approved]);
    element(row,"strong",t("申請 ","Request ")+access[asked]);
  });
  check(()=>chosen.size===excess.size && [...excess].every(i=>chosen.has(i)),
        t("承認と申請の差分が一致しません。","The selected differences do not match."));
});
