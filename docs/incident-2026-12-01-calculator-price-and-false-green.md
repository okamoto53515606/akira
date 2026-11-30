# インシデント 2026-12-01（後半）— 計算機だけプロモ価格のまま／ゲートとレビューの「静かな緑」

## 0. 前提

| 項目 | 内容 |
|---|---|
| 対象 | 2026-12-01 の自動ラン（05:11〜05:37 JST）と追いラン2回（06:52〜07:04 / 07:11〜07:23）、および okamo 指摘「トークン計算機の Gemini Carbon と Gemini Argon の価格がプロモ価格（11/30まで）のまま。pricing の方は変更できてるが、calculator のほうは更新漏れ」 |
| 見ているもの | 日報（`/reports/2026-12-01.html`）、CloudWatch ログ（`cloudwatchlog/2026-12-01.txt` 7,324行）、公開中の `data/models.json` と `/pricing/`、台帳 `/workspace/data/facts.json`、trace（`akira-trace` の `delegate.request`） |
| 実行環境 | ECS Fargate `akira-daily`（`:latest` 参照）。コードは ECR イメージ、`/workspace/tools/*.py` のゲートと描画器は S3 `akira-workspace` から起動時に復元 |
| 台帳の位置づけ | `facts.json` が唯一の真実。`/pricing/` の表も `data/models.json`（計算機）も台帳から描画する |
| 当日の費用 | 135.0 + 18.6 + 32.1 = **約186円**（月予算9,300円） |

## 1. 事象

| # | 事象 | 実測 | 原因 |
|---|---|---|---|
| A | **計算機だけ導入価格（〜11/30）のまま** | `/pricing/` の Gemini 4 Argon/Carbon = `$4.00/$20.00`。公開中の `/data/models.json` は `2.0/10.0`。**GPT-5.6 Sol も `4.0/20.0`**（台帳は `5.0/30.0`） | `render_site.render_models_json` が**新規行の追加しかしていなかった**。`cur["updated"]` も `2026-11-29` のままで、12-01 は一度も書き換わっていない |
| B | 価格のズレを**誰も検出できない** | 12-01 の日報は「公開契約チェック: 違反 0 件」「self_check: ERROR 0」「verify_published_contracts: 違反 0 件」 | C1（スキーマ）・C5（台帳のGAが計算機に在るか）・C7（ローカルと公開の差）・`ga-not-in-calculator` は**名前の有無しか見ていない** |
| C | 05:11 のランは「pricing も models.json も $4/$20 で一致」と**報告した**（実際は models.json は 2/10） | ログ 05:29:24「The engineer says the pricing was ALREADY $4/$20 in the pages and models.json — it found them already current」→ 同じ行で Akira 自身が「ledger still had 2.0/10.0 ... but did it update facts.json?」と疑っている | 確認したのは**料金表のHTML**だけ。計算機の実体（`data/models.json`）を読んでいない |
| D | **`self_check` が「実行できず」でも「公開可」と言う** | ゲートのスクリプトが1本も無い状態で実行 → 8本すべて `実行できず` と表示し、判定は **公開可（ERROR 0）** | `_run_gate` が 127 を返すと `continue` するだけで、ERROR にも WARN にも数えていなかった |
| E | WARN 287 の**中身が見えない** | `ERROR 0（WARN 287）` と出して「既存の long-text・og:title 語句差など」と要約。実際は 285 が page_shape（long-text/no-figure）で、shared-text 1・sot-drift 1・og:title 語句差 1 が**埋もれていた** | ゲートごとに先頭2件だけ表示し、件数の多い種類が少ない種類を隠す |
| F | **GPT税理士のレビューが空振りした** | 07:18:57 に `list_local_files` + `file_read` を9回呼び、07:19:08「対象のローカルHTMLは確認できませんでした」→ そのまま「公開を止める指摘はありません」 | 依頼文が `/tmp/site/pricing/index.html・/tmp/site/en/pricing/index.html`（**「・」区切り**）。レビュー側はその文字列を1パスとして読もうとして失敗した（`file_read` は cwd `/app` 基準で、`list_local_files` が返す相対パスも解決しない） |

## 2. 打ち手

### A/B. 計算機の値を台帳へ追随させる（描画＋2つのゲート）

`render_site.render_models_json` に既存行の同期を足した。**同名で基準が複数ある行は触らない**のが要点。

```
calc_price_targets(rows, facts) -> {行index: 台帳の price}
  ・台帳の price（input/output）を持つレコードを名前で束ねる（shown_on に calculator が無いものは除外）
  ・計算機に同名の行が2本以上ある名前 → 判定しない（DeepSeek のオフピーク/ピーク行）
  ・台帳側で同じ名前の単価が2つ以上ある名前 → 判定しない（どちらが正か決められない）
  ・残り（同名1行・台帳1値）だけ input/output/note/label/provider を台帳へ合わせる
```

- `check_facts_consistency.py` に **`calc-price-drift`（ERROR）** を追加。公開前のローカルゲートで止まる。
- `tools.py` の公開契約に **C8 `_published_calculator_price_drift()`** を追加。**公開中の現物**の値を見る。
- `prompts.py` の `SITE_RULES`／`CLAUDE_ENGINEER_PROMPT` に「単価を変えたら計算機まで通す。確認は料金表と `data/models.json` の**両方**を grep」を追加。

### D/E. `self_check` の判定と内訳

- ゲートが実行できない（`rc=127` / タイムアウト / 出力に ERROR が無いのに `rc=1`）を **判定不能**として数える。判定は `公開可` ではなく `**判定不能**（ゲート N 本が実行できない。公開しない）`。
- WARN を**種類別**に集計し、**珍しい種類から**見本を出す（`long-text 5, shared-text 1` のように内訳を1行で出したうえで、件数の少ない種類の実例を先に表示）。ゲートが付ける「… 他 N 件」の要約行は種類に数えない。

### F. パスの解釈を1本化（`read_site_file`）

`tools.read_site_file(path, mode, pattern, start_line, end_line, max_chars)` を追加し、GPT税理士・Geminiママ・エンジニア・Akira本体に配布した。

- `SITE_LOCAL_DIR` 基準で**相対パスも絶対パスも**受ける（`file_read` の cwd 依存を外す）。
- 区切りは `,` `、` `・` `;` 改行。2026-12-01 の依頼文がそのまま読める。
- `mode="search"`（正規表現・一致行のみ）／`mode="lines"`／`mode="view"`。無いファイルは `NOT FOUND: <絶対パス>` を返す（黙って空にしない）。
- `SITE_LOCAL_DIR` の外は拒否（`/etc/passwd` などは `NOT FOUND: … path は … 配下に限定されています`）。
- プロンプトにも「パスは1行に1本。`・` で並べるな」「読めなかったことを指摘として返す（読めていないファイルを根拠に合格を出さない）」を追加。

## 3. 検証

- `test_regression_20261201b.py` **29/29 PASS**（ネットワーク・AWS・LLM 不使用）。
  実データで「古い `models.json` + 現在の台帳」を通し、`2.0/10.0 → 4.0/20.0`（Argon/Carbon）、`5.0/30.0`（GPT-5.6 Sol）になり、DeepSeek の2行（0.66/1.98・1.32/3.96）は**変わらない**ことを確認。2回目の描画は変更なし（冪等）。
- 既存の回帰: 11-19 ALL PASS / 11-21 96 / 11-22 20 / 11-24 8 / 11-27 35 / 11-28 38 / 11-29 44 / 12-01 78 — すべて 0 failed。
- ゲートの発火: 古い `models.json` で `calc-price-drift` が **3件**（Argon・Carbon・Sol）、描き直すと **0件**。C8 も同じ。
- `self_check` の再現: ゲートを置かないディレクトリで実行 → 判定が **判定不能** になり、`check_page_shape.py` 名を列挙する。
- イメージ内検品: `read_site_file` / `_published_calculator_price_drift` / `SITE_RULES` の新規約が入っていることを確認。

### デプロイ

| 対象 | 内容 |
|---|---|
| ECR `:latest` | `sha256:dc99127b5dd3cbc6af6a760eddd662550a3b312a72bcfb795f8970d24f5549d3`（`tools.py` / `main.py` / `prompts.py`） |
| S3 `akira-workspace/tools/` | `render_site.py`（59,513B）・`check_facts_consistency.py`（20,184B）・`self_check.py`（12,200B） |
| DynamoDB `akira-config` | `site_plan` の先頭に **CALC-PRICE-SYNC**（合格条件は grep の件数）を追加。`grok-47-fast-…` の誤検知メモを訂正。7,523字 |

タスク定義は `:latest` 参照なので更新不要。ゲートと描画器は S3 から起動時に復元されるため、**イメージの再ビルドは `tools.py` / `main.py` / `prompts.py` の3本のため**。

## 4. 自律再実行（Fargate を手動起動）

`aws ecs run-task --cluster akira --task-definition akira-daily`（08:31:35〜08:53:17 JST・**21分42秒・exit 0**・約70.3円、当月256円）。依頼文は書かず、`site_plan` の先頭に置いた **CALC-PRICE-SYNC** を Akira に選ばせた。

- 起動直後の公開契約チェックが **違反 3件**（Argon/Carbon/Sol の単価ズレ）を検出。`[起動時] 計算機データの自動復元: skipped`（公開中のデータが契約を満たしていないため復元しない＝設計どおり）。
- **CALC-PRICE-SYNC ✅** `render_site` → `publish_and_verify` で `data/models.json` が追随。公開中の実測で Argon/Carbon = `4.0/20.0`、GPT-5.6 Sol = `5.0/30.0`、`updated=2026-12-01`。`?v=` と `fx-rate`（155）も維持。
- **QWEN38-FRESH ✅**（監査 ERROR 1 → 0）`/qwen-3-8-flash/` の「2026-11-14 追記」バナーが「qwen4-max は単価未公表」と**誤情報**を書いていた（実際は 11-15 に GA・$1.50/$4.50）。現在形に置換、日英同時、OG 再生成。
- **SOL-PROMO-END ✅** `/pricing/` の注記が「プロモ $4/$20」現行のように読めた。11-30 終了・$5.00/$30.00 に修正。
- 副産物: **Qwen4-Max のコンテキスト仕様が台帳ごと誤り**（公式逐語は Max Output 128K / thinking 256K。当サイトは 131K / 262K）。台帳20箇所と料金表・年表・中国AI総覧の日英まで修正。
- 最終: `self_check` **ERROR 0**、公開契約 **違反 0件**、`verify_published_contracts` 違反 0、日報 79件を公開。
- **新しい WARN 内訳が効いた**: 日報が「WARN 287（batch-api-pricing の long-text/no-figure/monotone、EN og:title 52ページ、timeline の共有文）」と**種類を列挙**した。従来は「287件」だけで、shared-text と og:title は埋もれていた。
- 次ランの先頭: `/gpt-5-6-sol/` のヒーロー直下が `$4.00/$20.00`（プロモ）のまま・lead が「現行フラッグシップ」（実際は旧版）。監査 R2 は追記バナーしか見ないので機械は黙る。

## 5. 前提が変わったときの要注意事項

| 前提 | 崩れたときの影響 |
|---|---|
| 計算機の行名は**同名1行**が原則（例外は DeepSeek のオフピーク/ピーク2行） | 同名の行が増えると `calc_price_targets` はその名前を**判定しない**。値が古くても緑になる。行を増やすときは「名前を分ける（`(オフピーク)` を name に入れる等）」か、判定規則を増やす |
| 台帳の `price.input/output` が**計算機に出す単価**と同じ基準 | 料金表の行だけが持つ値（例: DeepSeek V4.1 Flash のオフピーク $0.15/$0.60）は台帳の price に無い。台帳へ移すか、計算機専用の項目を台帳に持たせる必要がある。**現状は「同名2行」で判定を外している** |
| ゲートのスクリプトは `self_check.py` と同じディレクトリに復元される | 復元に失敗した日は **判定不能** で公開が止まる（意図した挙動）。止まったら `/workspace/tools` を見る |
| WARN の内訳はゲートの表示行に依存する（`--all` を付けないと要約される） | 内訳の合計が WARN 総数と一致しないことがある。**合計はゲートのサマリ行、内訳は表示分**として読む |
| レビュー担当は `read_site_file` で読む | `file_read` を直接使うと cwd `/app` 基準に戻る。プロンプトの規約とツールの両方を外さない |
| 公開ゲート C8 は**公開中の現物**を見る | ローカルだけ直して公開していない場合、C8 は古い値のまま違反を出し続ける（`_local_vs_published_models_gap` と合わせて読む） |
| `site_plan` は 1本 8,000字まで、更新は**全文の書き直し** | 12-01 の追いランでも上限に当たり、Akira が2回続けて全文を作り直した（差分更新ができないので lost update の危険が毎回ある）。計画が太ったら、完了節を削るのではなく**この文書や lessons へ逃がす** |
| `site_plan` は 1本 8,000字まで、更新は**全文の書き直し** | 12-01 の追いランでも上限に当たり、Akira が2回続けて全文を作り直した（差分更新ができないので lost update の危険が毎回ある）。計画が太ったら、完了節を削るのではなく**この文書や lessons へ逃がす** |
