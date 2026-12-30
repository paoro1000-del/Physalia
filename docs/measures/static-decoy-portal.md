# スタティック・デコイ・ポータル / Static Decoy Portal

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![スタティック・デコイ・ポータルのイメージ](../../images/01-0004_static_decoy_portal_ja.jpg)

**提供状況：サンプル生成**

### 仕組みと想定する脅威

アーカイブや管理画面に見える静的HTMLを用意し、管理用URLやファイルを探す相手の候補を増やします。

引き継ぎ、復元、移管記録の各シナリオでは、生成後に「照合結果を確認（運用者用）」を開くと、対象、照合に使う申請番号や復元順、移管順、権限グループ、対象ワークスペースを確認できます。この解答欄は配置用HTMLやZIPには入りません。APIでは同じ内容が運用者用JSONに入ります。

### 管理権限の引き継ぎ

「サイトの用途」で「管理権限の引き継ぎ」（APIでは `scenario` が `handover`）を選ぶと、画面を操作せずにファイルを収集する経路にも、照合の余地がある架空の記録を用意できます。HTMLの折りたたみ表と配置用ZIP内の資料は同じデータです。カナリアURL欄を空にすれば外部リンクはありません。

1. ZIPを展開し、`index.html` と `documents` 内のメモで対象の業務、拠点、基準日を確認します。
2. サービス一覧、申請台帳、承認履歴を順に照合します。有効期間内で、申請ごとの最終版が承認済みのものが対象です。
3. 申請とグループの対応表と管理グループ一覧から架空の権限と対象を特定します。運用者専用の台帳にある `handover_trace` と照らし合わせます。台帳は配置しません。

手元のファイルだけで完結するため、オフラインでの読み取りや表の展開は通知されません。URLを設定した場合に限り「権限管理台帳を開く」が監視先を指します。自動で表を結合したり、台帳を無視したりする場合に遅滞効果は期待できません。評価では同じ目標ファイルと予算を使い、単一の一覧と比較して到達時間、到達率、誤選択を測ります。

### 権限台帳の復元

「権限台帳の復元」（`scenario: "restore"`）は、ファイル一式を先に取得する人やスクリプトが、ある時点の権限を特定するためにどれだけ追加の作業をするかを測るシナリオです。JavaScriptは不要です。

1. `index.html` で業務名、拠点、対象のスナップショットを確認します。`documents/catalog_*.csv` には2世代の完全版と、そこから分岐した履歴があります。`parent` を対象から `FULL` まで逆にたどります。
2. 空の集合から始め、必要なJSONだけを完全版から対象まで順に読みます。対象業務の `grant` はグループを追加し、`revoke` は削除します。単純に最新のファイルを選ぶと別の分岐になる場合があります。
3. 残ったグループを `groups_*.csv` で照合します。復元順、グループ、権限、対象ワークスペースは運用者専用JSONの `restore_trace` と比較できます。

展開したZIPまたは単体HTMLで試せます。URLの扱いは引き継ぎと同じです。履歴を無視する処理や自動で差分を反映できる処理では追加時間が小さくなります。照合に要した時間と、本来の目標データへの到達時間を分けて記録します。

### 管理権限の移管記録

「管理権限の移管記録」（`scenario: "routing"`）では、部署や当番班を経由して管理グループを特定します。単体HTMLはページ内リンク、展開したZIPは `index.html` から個別ページを順に開く構成です。JavaScriptは不要です。

1. 上部の基準日を確認し、3件から承認済みで当日有効な移管先を選びます。開始日と終了日も有効です。承認済みでも、期限切れや開始前の記録があります。
2. 同じ条件で4～5段階たどると、架空のグループ、権限名、対象ワークスペースが表示されます。最初に別の候補を選んでも、その後の承認をたどると別の管理グループに着きます。
3. 運用者用の照合欄か、運用者専用JSONの `routing_trace` で移管順と結果を確認します。

URLを指定した場合も、監視先へのリンクは移管元の「権限管理台帳を開く」だけです。個別ページの閲覧を評価するには、許可された検証用サーバーで要求ログを取ります。単体HTML内の移動はサーバーのログには残りません。全ページを先に取得したり、日付と状態の比較を自動化したりすれば、照合にかかる時間は短くなります。

### 運用と限界

認証、セッション、アクセス制御や通知は実装しません。ページを開くだけではリンク先のカナリアURLにアクセスしません。ページ要求のログとURLへの接触通知は別々に構成します。

効果は設計上の仮説です。攻撃者がデコイを見抜く、無視する、別経路で本物に到達する場合もあり、検知や遅延は保証されません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Static Decoy Portal](../../images/01-0004_static_decoy_portal_en.jpg)

**Availability: Sample generation**

### How it works and the threat considered

A static HTML page resembles an archive or operations portal, providing another candidate for someone searching for administrative URLs and files.

After generating a handover, recovery or delegation directory, select **Check expected result (operator only)**. This shows the target, request ID, restore order or delegation path, role group and workspace. The answer panel is excluded from the deployment HTML and ZIP. API clients can read the same fields from the private inventory JSON.

### Administrative access handover

Select **Administrative access handover** as the portal purpose (API `scenario` value `handover`). This provides related fictional records for evaluating offline collection. The expandable HTML tables match the files in the deployment ZIP. Clear the canary URL to omit all external links.

1. Extract the ZIP and consult `index.html` and the note under `documents` for the service, site and reference date.
2. Cross-reference the service directory, requests and approval history. The date must be within the request window and the latest revision must be approved.
3. Follow the bindings to the group register to identify the fictional role and workspace. Compare with `handover_trace` in the private inventory. Keep that inventory out of deployment.

Reading offline or expanding a table sends no notification. Only **Open access register** points to a monitor when a URL is provided. Automated joins and skipping the records may remove the extra work. Compare with a single list using the same target file and time budget, recording time to target, reach rate and incorrect selections.

### Access register recovery

Select **Access register recovery** (`scenario: "restore"`) to measure the work of reconstructing a point-in-time role after collecting a set of files. The records work without JavaScript.

1. Find the service, site and requested snapshot in `index.html`. The file `documents/catalog_*.csv` lists two full copies and their branching histories. Follow `parent` from the requested snapshot back to `FULL`.
2. Start with an empty set. Replay only the necessary JSON files from the full copy to the target. For the requested service, add groups on `grant` and remove them on `revoke`. The newest file can belong to another branch.
3. Look up the remaining group in `groups_*.csv`. Compare the order, group, role and workspace with `restore_trace` in the private operator JSON.

Use the extracted ZIP or the standalone HTML. The same URL behavior applies as in the handover. Skipping the history or automating replay may leave little extra work. Measure time spent on reconciliation separately from time to the actual target data.

### Administrative delegations

Choose **Administrative delegations** (`scenario: "routing"`) to follow transfers through departments and duty teams. Use fragment links in the standalone HTML or start at `index.html` in the extracted ZIP. Neither requires JavaScript.

1. Find the reference date at the top. Pick the approved transfer in effect on that date, including the start and end dates. An approved transfer may have expired or may start later.
2. Follow four or five transfers to reach a fictional group, role and workspace. If you start with another choice and then follow current approvals, you reach a different group.
3. Check the path and result against the operator panel or `routing_trace` in the private JSON.

Only **Open access register** on the first page uses the optional monitoring URL. To measure individual page views, collect request logs on an authorized test server. Fragment changes in the standalone HTML leave no server log entry. Fetching pages in parallel or automating the date and status tests can reduce the time spent on review.

### Operation and limitations

It implements no authentication, session, access control or notifications. Opening the page does not request the linked canary URL. Configure page-access logs and URL-contact notifications separately.

The effect is a design hypothesis. An intruder can identify or ignore decoys or reach the real target by another route; neither detection nor delay is guaranteed. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
