# インシデント 2026-11-29 — 「57分黙る呼び出し」／導線なしの公開／作業用の目印の公開／題材が旧版のまま

対象: 2026-11-29 05:11〜06:39 JST の定時ラン（`run_id=0511-a86306`、タスク
`32f489eeca344a398206885757ffa581`）と、同日の okamo 指摘（①更新履歴の題材・②トップの特集カード）。

## 0. 先に結論

| # | 事象 | 原因（コード／データの事実） | 打ち手 |
|---|---|---|---|
| A | エンジニアへの1回の呼び出しが **57分** 沈黙し、60分の壁時計上限を **26分超過**（05:11 開始 → 06:37 打ち切り、88分で終了） | read タイムアウトが `DEEPSEEK_READ_TIMEOUT=3600`＝**ラン全体の予算と同じ**。1回が固まると打ち切り用の残り時間まで食い潰す | 呼び出しのタイムアウトを「残り時間 − 5分」の内側に収める（下限120秒）。DeepSeek と Claude の両方 |
| B | 新ページ2本を公開したが本文からの内部リンクが0本（`site_integrity` ERROR 2）。**公開ゲートはその ERROR を見ていなかった** | `publish_and_verify` / `site_upload` のゲートは `page_audit` と構造だけ。`self_check` の site_integrity は**公開前の関門ではなかった** | 新規ページだけ、公開前に `ORPHAN:` で止める（sitemap/llms.txt/OG は導線に数えない） |
| C | 新ページのキービジュアルに `?v=__QA__`（自分で置いた「あとで直す」印）が**そのまま公開**された | 既存ゲートは単価・日付・構造しか見ていない。作業用の目印を検査する相手がいない | `PLACEHOLDER:` で止める（`__QA__` / `{{ }}` / `TODO:` / lorem ipsum） |
| D | 課題229: 年表ページで R5（キービジュアルの日付）が丸ごと効かず、R5b が「og_specs に無い」と**誤報**し続けた | `page_audit` の R13 が `rel = rec.get("released")` と書かれ、**関数の引数 rel（ページ相対パス）をリリース日で上書き**。以降 `pages.get(rel)` が `pages.get("2026-09-03")` になる | `released` に改名 |
| E | 課題230: OGカードに焼く日付が `generated`（描き直した日）だけで、`as_of`（本文の最終更新日）を見ていなかった | 「描き直しただけで緑」「中身が古いまま日付だけ新しい」の両方が起きる | `og_card.py` は `as_of` 優先で焼く。R5 も `as_of` で比較（無ければ `generated` にフォールバック） |
| F | 課題222: `check_site_pages` の「参照されていないOG画像」が、`EXPECTED_OG_IMAGES` に無いページ（＝新規ページ）の画像を**全部 WARN** にしていた。11-29 は WARN 3→7 | 参照済みの集合を期待値表からしか作っていなかった | 実ページの `og:image` を `referenced` に足す |
| G | 課題219: `self_check` が WARN の**件数しか**返さず、内訳が出ない（日報に「WARN が 3→7 に増えた（推定）」と書かれた） | `_parse` が `[ERROR]` 行しか拾っていない | `[WARN]` 行も拾い、ゲートごとに2件まで本文へ出す |

## 1. A: 57分黙った呼び出し

### 実測

- 05:33:00 `ask_claude_engineer`（3回目の委任）
- **05:35:39 → 06:33:34 まで CloudWatch に1行も出ていない**（この間の分あたりログ行数は 0）
- 06:33:34 に `DONE: gpt-6-ledger-status-20261129`（= 5項目目の受領書）から唐突に再開
- 06:37:38 `作業デッドライン（3600秒）に達したため打ち切ります`

デッドラインは 05:11:25 + 3600秒 = **06:11:25**。実際に切れたのは **06:37:38**（26分超過）。

### なぜ「57分」が起きたか

`_create_deepseek_model()` の `httpx.Timeout(DEEPSEEK_READ_TIMEOUT, connect=10.0)` は
`DEEPSEEK_READ_TIMEOUT` 既定 **3600 秒**。これは `RUN_DEADLINE_SECONDS`（3600）と**同じ値**で、
「1回の呼び出しが固まると、打ち切りに必要な残り時間まで全部使える」設定だった。
残り時間が 38 分しかない場面でも、read は 60 分待つ。

### 打ち手

`main._llm_read_timeout(default)` を新設し、`min(default, 残り時間 − 300秒)`（下限120秒）に収める。
`_create_deepseek_model()` と `_create_models()` の Claude の両方が通る。
これで 05:33 の時点（残り38分）では read は最大 33 分、以降の呼び出しはさらに短くなる。
**「固まった1回」がランの残りを消すことはなくなる。**

> SIGALRM（`signal.alarm`）が 26分遅れた理由は特定できていない。CPython のシグナルは
> メインスレッドのバイトコード境界でしか走らないため、`asyncio` の待ち受け中に遅延した可能性が高い。
> **タイマーだけに頼らず、1回の呼び出しに上限を置く**のが筋（今回の打ち手）。

## 2. B/C: 公開ゲートの外側にあった2つ

`publish_and_verify` は「描画 → ゲート → 公開 → invalidation → 実URL照合」を1回でやるが、
ゲートの中身は `_audit_gate_errors`（page_audit の ERROR）と `_structure_gate_errors`（構造の後退）だけだった。

- `self_check` は site_integrity を含む8本を回して「**公開不可**（ERROR 2件）」と判定していた。
  しかし**その判定は公開を止める場所に無かった**。日報にも「公開不可判定だ」と書かれている。
- 同じランで `?v=__QA__` が公開された。Akira が実物を見て気づいて直した（機械は気づいていない）。

打ち手（`tools.py`）:

```python
hits = _audit_gate_errors(...) + _structure_gate_errors(...)
hits += _placeholder_gate_errors(new_html)       # 全ページ
if is_new:
    hits += _orphan_gate_errors(base_dir, rel)   # 新規ページだけ
```

orphan の判定は `check_site_integrity.py` と同じ正規化（`?`/`#` を落とし、`/x/` → `x/index.html`、
相対リンクも解決）。**既存ページの借金では公開を止めない**（新規だけ）。

## 3. D/E: 年表の監査が「静かに緑」だった

R13 のループが `rel` を潰していたため、年表ページでは:

- `specs.get("timeline/index.html")` が `specs.get("2026-09-03")` になり **R5 が発火しない**
- `spec is None` になったので **R5b が「キービジュアルが og_specs に無い」と誤報**

11-29 のエンジニアはこの誤報の調査に時間を使い（06:33〜06:37 のログが全部これ）、
57分沈黙のあとの残り時間をここで使い切った。**バグの調査がバグの被害を増やした**型。

R5 の比較対象も直した。画像に焼くのは `as_of`（本文の最終更新日）、`generated` は描き直した日。
`as_of` を today にして R5 を黙らせるのは嘘なので、**中身を描き直す**のが正しい直し方
（`/timeline/` の OG は 11-24 描画で Healthcare 項目が入っていない＝残課題231）。

## 4. 題材が旧版のままだった件（okamo指摘①②）

インデックス済み URL は変えず、**中身・title・h1・OG画像・冒頭の数字だけ**を現行モデルにした。

| ページ | 前 | 後（主役） | 前世代として残したもの |
|---|---|---|---|
| `/gpt-6/` ja/en | GPT-6 Astra | **GPT-6.2 Astra**（$8/$40） | GPT-6 Astra（$10/$50） |
| `/gpt-6-sol-luna/` | GPT-6 Sol / Luna | **GPT-6.2 Sol / GPT-6 Luna** | 初代 GPT-6 Sol / Luna |
| `/gpt-6-1-sol/` | GPT-6.1 Sol | **GPT-6.2 Sol**（$2/$10） | GPT-6.1 Sol |
| `/claude-fable-5-1/` | Claude Fable 5.1 | **Claude Fable 5.2**（$8/$40） | Fable 5.1 |

トップの特集カード:

- 上記4枚を現行モデルに書き換え（説明文も）
- 年表カードの説明を「2026年11月（GPT-6.2 Astra / Sol・Claude Fable 5.2・Gemini 3.8 Flash・Qwen4-Max）まで」に更新
- **旧版カード4枚を削除**: GPT-5.6 Luna / GPT-5.6 Sol / Grok 4.6 / Gemini 3.7 Flash
  （それぞれ後継ページがある。`/gemini-3-1-flash-lite/` は 3.5 Flash-Lite より安いので現役として残す）
- EN トップに **`/en/gpt-6/` と `/en/gemini-3-8-flash/` のカードが無かった**ので追加（ja にはあった）

更新履歴の文言も直した（`site_events`）。`_update_event_texts` は `<title>` から題材名を作るので、
**title を直した時点で以後の自動登録は正しくなる**。既存の当日1件は手で書き換えた。

`/gpt-6/` の事実は当日取得の公式ページで確認した（`gpt-6.2-astra`: 入力$8／出力$40／
キャッシュ$0.40、272K超は$16/$60、1.05Mコンテキスト、128K出力、知識カットオフ **2026-05-18**、
reasoning は low/medium/high/xhigh/max、ツールは Functions/Web search/File search/Computer use）。
OG画像もこの値で描き直した（`as_of=2026-11-29`）。

## 5. 検証

- `test_regression_20261129.py` **37/37 PASS**（ワークスペース未接続時は33/33＋SKIP2）。
  - A: 残り38分で read が 38分−取り分 を超えない／残り0でも下限で正／配線（DeepSeek・Claude）
  - B: リンク無しは止まる・料金表から張れば通る・相対リンクも通る・トップは対象外・sitemapは導線に数えない
  - C: `?v=__QA__` / `{{ }}` / `TODO:` / lorem を止める／正常HTMLは通る
  - D: 修正前のコードに戻すと **FAIL（R5→R5b の誤報）** に戻ることを実測
  - E: `generated` が新しくても `as_of` が古ければ R5／`as_of` 無しは `generated` に互換フォールバック
  - F/G: ワークスペース側スクリプトの配線
- 既存回帰: 11-19 ALL PASS / 11-21 96/96 / 11-22 20/20 / 11-24 8/8 / 11-27 35/35 / 11-28 **38/38**
  - 11-28 の「壊れた状態（last_run がUTC日付）」は **JST 00:00〜09:00 に必ず落ちる時刻依存テスト**だった
    （`datetime.now(utc).date()` が JST と同日になる）。「前日」を明示する形に直した。
- 公開前 `self_check`: 8ゲート ERROR 0（残るのは**既存の** orphan 2件のみ）、決定事項 ERROR 0、台帳とのズレ 0件。
  実公開は `publish_and_verify` で20ファイル、公開URL照合 20/20 一致・mismatch 0。
- `check_site_pages` の WARN は **7→1**（残り1件は「og:title と title の文言差」52ページ・非ブロッキング）。

## 6. デプロイ

- ECR `akira:latest` digest **`sha256:30877a0f…`**（タスク定義 `akira-daily:23` は `:latest` 参照＝更新不要）。
  このイメージで下記の再実行を行った。その後、未使用のローカル変数を1行削除しただけの差分で
  `:latest` を **`sha256:ee7fa1cb…`** に更新（**挙動は同一**。リポジトリとイメージを一致させるため）。
- ワークスペース（S3）: `data/facts.json`（site_events 修正＋4件追加）、`data/og_specs.json`（
  gpt-6 / gpt-6-1-sol の ja/en を 11-29 の値に、`as_of` を明示）、`tools/check_site_pages.py`、
  `tools/self_check.py`
- サイト: S3 20ファイル＋CloudFront invalidation（`E1V1Y3U21T20G` / `/*` / `I6LE0IRDWIW9FQYXB8ZMA8R3TD`）
- 規約は**実行者側**にも入れた（`CLAUDE_ENGINEER_PROMPT`「編集の鉄則」）: 導線を張ってから公開／
  目印を残さない／題材は現行モデル。`SITE_RULES` にも「ページの題材は現行モデル」「新規ページは導線を先に」

## 7. 自律再実行（Fargate）

修正イメージで `run-task` を1回（依頼文は書かず、site_plan に現在地と次回の順序を書いて Akira に選ばせた）。

- タスク: `task/akira/a70048d62cad4c31be4a3adfee62c904`・10:57:40〜11:11:16 JST（**13分36秒**）
- **exit 0**・本日累計 2,469円（朝 2,449 ＋ 再実行 20.4円）・`run_id=1057-257d66`
- **Akira が自分で選んだこと**（依頼文は書いていない）:
  - **LINK-G35FL**: `/pricing/` と `/en/pricing/` の Gemini 3.5 Flash-Lite 行から
    `/gemini-3-5-flash-lite/` へリンクを張り、**orphan ERROR 2 を解消**（ja/en 各2本、実URLで確認）。
  - **課題232（自分で見つけた）**: その行が `state=old`（旧版）のままだった。12-01 から
    Gemini 2.5 Flash が 3.5 Flash-Lite へ自動ルーティングされるのに、受け皿を「旧版」と
    表示するのは筋が通らない。Google の deprecations 表を当日取得して「No shutdown date
    announced・後継指定なし・現行一覧に掲載・単価一致」を確認し、`state=cur` に直した。
  - 配られた企画候補4件は「台帳の `shown_on` を見ただけの誤検知」と判断して捨てた
    （for Law / for Healthcare は 11-26 の決定で計算機に入れない、GLM-5.4 は公式が未公表）。
- 実行後の **self_check: 8ゲート ERROR 0 / 決定事項 ERROR 0 / 台帳とのズレ 0件**。
- 副産物: エンジニアが `/pricing/` の中身を変えたのに `page_chrome.updated` が 2026-11-26 の
  ままだった（描画は警告を出すが誰も直さない）。台帳を 11-29 に上げ、**R5 が正しく発火**して
  OG の描き直しを要求した（＝ 課題230 の修正が実機で効いた）。pricing の OG を `as_of=2026-11-29`
  で描き直して公開。最終状態は **公開可（ERROR 0）**。

### 次回の1件目（site_plan に明記）

**PRICE-1201**: 12-01 に値上げと終了が重なる（Gemini 4 Argon/Carbon が $2/$10 → $4/$20、
2.5 Flash の自動ルーティング開始、GPT-6 Flex 終了、GPT-5.6 Sol のプロモ終了）。
pricing・計算機・OG を現在形に直す。

## 8. Gemini の2系統（課題233・okamo指摘）

### 何が起きていたか

`/pricing/` の料金表で「Gemini 3.5 Flash-Lite」が **旧版** と表示されていた。Akira は
3.8 Flash が最新だから系列（Flash）の版数で状態を決めてしまい、**Flash-Lite という別モデル**を
巻き込んでいた。だが直す先はそこではなかった。

調べると Gemini は**配布元が2系統**あり、同じ `gemini-2.5-flash` でも廃止日が違う。

| 配布元 | 2.5 Flash | 2.5 Flash-Lite | 3.5 Flash-Lite |
|---|---|---|---|
| Gemini API（ai.google.dev / AI Studio） | 2026-12-01 に提供終了 → `gemini-3.5-flash-lite` へ自動ルーティング | 廃止告知なし | 廃止告知なし |
| Gemini Enterprise Agent Platform（docs.cloud.google.com） | **2026-10-20 に廃止済み** | **2026-10-20 に廃止済み** | 提供中（廃止は「2027-07-21 以降」） |

つまり「2.5 Flash は 12/1 まで使える」も「2.5 Flash-Lite はもう終わった」も、**系統名を
書かない限り必ずどこかで嘘になる**。料金表の状態セルは HTML に手書きされていて、
台帳と突き合わせる相手がいなかった。

### 打ち手（機械で止める・LLMに判断させない）

1. **`models.<id>.pricing_state` を台帳の真実にする**（`cur`/`old`/`limited`/`preview`）。
   全55行を公開中の実HTMLから初期化し、Gemini の主要行は一次情報で明示的に確定した。
2. **R15（`page_audit`）**: 料金表の状態セルを台帳と突き合わせ、食い違えば**公開を止める**。
   メッセージでモデル名と台帳IDを名指しし「Flash と Flash-Lite を混同していないか」と書く。
   `_name_key()` で HTML の表記（`Gemini 3.5 Flash-Lite ⬅` など）を台帳IDに正規化するが、
   `flash` と `flash-lite` は別キーのまま（混同を正規化で吸収しない）。
3. **`facts.platforms` / `facts.platform_lifecycle`**: 系統 × モデルの廃止日・後継・逐語・
   一次情報URL・取得日を持つ。`check_facts_consistency` の **2c** が形式を検証
   （platform の存在・`source` が http で始まる・`fetched_at` が `YYYY-MM-DD`・重複なし）。
4. **規約（`prompts.py`）**: 「Gemini は配布元が2系統ある」「日付・提供状況には必ず系統名を
   添える」「1つの表・1つの文に2系統を混ぜない」「台帳を引く、推測で書かない」。
   「系列の版数で状態を決めない（Flash / Flash-Lite / Pro は別モデル）」も明記。
5. **読者側**: `/gemini-3-5-flash-lite/` ja/en に系統別の表、「読み方: 12/1 は Gemini API の
   話です」の一文。`/calculator/` ja/en に「Gemini の単価は Gemini API の従量課金」の注記、
   `data/models.json` の行注記に自動ルーティングと Enterprise の廃止を書いた
   （計算機の行注記は `models.json` が描画元で、`render_site` は作らない）。

### 自律実行で確かめた（依頼文なし・site_plan だけ）

- タスク `task/akira/7aa678c2275e47d6a39920f12f51e58a`・11:27:35〜11:50:13 JST（**22分38秒**）・**exit 0**
- **4/4 DONE**: `GEMINI-2PLAT`（2系統の表・ja/en）・`CALC-PLATFORM`（計算機＋pricing の注記）・
  `GEMINI-2PLAT-REST`（系統名なしの 12/1 記述を6セル修正）・`DATE-1129`（8ページの日付4点を統一）
- **Akira が台帳に1行足した**: `gemini-enterprise / gemini-3-5-flash-lite` = 「2027 年 7 月 21 日
  以降」。逐語引用つき。**こちらで公式ページを再取得して逐語一致を確認済み**
  （`2026 年 7 月 21 日 | 2027 年 7 月 21 日以降`）。2.5 Flash の `2025 年 6 月 17 日 | 2026 年
  10 月 20 日 | gemini-3.8-flash または gemini-3.5-flash-lite` も一致。
- 公開後の実URLで確認: ja/en の2系統表、計算機の注記、`/pricing/` の Enterprise 注記、
  **R15 は実ページで指摘0**。`self_check` ERROR 0・公開契約違反0。
- 単価は1つも変えていない（12/1 発効分は `PRICE-1201` として次回へ）。

### 原則に足す

- **同じ名前のモデルが2つの配布元にあるなら、日付は「モデルの属性」ではなく
  「系統 × モデルの属性」**。片方だけ読むと必ず誤る。
- **HTML に手書きされた「状態」は必ず腐る**。状態は台帳に1か所だけ置き、
  公開ゲートが HTML との食い違いを止める。
- **系列（Flash）の最新版で、系列内の別モデル（Flash-Lite）の状態を推測しない**。

## 9. 原則（§4 の核に足す）

- **1回の外部呼び出しに「ラン全体の予算」と同じタイムアウトを渡さない**。固まった1回が
  打ち切り用の時間まで消す。
- **「公開不可」と判定する検査は、公開を止める場所に置く**。別のツールが赤くても、
  公開経路がそれを見ていなければ意味がない。
- **作業用の目印は機械で禁止する**。人間（Akira）が気づいて直せたのは偶然で、次は気づかない。
- **監査ツールの誤報は、その日の作業時間を直接削る**。誤報を放置すると「バグの調査」が
  「バグの被害」を増やす。
- **ページの題材は URL ではなく読者の役に立つかで決める**。URLは変えない。題材は現行モデル。
