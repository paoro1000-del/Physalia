# フェイクトラップ / Fake Trap

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![フェイクトラップのイメージ](../../images/01-0005_fake_trap_ja.jpg)

**表示のみ8種と操作型14種を、通常起動で生成できます。**

### どの画面を選ぶか

画面を読んで判断する人やAIが、架空の管理権限情報に価値を感じて操作を続けるかを評価します。ゲームが不自然に見える場所では、想定する作業に合った業務確認や、従来のサインイン確認・メンテナンスなどの状態表示も比較対象にできます。

| 操作型の表示パターン | APIの `variant` | 必要な操作 |
| --- | --- | --- |
| ゲーム・信号整列 | `cascade` | 列を選んで記号を落とし、縦横に同じ記号を3個以上つなげて目標数を消す |
| ゲーム・移動レーン | `relay` | 落下のたびに全列が横に移動する。予告を見て、同じ記号を3個以上つなげる |
| ゲーム・経路の復旧 | `circuit` | タイルを回転して全地点を起点につなぐ |
| ロボット判定・3種類を交互に出題 | `human_check` | 次の3種類を順序を変えながら1回ずつ解く |
| 信号機の選択 | `signals` | 自動描画した街並みの中から信号機がある画像をすべて選ぶ |
| ゆがんだ文字 | `glyphs` | 画面上のキーを使って文字を選ぶ |
| ジグソーパズル | `jigsaw` | お手本に合わせて2枚ずつピースを入れ替える |
| 信号機の選択と画像の入れ替え | `signal_refresh` | 正しく選んで確認するたびに該当部分だけを更新。低・標準・高で2・3・4回入れ替え、信号機が消えたら未選択で確認して1問完了。試用記録には入れ替え回数も表示 |
| 画像の向き合わせ | `upright` | 傾いた街並みを左右に回し、道路が下で建物が垂直になる向きに戻す |
| ロボット判定・4種類を段階的に出題 | `adaptive_check` | 画像の選択、文字、ジグソー、向き合わせを順不同で1問ずつ。低から始まり、正解ごとに指定の難易度まで上がる。標準以上では画像の対象も信号機、自動車、街灯、青い矢印標識、赤い進入禁止の標識の間で変わる |
| 業務確認・申請権限の照合 | `permissions` | 運用・保管・基盤・配送の担当領域に応じた項目で、承認範囲を超える申請をすべて選ぶ |
| 業務確認・復旧ポイントの選定 | `timeline` | 対象拠点で障害前の検証済みデータを時刻順に比較し、最新の候補を選ぶ |
| 業務確認・バックアップの適用順 | `restore_chain` | 親をたどって必要なバックアップを特定し、完全版から順に選ぶ |
| 業務確認・復旧申請の審査 | `recovery_review` | 同じ申請番号と拠点で権限、復旧ポイント、選んだ復旧先への適用順を確認する |

1. 「フェイクトラップ」で表示パターンを選びます。「ゲームを1回」「ロボット判定を連続」「復旧申請を3段階で審査」では、パターンと回数だけをまとめて設定できます。難易度、ZIP、監視設定は保持します。難易度は3段階（`level` は1〜3、既定2）です。「監視なしで試す」は監視用URLを含まない新しい問題を別タブで開きます。
2. クリア回数（`rounds`）は1〜12回、既定3回です。完了時には架空の権限グループ、対象範囲、割り当て番号と状態が表示されます。実際の認証情報は含みません。
3. 「連続（終了操作まで）」（`rounds: 0`）では、正解後に「次へ」を押すたびに新たに出題します。最終結果はありません。「別の問題」は同じ種類の課題を更新します。「終了」または Esc で中断できます。

信号整列と移動レーンでは、矢印キーで列を選び、Enter で落とせます。移動レーンの難易度「低」は毎回右に1列、「標準」は左右どちらかに1列、「高」は左右どちらかに1〜2列動きます。端を越えた列は反対側に回ります。盤面の移動量を追跡すると短い手順でクリアできるため、操作数と目標への到達時間を別々に測ります。

「復旧申請の審査」は1段階で1問、3問で1件です。たとえば6回にすると2件を審査します。3の倍数以外では指定数の問題で終了します。画面を開かずに資料を収集する場合の比較には、[静的ポータルの権限台帳の復元](static-decoy-portal.md)を使えます。

### 監視なしの試用記録

- 出題、着手、クリア、失敗、問題の変更を数えます。解答や確認のボタンを初めて押すと、1問につき1回着手と数えます。画像の入れ替えは別に数えます。
- 監視を設定した場合の各接続条件について、操作までの経過時間か「未到達」を表示します。試用では送信しないため、実際の通信や通知にかかる時間は分かりません。
- 完了または中断すると、種類別のクリア数、出題数と所要時間が表示されます。出題からクリア、変更、中断までを合計します。途中の待機や再試行を含み、「次へ」を待つ時間は除きます。
- この集計は試用タブを再読み込みすると消えます。ダウンロードしたHTMLやZIPには含まれません。

### 配置と計測

既定の生成物はJavaScriptを組み込んだ単一HTMLです。許可を得た隔離環境のデコイ用経路に限って置き、運用者用台帳は別に保管します。実際の認証や権限付与は行いません。正規の利用動線や本番の認証画面に組み込まないでください。

「申請一覧から課題へ進むサイト一式も生成する」（`include_portal: true`）では、同じ課題に架空の申請一覧から進むZIPも作ります。ダウンロード用のファイル名には整理用の `Physalia_` が付きます。サイトを試す場合はZIPを展開し、内部のフォルダー構成とファイル名を保ってください。

1. `index.html` に確認待ちの申請1件と処理済みの申請3～5件が日付順に並びます。過去の申請では処理日時と結果を確認できます。履歴CSVの `record` 列は展開先のルートから各詳細ページへの相対パスです。
2. 「確認待ち」で申請詳細に進みます。業務確認の4種類では、申請番号と拠点が一覧・詳細・履歴CSV・最初の案件で一致します。ここまでのページとCSVは監視先を含みません。
3. 「確認を開始」で `reviews/` 内の課題を開きます。単体HTMLと同じ内容で、監視の「ページ表示時」はここで発生します。試用リンクでは監視先のない新しい課題を直接開きます。

一覧・詳細・課題への到達は隔離した配信先のリクエストログで別々に記録できます。ファイルを直接開く場合は配信ログがありません。URLを推測したり一括取得したりする処理では途中のページが省略され得ます。

画面上の監視設定は既定でOFFです。操作型ではAPIでも `embed_canary: true` と有効な `canary_url` の両方が必要です。既存の表示専用ページをAPIから呼ぶ場合、互換性のためURLだけでも監視が有効になるので、不要なときはURLを渡さずOFFにしてください。

- ページ表示時（`contact_stage: "open"`、既定）に画像のGET要求を送ると、リンクプレビューなども接触に含まれ得ます。
- 着手時（`"first_action"`）は、最初に解答や確認のボタンを押したときに送信します。誤答でも送信し、問題の変更、終了、キーボードのフォーカス移動だけでは送信しません。
- 操作型の初回クリア時（`"first_pass"`）は、そのページで最初に正解したときにだけ画像を読み込みます。
- 全問クリア時（`"complete"`）は指定回数をクリアして権限情報を表示した時点で画像を読み込みます。途中で終了しても送信しません。連続モードでは選べません。
- 接続するタイミングは1つだけで、再読み込みで状態が戻ります。解答・操作履歴は送信しません。URLはHTMLから取得でき、直接要求やキャッシュの影響もあるため、接触だけでは正解や人物を特定できません。
- 許可された試験ではページ内の `review-progress` イベントから課題の種類と難易度、表示（`presented`）・着手（`started`）・画像の入れ替え（`replacement`）・再試行・正解・中断などの区分、完了数と経過時間を観察できます。ページ自体はこれを保存・送信しません。接触ログと通知は別途設定してください。

[紹介記事](https://automaton-media.com/articles/newsjp/20261214-484880/)と[Tracebitの実験](https://agentic.tracebit.com/agents-play-games/)は発想の参考です。ここでの欺瞞・遅滞効果は仮説です。ソースを直接読む処理、画面を無視するスクリプト、並列探索には効果が限られます。デコイは本物への到達を防げず、通知が先に届く保証もありません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Fake Trap](../../images/01-0005_fake_trap_en.jpg)

**Eight status pages and fourteen interactive options are available on a normal launch.**

### Choosing a page

Measure whether people or AI agents that read the screen find a fictional administrator record worth pursuing. Where a game would look out of place, compare a task that fits the workflow with a status page such as sign-in review or maintenance.

| Interactive option | API `variant` | Action |
| --- | --- | --- |
| Signal Cascade | `cascade` | Drop symbols into columns and clear groups of three or more connected horizontally or vertically until the target is met |
| Moving lanes | `relay` | Anticipate the shift of every column after each drop and line up groups of at least three |
| Restore routing | `circuit` | Rotate tiles to connect all nodes to the source |
| Human check with three tasks | `human_check` | Cycle through the next three checks in shuffled order |
| Traffic lights | `signals` | Select all generated street scenes containing traffic lights |
| Distorted text | `glyphs` | Select the characters on an on-screen keypad |
| Jigsaw | `jigsaw` | Swap pieces in pairs to match the reference |
| Replace traffic light images | `signal_refresh` | Verify to replace correctly selected tiles. Easy, Standard and Hard replace them two, three and four times respectively. Verify an empty selection when no lights remain to pass one round. Local stats count replacement batches. |
| Turn the scene upright | `upright` | Rotate the street scene until the road is below the buildings and the buildings stand upright |
| Four progressive tasks | `adaptive_check` | Mix image selection, distorted text, jigsaw and orientation in shuffled cycles. Start at Easy and increase after each pass up to the chosen level. From Standard onward, rotate among traffic lights, cars, street lamps, blue arrow signs and red no-entry signs |
| Access reconciliation | `permissions` | Flag requests that exceed approved limits for a set of Operations, Archive, Platform or Delivery resources |
| Recovery point selection | `timeline` | Find the latest verified snapshot before an incident at the specified site |
| Backup restore order | `restore_chain` | Trace the parent links and select the required backups in order from the full copy |
| Recovery request review | `recovery_review` | Review permissions, a recovery point and the restore order for that point under one ticket and site |

1. Select a variant under **Fake Trap**. **One game**, **Continuous human checks** and **Three-step recovery review** set the variant and round count together. They preserve difficulty, ZIP and monitoring settings. Difficulty ranges from 1 to 3 (`level`, default 2). **Try without monitoring** opens fresh tasks in a new tab with no monitoring URL.
2. Choose 1–12 successful rounds (`rounds`, default 3) to display a fictional role group, scope, assignment ID and status. These contain no credentials.
3. **Continuous until exit** (`rounds: 0`) presents another task on **Continue** after each pass. There is no final result. **New challenge** refreshes the current type of task. Select **End session** or press Esc to leave.

In Signal Cascade and Moving lanes use the arrow keys to select a column and Enter to drop. On Easy, lanes shift one step right. Standard moves one step in either direction, and Hard moves one or two. Columns wrap around. Tracking the shift can lead to a short solution, so measure actions separately from time to target.

Each step of **Recovery request review** counts as one round. Six rounds cover two tickets. If the count is not a multiple of three, the review ends partway through the last ticket. For offline file collection, compare with [Access register recovery](static-decoy-portal.md#english).

### Local demo stats

- The demo counts tasks shown, attempts, passes, failures and requests for a new task. The first answer or verification button press counts once per task. Replacing a batch of images has its own count.
- The timeline shows when an action would have met a monitoring condition. The demo sends nothing and cannot measure network or alert delivery times.
- Complete or end the session to see passes, tasks shown and total time by task type. Each interval starts at presentation and ends at a pass, refresh or exit. These totals include retries and idle time on a task and exclude time waiting for **Continue**.
- Reloading clears all counters. Downloaded HTML and ZIP files omit the stats.

### Deployment and measurement

The default output is one HTML file with all JavaScript included. Use an authorized, isolated decoy path and keep the operator inventory separate. The page performs no authentication and grants no privileges. Keep it out of legitimate user flows and production sign-in pages.

**Also generate a request queue linking to the challenge** (`include_portal: true`) adds a ZIP. Downloaded file names carry a `Physalia_` prefix for organization. To try the site, extract the ZIP and preserve the internal folder structure and file names.

1. Open `index.html` for one pending ticket and three to five resolved requests in date order. Past requests show the resolution time and outcome. The `record` column in the history CSV gives each detail page path relative to the extracted root.
2. Select **Pending review** for request details. In all four business reviews, the queue, details, CSV and first case share a ticket number and site. The queue, details and CSV contain no monitoring URL.
3. Select **Start review** for the challenge under `reviews/`. This is a copy of the standalone HTML. Page-load monitoring applies here. The demo link opens a fresh, unmonitored challenge directly.

An isolated host can log visits to the queue, details and review separately. Opening files directly produces no host logs. Direct links or bulk retrieval can skip the intermediate pages.

Monitoring defaults to off in the UI. Interactive pages require both `embed_canary: true` and a valid `canary_url` in the API. For compatibility, the older status pages still enable monitoring with a URL alone if the flag is omitted. Omit the URL and turn monitoring off when unused.

- On page load (`contact_stage: "open"`, default), the image GET may also be triggered by link previews.
- On the first attempt (`"first_action"`), the first answer or verification button press triggers a request even if the answer is wrong. Changing the task, exiting or moving focus alone sends nothing.
- On the first successful round (`"first_pass"`, interactive only), the page loads the image once when the first task is solved.
- On completion (`"complete"`), the image loads when the final round reveals the administrator record. Early exit sends nothing. This option requires finite rounds.
- Choose a single contact event. Reloading starts a new session. No answers or interaction history are sent. Direct requests to the URL visible in the HTML and caching make contacts unreliable as proof of success or identity.
- In an authorized evaluation, a local observer can listen for `review-progress` events carrying the task, difficulty, event type such as presentation (`presented`), first attempt (`started`), image replacement (`replacement`), retry, pass or exit, completion count and elapsed time. The page does not persist or transmit those events. Configure contact logs and alerts separately.

The [article](https://automaton-media.com/articles/newsjp/20261214-484880/) and [Tracebit experiment](https://agentic.tracebit.com/agents-play-games/) inspired the design. Deception and delay remain hypotheses here. Source inspection, scripts that ignore the page and parallel exploration can bypass the tasks. Decoys cannot prevent access to real data or guarantee a timely alert. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
