# 2026-12-06 GeminiのOCR誤読で「無いモデル」を疑った件 — OGカードの確認をSVGの文字照合へ

## 今日の前提

| 前提 | 内容 |
|---|---|
| OGカードの原本 | `data/og_specs.json` → `og_card.build_svg()` → `data/og_svg/<image>.svg` → PNG（2026-12-05 に移行済み） |
| 画像を見る係 | Gemini子育てママ（`ask_gemini_mother`）。ページのスクショ・図解の見た目は今も担当 |
| 日報の運用 | 監査対象は `page_audit.pick_targets()` が選び、`mission_line()` がミッションに差し込む |
| カードの文面 | 日付・年月は焼かない（`og_card.assert_no_dates`） |

## 何が起きたか（12-06 のラン）

1. ミッションの「今日の必須監査」に **「キービジュアルは Gemini子育てママに視認させる（S10）」** と書かれていた。
   これは `page_audit.mission_line()` の固定文で、SVG化（12-05）のときに更新していなかった。
2. Akira は指示どおり 05:33 に `ask_gemini_mother` を呼び、`/en/china-ai/` などのカード2枚を見せた。
3. Gemini はカードのモデル名を **「GLM-4」** と読んだ。サイト全文にも `og_specs.json` にも `GLM-4` は0件。
4. Akira は grep で確認して「OCRの誤読」と正しく判定した（05:33:49）。カードは正しかった。

同じランで、`digest` が **spec文面のハッシュ** であるため「specと画像のズレ」しか見ていないことも判明した。
実際に次の欠陥が緑のまま通過していた。

- GLM のカードに「GLM-5.4のAPI単価はでも未掲載」（12-05 の移行時に日付を削った残骸）
- `/speech-api-pricing/` の **kicker** に「2026年11月版」「Nov 2026」
- 6ページに切り詰めの「…」

いずれも Akira がその場で直した（`?v=20261206`・md5 15/15 一致）が、**同じ事故を許すコードは残っていた**。

## 直したこと

### 1. OGカードの確認を「Geminiの視認」から「SVGの文字照合」へ

- `page_audit.mission_line()` … 「Geminiに視認させる」を削除し、`audit_og_cards` を呼ぶ指示に変更。
  「**Gemini に画像の文字を読ませるな**（12-06 に en/china-ai を GLM-4 と誤読した。画像から読んだ文字は証拠にならない。
  判定は grep と SVG でやる）」を明記。
- `prompts.py` の S10 … 「キービジュアルは判定しない」に役割変更。カードの文面は機械が照合する。
  Gemini が言えるのは「文字が小さい/切れている」のような見た目の印象まで。

### 2. 焼いた文字を台帳に記録し、SVGから読み戻して検証する

`og_card.py`:

- `build_svg()` が **焼く文字の並び** を返すようにした（kicker・折り返し後の title・facts・url）。
- `render()` は SVG を書いた後に `verify_svg()` で**読み戻して照合**する（エスケープ漏れ・生成退行はここで落ちる）。
- 戻り値に `burned` / `burned_sha` / `png_md5` / `dropped_facts` を追加。`render_page()` と `make_og_cards` が台帳へ保存する。
- `spec_vs_svg(spec, svg)` … 台帳の文面と焼かれた文字を**空白を除いて**比べる（折り返し差は無視）。
  → 「台帳だけ直して描き直していない」「入り切らず落とした」を決定論的に検出できる。
- `--backfill` … 既存カードの `burned` / `png_md5` を実物（SVG・PNG）から埋める。

### 3. kicker の日付も描画前に止める

`date_like_phrases()` が `kicker` を見ていなかった。`/speech-api-pricing/` の「2026年11月版」はこれが原因。
`og_card.py` と `tools/make_og_cards.py` の両方で kicker を対象にした。

### 4. 切り詰め「…」を焼かない

`_layout()` は入り切らない箇条書きを「…」で切っていた（6ページで発生）。
**丸ごと落として `dropped_facts` に記録**する方式に変更（画像に「…」を残さない）。
箇条書きの開始位置も 400px 固定 → 360px 下限に下げ、1行見出しのカードで余白が余る問題を緩和した。

### 5. 監査ツールを SVG 対応に

`tools/audit_og_cards.py`（12-06 にAkiraが作ったものを置き換え）:

| 検査 | 見るもの |
|---|---|
| 1 | 台帳文面 × SVGの `<text>`（描き直し忘れ・落とした箇条書き） |
| 2 | `burned_sha` / `png_md5`（台帳に記録した実物との一致） |
| 3 | 焼かれた文字の日付・年月（URL行は除外。`gemini-3-8` を月日と誤認しない） |
| 4 | 切り詰め「…」・日付除去の残骸 |
| 5 | `?v=` 配線、**カードの金額が本文に無い** |
### 6. 起動時のワークスペース復元から `trace/` を除外

デプロイ後の手動ランのログを見て気づいた：`restore_workspace()` は S3 の全オブジェクトを
**順次**ダウンロードする。2026-12-06 時点で 6,590 件中 **5,989 件が `trace/`** で、
起動のたびにそれを落としていた（実測：`サイトDL` の数分後まで `ワークスペース復元` の行が出ない）。
trace の本文は `trace_store` が S3 へ直接書いており、復元する必要がない。
`_WORKSPACE_EXCLUDE_DIRS` に `trace` を追加した（6,590 → 601 件）。

> 補足：当初「30分以上停止」と判断してタスクを止めたが、実際の経過は4分だった（時刻の誤認）。
> 復元が遅いこと自体は事実で、デッドライン60分のうち数分を毎回失っていた。
## 2件目: /china-ai/ の日付と更新履歴が置き去りにされる

okamo 指摘: 「timeline に Qwen4-Open-Source（qwen4-35b-a3b）を追加したが /china-ai/ が更新されない。
china-ai 内の更新履歴は 2026-11-21 で止まっている（たぶんここも毎回漏れる）」

### 実測（12-06 の公開物）

| 見るもの | 状態 |
|---|---|
| `/china-ai/` の料金表 | **Qwen4-Open-Source の行は入っていた**（`$0.06`） |
| `site_events` | 12-06 に `key=china-ai`「本文・数値を最新化」が記録されていた |
| JSON-LD `dateModified` | **2026-11-24 のまま** |
| `#log-h` の更新履歴 | **2026-11-21 のまま**（それ以前の手書き履歴） |

つまり「本文は直ったが、日付4点とページ内履歴が置き去り」の**部分更新**。
R1（表示 vs dateModified）は**両方が古いと緑**になるので検出できず、
`topic-page-coverage` は「名前がページにあるか」しか見ないので通っていた。

### 対策

1. **R16（page_audit）を追加**：「`site_events` の最終更新日 > ページの dateModified」と
   「`site_events` の最終更新日 > `#log-h` の最新日付」を ERROR にする。
   台帳を**第三の証拠**にして、「両方が古い」を検出する。
   実測では公開サイトの 14 ページが該当（pricing / multimodal / image-api-pricing /
mai / china-ai と en 側）。
2. **SITE_RULES に明記**：台帳から描いていない手書きページを触ったターンで、
   `dateModified`・`.updated-bar`・sitemap lastmod・`#log-h` に1行 を**同じターンで**書く。

```
ERROR R16 更新履歴の台帳は 2026-12-06 に更新されているが、ページの dateModified は 2026-11-24。
          本文を直したら日付4点も同じターンで上げる
ERROR R16 このページの更新履歴が 2026-11-21 で止まっている（台帳の最終更新は 2026-12-06）。
          #log-h に1行追記する
```

### 残（設計上の宿題）

`/china-ai/` は `render_site` が描いていない手書きページ。日付・履歴を人が（エージェントが）
毎回手で合わせる構造なので、R16 は「漏れを見つける」まで。恒久策は更新履歴を
`site_events` から生成するか、china-ai をテンプレート化すること（site_plan に積む）。

## 実施（デプロイと公開）

| 対象 | 内容 |
|---|---|
| 台帳 | `data/og_specs.json` に52ページ分の `burned` / `burned_sha` / `png_md5` を実物（SVG・PNG）からbackfillし、`og_card.py --backfill` で検証（不一致0）してS3へ |
| ワークスペース | `tools/audit_og_cards.py`（SVG照合版）・`tools/make_og_cards.py`（burned記録版）・`tools/sync_page_dates.py`（新規・日付と履歴の修復） |
| コンテナ | `og_card.py` / `page_audit.py`（R16）/ `prompts.py`（S10の役割変更）/ `tools.py`（trace除外）→ ECR `:latest` `sha256:f4a21489…` |
| サイト | 修復した **12ページ＋sitemap.xml** を公開（china-ai は `dateModified` 11-24→12-06、`#log-h` に3行追加）。CF invalidation `/*` 1パス |

### 修復ツール `tools/sync_page_dates.py`

R16 は「検出」だけでは毎回エージェントの手作業になる。そこで**機械で直す**。

- `dateModified`（JSON-LD）と `.updated-bar` を、そのページの最終イベント日に合わせる
- `#log-h` の `<ul class="changelog">` に足りないイベントを新しい順に追記（en ページには `en` の文面）
- sitemap.xml の該当URLの `<lastmod>` も同じ日に
- 本文には触らない（事実は既に書かれている前提で、日付と履歴だけを合わせる）

実測：98ページ中 **12ページ**が修正対象、適用後 **R16 = 0**。

### Fargate の手動ラン

- 1回目（09:47、旧イメージ）… `trace` の復元が重いと誤認して停止（実際の経過は4分。時刻の読み違い）。
  その後の再実行（09:51、trace除外イメージ）は **20分で exit 0**。BATCH-WARN（`/batch-api-pricing/` の再構成、
  Googleの納期表現の訂正）を自律実施し、170ファイル公開・照合OK・監査ERROR 0。
- 2回目（10:14〜10:38、R16入りイメージ）… exit 0。**3件を自律実施**：
  `LEDGER-DRIFT-1206`（`price-sot.json` の Qwen 行と updated-bar の欠落）、
  `GLOSSARY-FRESH-1206`（用語集4本の古い取得日。one-million-context の単価も訂正）、
  `DESC-DATE-SWEEP-1206`（meta description の日付）。必須監査2ページ ERROR 0、170ファイル公開。

### 最終状態（実測）

- `/china-ai/`：`dateModified` **2026-12-06**、`#log-h` 先頭が **12-06**（12-01・11-24 も追記済み）
- `R16`：**0件 / 98ページ**
- `audit_og_cards`：**ERROR 0**（burned_sha 52/52・png_md5 52/52・SVG不一致0）

## 検証

- `test_regression_20261206.py` **24項目 PASS**（kicker日付・「…」廃止・SVG突合・監査の検出・R16）
- 既存: `20261205` 30/31（残り1件はスナップショットが12-05時点で、Akiraが今日直した speech の kicker を
  正しく検出したもの。スナップショット更新で解消）、`20261202b` 29/29、`20261129` 44/44
- 実データ（52ページ）で `audit_og_cards` を実行 → `burned_sha` 52/52・`png_md5` 52/52・SVG不一致0・**ERROR 0**

## 再発防止の考え方

- **画像から文字を読んで判定しない。** 読むべきは SVG（テキスト）と台帳。
  Gemini の目は「見た目が破綻していないか」に使い、内容の一致は機械で見る。
- **「描いた」と「描いた中身が仕様どおり」を別々に確かめる。** digest は spec のハッシュなので、
  spec を直しただけでは画像の正しさを保証しない。`burned` / `png_md5` がその隙間を埋める。
- **焼けないものは焼かずに差し戻す。** 日付は描画前に例外、入り切らない箇条書きは記録して監査ERROR。

## 3件目: `/china-ai/` の更新履歴をページ内から削除（ユーザー判断）

### 前提（なぜ消すことにしたか）

- `/china-ai/` の更新履歴（`#log-h` の `changelog`）は、**12-06 に `sync_page_dates` で追記した直後から
  また漏れ始めた**。11-24・12-01 の取りこぼしを直しても、Akira が手書きページを編集するたびに
  「履歴だけ足さない」が再発する。
- 同じ内容は **サイト全体の `/changelog/`** に必ず載っており、ページ内履歴は二重管理。
- 加えて、直すべきは履歴より **見出しの `【2026年11月版】`**（H1・`<title>`・ヘッドライン）で、
  こちらは12月に更新しても11月のまま残っていた。

→ ユーザー判断: **ページ内の更新履歴は削除する**（全体の `/changelog/` に一本化）。

### やったこと

- `/china-ai/`・`/en/china-ai/` から `#log-h` セクション、目次の該当 `<li>`、月ラベルの `<span>` を削除。
- H1・`<title>`・ヘッドライン・JSON-LD 周辺から年月ラベルを撤去（例: `中国系AIモデル総覧【2026年11月版】`
  → `中国系AIモデル総覧`、`Chinese AI Models Overview (Nov 2026)` → `Chinese AI Models Overview`）。
- meta description の「更新履歴つき」「, with an update log」も削除。
- `/en/prompt-cache-pricing/` の `<title>` に残っていた `(Nov 2026)` も撤去（dateModified=12-01）。

### 再発防止: `check_dates.py` に年月ラベルの検査を追加

- `<title>` と `<h1>` から `2026年11月` / `Nov 2026` 形式のラベルを抽出し、**`dateModified` の年月より
  古ければ NG**。範囲表記（`2025年1月〜2026年12月`、`Jan 2025 – Dec 2026`）は対象外。
- これは日次ゲート（`self_check` の `dates`）に既に組み込まれている `check_dates.py` の強化なので、
  Akira が書いていないページも含めて毎日全ページが検査される。

### 実測

- 修正前のスナップショット: `NG: 5 / 98`（china-ai ja/en、en/prompt-cache-pricing、他2件は範囲表記の
  誤検知 → 範囲除外で解消）
- 修正後・公開後のライブ同期コピー: **`NG: 0 / 98`**
- ライブ `/china-ai/`: `<title>中国系AIモデル総覧【DeepSeek・Qwen・GLM・Kimi・MiniMax】 — LLM Data Hub`、
  H1 に年月なし、`log-h` 出現 **0回**

### なぜ既存の R9 で止まらなかったか

- `page_audit` の R9（見出しの年月が `dateModified` より古い）は**監査対象になったページしか見ない**。
  china-ai は Akira の書き込み対象から外れており、今回の修正も**直接 S3 へ上げた**のでゲートを通らなかった。
- 対策の考え方: 「Akira が書くページ」と「手書きのまま残るページ」の両方を、**日次で全ページ機械検査**する
  （`check_dates.py`）。監査は Akira の変更に、日次スイープは全ページに、と役割を分ける。

### 残（設計上の宿題）

- `sync_page_dates.py` の `#log-h` 追記ロジックは、**履歴ブロックを持つページにだけ**意味がある。
  ページ内履歴を消したページでは何もしない（現状は該当見出しが無ければスキップする）。
- `china-ai` は今も手書きHTML。`render_site` のテンプレートに寄せれば、日付・履歴・OGカードが
  自動で揃う（site_plan の候補）。

