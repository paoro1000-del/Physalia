# インフィニット・ストリーム / Infinite Stream

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![インフィニット・ストリームのイメージ](../../images/01-0011_infinite_stream_ja.jpg)

**隔離評価用の試用版**　通常は無効です。`python app.py --preview-methods --open` で起動すると試せます。

### 仕組みと想定する脅威

認証付きのローカル配信サーバーで、全量取得を待つクライアントの挙動を評価します。試用版は1回の取得につき60秒または1 MiBのいずれかに達した時点で配信を終了します。

### 運用と限界

配置ZIPのREADMEに従ってPython 3.11以降で起動します。配信用・停止用トークンは別の非公開JSONにあります。合計1〜64 KiB/秒、同時1〜8接続で、複数要求の累積上限はありません。開始・終了イベントを収集し、停止は管理用トークンで行います。部分取得や並列探索で待機を回避できます。

効果は設計上の仮説です。攻撃者がデコイを見抜く、無視する、別経路で本物に到達する場合もあり、検知や遅延は保証されません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Infinite Stream](../../images/01-0011_infinite_stream_en.jpg)

**Isolated preview** — disabled by default. Start with `python app.py --preview-methods --open`.

### How it works and the threat considered

Use an authenticated loopback server to study clients that wait for a complete download. Each preview download ends after 60 seconds or 1 MiB, whichever comes first.

### Operation and limitations

Follow the deployment ZIP README using Python 3.11+. Keep the separate JSON containing the access and stop tokens private. Limits are 1–64 KiB/s shared across 1–8 streams, with no cumulative quota. Collect start and end events and use the admin token to stop delivery. Partial downloads or parallel tasks can bypass the wait.

The effect is a design hypothesis. An intruder can identify or ignore decoys or reach the real target by another route; neither detection nor delay is guaranteed. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
