# ランサムウェア・デコイフラッド / Ransomware Decoy Flood

[日本語](#日本語) | [English](#english) | [対策一覧 / Measures](../../.github/README.md#security-measures-and-対策一覧)

## 日本語

![ランサムウェア・デコイフラッドのイメージ](../../images/01-0006_ransomware_decoy_flood_ja.jpg)

**隔離評価用の試用版**　通常は無効です。`python app.py --preview-methods --open` で起動すると試せます。

### 仕組みと想定する脅威

架空の業務ファイル4〜8個と、内容の変化や削除を記録する監視スクリプトを別々に作成します。補充したファイルも再探索された場合に、追加の処理時間が生じるかを評価します。

### 運用と限界

スクリプトとログは展開先の外に置き、Python 3.11以降で `--check` と展開先を指定して照合します。監視時は `--check` を外します。既定で約1秒間隔、1回の起動につき補充は最大32個・合計65,536バイトです。`--max-files 0` で監視だけにできます。読み取りは検知せず見逃しや誤検知もあります。実データの破壊が先行し得て、暗号化の停止や復元は行いません。

効果は設計上の仮説です。攻撃者がデコイを見抜く、無視する、別経路で本物に到達する場合もあり、検知や遅延は保証されません。[配置・検知・対応](../deployment_ja.md)と[評価方法](../deception_evaluation.md)を参照してください。

## English

![Illustration of Ransomware Decoy Flood](../../images/01-0006_ransomware_decoy_flood_en.jpg)

**Isolated preview** — disabled by default. Start with `python app.py --preview-methods --open`.

### How it works and the threat considered

A separate monitor records content changes and deletions of four to eight synthetic business files. Measure whether rediscovery of replacements adds processing time.

### Operation and limitations

Keep the script and log outside the extraction folder. Use Python 3.11+ with `--check` and the folder path to verify the files. Omit `--check` to monitor. Each run adds up to 32 files and 65,536 bytes. Use `--max-files 0` for monitoring only. Polling defaults to one second, misses reads and can miss changes or produce false alarms. Real data may be damaged first. The script cannot stop encryption or restore files.

The effect is a design hypothesis. An intruder can identify or ignore decoys or reach the real target by another route; neither detection nor delay is guaranteed. See [deployment and response](../deployment_en.md) and [evaluation](../deception_evaluation.md).
