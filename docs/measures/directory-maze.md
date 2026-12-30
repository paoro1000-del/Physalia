# ディレクトリ・メイズ / Directory Maze

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![ディレクトリ・メイズのイメージ](../../images/01-0012_directory_maze_ja.jpg)

**隔離評価用の試用版**　通常は無効です。`python app.py --preview-methods --open` で起動すると試せます。

### 仕組みと想定する脅威

業務シナリオに合わせた有限のフォルダー階層に架空文書を置き、静的HTMLで一覧をつなぎます。クローラーやスクリプトが収集する候補の選別にかかる時間を評価できます。

### 運用と限界

ルートを含め最大400フォルダー、各1〜3文書、合計16 MiBまでです。`index.html` を起点に探索し、別枝・親へのリンクの有無で所要時間を比較します。重複排除や並列化で差が縮まる可能性があります。配信ログとカナリアURLへの接触を区別し、配置内容とURLの対応表を含むJSONは非公開にしてください。

効果は設計上の仮説です。攻撃者がデコイを見抜く、無視する、別経路で本物に到達する場合もあり、検知や遅延は保証されません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Directory Maze](../../images/01-0012_directory_maze_en.jpg)

**Isolated preview** — disabled by default. Start with `python app.py --preview-methods --open`.

### How it works and the threat considered

A finite tree uses scenario-specific folders and document names linked by static HTML. Measure how long a crawler or script takes to collect and review the candidates.

### Operation and limitations

Start at `index.html` and compare runs with and without cross-links. Limits are 400 directories including the root, one to three documents per directory and 16 MiB in total. Deduplication and parallelism can reduce the difference. Distinguish serving logs from canary contacts. Keep the member inventory and URL mapping JSON private.

The effect is a design hypothesis. An intruder can identify or ignore decoys or reach the real target by another route; neither detection nor delay is guaranteed. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
