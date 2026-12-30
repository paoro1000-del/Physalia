# エンコーディング・メイズ / Encoding Maze

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![エンコーディング・メイズのイメージ](../../images/01-0013_encoding_maze_ja.jpg)

**隔離評価用の試用版**　通常は無効です。`python app.py --preview-methods --open` で起動すると試せます。

### 仕組みと想定する脅威

業務シナリオに沿う架空候補を1〜20件作成し、各候補に1〜8段の変換を適用します。複数の方式を選ぶと順序をシャッフルし、一巡するまで同じ方式を繰り返しません。

### 運用と限界

各段は `encoding` と `payload` を持つJSONです。生成上限は合計16 MiBです。運用者専用JSONの `decode_order` に従い復元し、復元前後のSHA-256を照合できます。暗号化ではなく、一括復元や並列解析が可能です。取得を別途監視してください。オフライン閲覧は通知されません。

効果は設計上の仮説です。攻撃者がデコイを見抜く、無視する、別経路で本物に到達する場合もあり、検知や遅延は保証されません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Encoding Maze](../../images/01-0013_encoding_maze_en.jpg)

**Isolated preview** — disabled by default. Start with `python app.py --preview-methods --open`.

### How it works and the threat considered

Each of 1–20 independent synthetic candidates uses 1–8 encoding layers. When multiple codecs are selected, each shuffled cycle uses every codec once before repeating.

### Operation and limitations

Each layer is JSON with `encoding` and `payload`. Total output is capped at 16 MiB. Use the private JSON to check digests before and after following `decode_order`. Encoding permits batch and parallel decoding and provides no confidentiality. Monitor retrieval separately. Offline reading does not alert.

The effect is a design hypothesis. An intruder can identify or ignore decoys or reach the real target by another route; neither detection nor delay is guaranteed. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
