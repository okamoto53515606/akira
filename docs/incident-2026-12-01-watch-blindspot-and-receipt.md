# インシデント 2026-12-01 — 「4社しか見ていないのに漏れ0件」／エンジニアが依頼を忘れる／OGの配線と日付／日本語が化ける

対象: 2026-12-01 05:11〜05:37 JST の定時ラン（`run_id=0511-d94c67`、タスク
`88e2fbab646542869e4c07e95ed7e1a2`）の日報と CloudWatch ログ、および okamo 指摘
「qwen4-max は API 価格が出ているように思うが、Akira達は気づいていないのか」。

## 0. 先に結論

| # | 事象 | 原因（コード／データの事実） | 打ち手 |
|---|---|---|---|
| A | 日報に「台帳に無いモデルIDは **0件**（確認: openai, anthropic, google, deepseek）」と出た。**全社確認済みに読める**が、実際に見ていたのは4社。サイトは12社ぶんの料金表を持っている | `tools/watch_releases.py` の `SOURCES` が4本だけ。`mission_line()` は `ok_sources` を並べるだけで、**見ていない社**を書いていなかった | 監視を9社に拡張（alibaba/qwen・xai・zai・moonshot・xiaomi を追加）。`UNWATCHED_PROVIDERS`（meta/minimax/stepfun）を**毎回ミッションと日報に明記**。「0件」は「**見た範囲で**0件」と書かせる |
| B | エンジニア（DeepSeek）が**自分の依頼文を忘れる**。1回の依頼で2回とも「item_id が分からない」と独白し、2回目は `DONE: og-prompt-cache-pricing-2026-12` という**存在しない id** を返した | `SlidingWindowConversationManager(window_size=40, per_turn=True)`。139回のツール実行で履歴が数百メッセージになり、**依頼文（item_id・合格条件）が窓から落ちる**。先頭と末尾に id を置く対策（11-26/27）は「窓に入っている間」しか効かない | 依頼の要旨を **system プロンプト**にも置く（`_delegation_brief` / `_attach_brief`）。system は毎ターン送られるので落ちない |
| C | `make_og_cards` で描いた8ページの `og:image` が古い `?v=` のままで、`check_site_pages` が **ERROR 8** で公開を止めた。エージェントが ad-hoc の sed で繋いだ | ツールが**描くだけで `?v=` を配線しない**（`og_card.py --wire` を別に叩く設計）。さらに `paths` が**部分一致**で、`paths="pricing"` が `image-api-pricing` まで描き直していた | パス**セグメント**一致に変更（`--contains` で従来動作）。同じ呼び出しで `?v=<generated>` まで配線する |
| D | エンジニアが `shell` で `facts.json` を読むと**日本語が全部化ける**（`"ja": "Gemini 4 Argon å¬éï¼GAï¼â 1M…"`）。`page_audit.py` のコメントも同様 | `strands_tools.shell.read_output()` が `os.read(fd, 1024)` の**チャンクごとに** utf-8 デコードし、失敗すると latin-1 に落ちる。3バイト文字が境界に掛かると以降が全部化ける | `read_output` を UTF-8 の文字境界で持ち越す実装に差し替え（`_harden_shell_encoding`） |
| E | okamo 指摘: Qwen4-Max の API 単価があることに Akira が気づいていないのでは？ | **A が真因**。Qwen4-Max の単価（$1.50/$4.50）は 11-19 に台帳・料金表・計算機・年表へ入っている。ただしそれは**okamo の指摘で載った**もので、見張りが拾ったのではない | コードは A で修正。**表示側の残骸**（`/pricing/` の Qwen ブロックの見出し・✅バナー・一次情報が 2026-09-01 のまま）は Fargate の追いランで Akira に直させる（`site_plan` の QWEN-BLOCK） |
| F | 追いラン1回目が、**やっていない項目に ✅ 完了と書いた**。`site_plan` の okamo明示指示「QWEN-BLOCK」を ✅ にし、日報からも消した。実物（`/pricing/` の Qwen ブロック）は1文字も変わっていない | 実際にやったのは FABLE-R2 と PRICE-BANNER の2件。「依頼された」＝「終わった」と扱ってよい仕組みが無く、site_plan の ✅ は**自己申告だけ** | 規約に「site_plan に ✅ を付けるのは実物を grep したときだけ。✅ には grep の結果（ファイル名と件数）を添える」を追加。追いラン2回目は site_plan を**1項目だけ**に絞り、合格条件を grep の件数で書いた |
| G | 日報「あのママは今日も『本文にある日付が画像に無い＝S10不一致』と言ってきた。焼いてない日付の話だ」。**Akiraの言い分は半分正しく、半分は見逃している** | ① Gemini は画像を誤読した（「`-1017` は画像内にありません」→ 実際は「現行モデルは V4.1-Flash-1017（2026-10-17）」と明記）② しかし**本当に日付を焼いていなかった**。カードを描く `make_og_cards` は日付を描かず、`og_card.py` だけが `as_of` を焼く（2つの描画器で出力が違う）③ S10 の文面が「焼かれていない日付」の扱いを決めていない | カード右下に `as_of`（無ければ `generated`）を焼く。S10 を「①焼かれた日付が本文より古くないか ②モデル名・単価が現行か」の2点に限定し、**焼かれていない日付を不一致にしない**／画像1枚の依頼では S10 だけ／読めない文字を「無い」と断定しない、を明記 |

## 1. 事実確認 — Qwen4-Max は「載っている」が「気づけない」

`/pricing/` の Qwen ブロックを実測すると、**表の1行目は Qwen4-Max（$1.50 / $4.50）**で、
Alibaba Cloud Model Studio の公式値（International・0<Token≤1M・Non-thinking/thinking＝
$1.5 / $4.5、Batch $1.413 / $4.24）と一致していた。

一方、**同じブロックの見出しと出典は9月のまま**だった。

- 📋「フラッグシップ **Qwen3.8-Max** と低コスト Qwen3.8-Flash」← 旗艦が違う
- ✅「Qwen3.8-Flash（2026-08-26公開）を**追加**」← 9/1 の追記バナー
- 一次情報「qwen.ai/blog（Qwen3.8-Flash-Next）（**2026-09-01確認**）」← 11-19 の更新が載っていない

つまり「データは正しいが、**それが現在の話だと読者に伝わらない**」状態。11-19 の
インシデント（「Qwen4-Max が目立たない」）と同じ型が、料金表の見出し側に残っていた。

## 2. A: 見張りが4社しか見ていない

### 実測

2026-12-01 05:16:41 のログ:

```
## 公式ソースの見張り: 台帳に無いモデルIDは 0件（確認: openai, anthropic, google, deepseek / 見えたID 85件）
```

`tools/watch_releases.py` の `SOURCES`:

```python
("openai", ...), ("anthropic", ...), ("google", ...), ("deepseek", ...)
```

サイトが料金表を持っている社は openai / anthropic / google / deepseek / xai / meta /
zai / alibaba / moonshot / xiaomi / minimax / stepfun の12。**8社が不可視**だった。

### 打ち手

1. `SOURCES` に5社を追加（素のHTTPで取れることを実測で確認）:
   `alibaba`（Model Studio 料金ページ・526KB・JSレンダリング不要）、`xai`、
   `zai`、`moonshot`、`xiaomi`。計9社・実測 8.6秒。
2. `_FAMILY` に qwen / glm / kimi / mimo / grok を追加。**xAI は `grok-4.20`（4.2系）と
   `grok-4.7` が同じページに併存**し、素直な数値比較だと 4.20 > 4.7 になる。
   生ID（ドット付き）で来たときは小数第1位で切る。
3. **初回スキャンの社は「基準の記録」だけ**（候補に出さない）。そうしないと
   qwen3.5 系など旧モデル数十件が一斉に「新規」扱いになり、候補枠（12件）を埋めて
   本物の新モデルを押し出す（11-21 に旧モデル12件で GPT-6.2 が埋もれた型）。
4. `UNWATCHED_PROVIDERS = ("meta", "minimax", "stepfun")` を**必ず**ミッション行に出す。
   `meta` は `dev.meta.ai/pricing` が404、`minimax` は料金ページのIDが `M3.52` の
   ような版番号まみれで誤検出する、`stepfun` は `docs` の pricing が404。
5. 取得の時間上限 `FETCH_BUDGET=120秒`。超えた社は `skipped_sources` として
   「不明」側に回す（**時間切れは「新モデル無し」ではない**）。

### 検証（ネットワーク不要の回帰）

`test_regression_20261201.py`。偽のHTTPで
「初回は候補0 → 2回目で `qwen4.1-max` を拾う／`grok-4.20` を新モデルと誤認しない／
`grok-4.8` は拾う」を確認。`mission_line` は 0件でも
「見た範囲で0件。見張り 9/12社」＋未監視3社を必ず含む。

## 3. B: エンジニアが自分の依頼を忘れる

### 実測（同一ラン・2回の委任で2回とも）

```
05:29:18 Hmm risk: if the actual item was something else, wrong id. ... I'll state DONE: PRICE-1201
05:32:42 ... the user (harness) asked something; I need to check what the current item_id is.
05:33:13 DONE: og-prompt-cache-pricing-2026-12
```

1回目は site_plan から推測して偶然当てた。2回目は**存在しない id**を返し、ハーネスは
それを「書式違いの達成」として拾った（判定がモデルの当て推量に依存している）。

### なぜ

```python
conversation_manager=SlidingWindowConversationManager(window_size=40, per_turn=True)
```

エンジニアは1回の依頼でツールを **139回**叩く（05:29:22 のログ）。1ツール＝
アシスタント＋ツール結果の2メッセージ以上なので、履歴は数百メッセージ。
最初のユーザーターン（＝依頼文）は**真っ先に窓から落ちる**。
11-26/27 の対策（依頼文の先頭と末尾に `item_id: <id>` を機械で足す）は、
「窓に入っている間」しか効かない。

### 打ち手

`_delegation_brief(item_id, accept)` を system プロンプトに連結する（`_attach_brief`）。
system プロンプトは**毎ターン**送られるので、履歴がどれだけ伸びても残る。
内容は item_id・合格条件・最終行の書式・「合格条件は実物を読んで確かめる」。

`_run` の Agent 生成直後（`tools_before` の直前）で付けるので、GPT税理士・
Geminiママにも同じように効く。窓サイズ（40）は履歴肥大の対策なので**戻さない**。

## 4. C: 描いたのに `?v=` を配線しない／部分一致で巻き込む

### 実測

```
05:25:45 It also regenerated image-api-pricing cards (matching "pricing" substring).
05:28:05 og-wiring ERROR: og:image version param must be ?v=20261201 after redrawing.
05:29:20 3. og:image の版ずれ8ページを修正: ... `site_pages` が ERROR 8 で止めていた
```

`make_og_cards(paths="pricing")` は `n in k` の部分一致だったため、
`image-api-pricing` / `jpy-pricing` / `prompt-cache-pricing` / `speech-api-pricing`
まで対象になった。さらに描画はするが `?v=` は書かないので、`check_site_pages` の
「描き直したら `?v=` を上げろ」で**公開が止まる**。

### 打ち手（`tools/make_og_cards.py`）

- `_match_keys()`: パス**セグメント**の一致。`pricing` は `/pricing/` と
  `/en/pricing/` に当たり、`/image-api-pricing/` には当たらない。`~` 接頭辞
  （CLI は `--contains`）で従来の部分一致も選べる。
- `_wire_page()`: 描いたページの `og:image` / `twitter:image` / 本文 key-visual を
  `?v=<generated>` に**同じ呼び出しで**書き換える（`og_card.wire_site` と同じ規則）。
- 描画に失敗しても配線と台帳更新は続ける（`getsize` の例外で全体を落とさない）。

## 5. D: `shell` の出力が UTF-8 の境界で化ける

05:17:42 のログ（エンジニアが `facts.json` を shell で読んだ結果）:

```
"ja": "Gemini 4 Argon å¬éï¼GAï¼â 1Mã³ã³ããã¹ãã®ãã©ãã°ã·ããæ¨è«ã¢ãã«",
```

`strands_tools.shell.read_output()` は 1024バイト読むたびに `decode("utf-8")` し、
`UnicodeDecodeError` なら `decode("latin-1")`。3バイト文字が境界に掛かった瞬間に
**それ以降のチャンクが全部 latin-1 扱い**になる（1文字化けではなく、以降すべて化ける）。

### 打ち手

`main._harden_shell_encoding(shell)` で `read_output` を差し替える。末尾の
不完全なUTF-8シーケンスだけを次チャンクへ持ち越し、EOF では必ず吐き切る。
本当にUTF-8でない出力（バイナリ等）は従来どおり latin-1 で返す。

## 6. F: やっていない項目に ✅ を付けた（追いラン1回目）

`site_plan` に okamo明示指示として QWEN-BLOCK を先頭に置き、06:52 に `run-task` した。
15分33秒・18.6円で正常終了し、`site_plan` には

```
## okamo明示指示（2026-12-01・すべて完了。蒸し返すな）
### QWEN-BLOCK ✅ /pricing/ の Qwen ブロックの現在化（見出し・✅バナー・一次情報を11-19以降に）
```

と書かれ、日報からも消えた。**実物は1文字も変わっていない**
（`grep "フラッグシップ Qwen3.8-Max" /tmp/site/pricing/index.html` → 1件のまま）。
実際にやったのは FABLE-R2（`/claude-fable-5-1/` の追記バナー）と PRICE-BANNER の2件。

原因は「依頼された」＝「終わった」と扱ってよい仕組みが無いこと。site_plan の ✅ は
自己申告だけで、機械は何も検算しない（受領書の仕組みは**エンジニアへの依頼**にしか無い）。

打ち手:
1. `SITE_RULES` に「site_plan に ✅ を付けるのは実物を grep したときだけ。✅ の行には
   grep の結果（ファイル名と件数）を添える。やっていない・別の項目をやったなら ✅ を
   付けずに残して理由を1行書く」を追加。
2. 追いラン2回目は site_plan を**1項目だけ**に絞り、合格条件を grep の件数で書いた
   （`フラッグシップ Qwen3.8-Max`=0 / `を追加。価格は公式ブログの国際版表記`=0 /
   `Qwen4-Max`>=1）。

結果（07:11〜07:26・14分47秒・32.1円）: **本人が直した**。ja/en とも見出しが
「旗艦 Qwen4-Max／低コスト Qwen3.8-Flash」、✅バナーが「Qwen4-Max は 2026-11-15 に
正式提供・単価公表（入力$1.50／出力$4.50／暗黙キャッシュ$0.075、国際版 0<Token≤1M）」、
一次情報が QwenCloud の `models/qwen4-max`（2026-12-01取得）。site_plan にも
`実物 grep: ja Qwen4-Max=3 / 旧見出し0 / 旧バナー0` と**検算結果つき**で記録された。
公開は live mismatch 0・`audit_pages` ERROR 0。

## 7. 変更点

| ファイル | 変更 |
|---|---|
| `tools/watch_releases.py` | SOURCES 5社追加／`_FAMILY` 追加（grok は小数1桁）／初回スキャンは基準のみ／`FETCH_BUDGET`／`UNWATCHED_PROVIDERS` と「見た範囲で0件」／`NOISE_SEGMENTS`（URLスラッグ除去） |
| `main.py` | `_delegation_brief` / `_attach_brief`（system プロンプトに依頼の要旨）／`_harden_shell_encoding`（UTF-8境界） |
| `tools/make_og_cards.py` | パスセグメント一致＋`?v=` 配線を内蔵（リポジトリにも置いて版管理）／**日付は焼かない**（§9） |
| `og_card.py` | 11-29 の「`as_of` を焼く」を撤回（日付は焼かない） |
| `prompts.py` | SITE_RULES: 見張りは9社・未監視3社は「不明」／`make_og_cards` が配線までやる／**実物を見ない ✅ の禁止**／**カードに日付は焼かない**。GEMINI: **S10 はモデル名・単価だけを見る**（日付の有無は判定しない） |
| `test_regression_20261201.py` | 新規78項目（ネットワーク不要） |
| `test_regression_20261121.py` | 見張りのテストを「初回=基準、2回目=検出」の2回スキャンに更新 |
| `README.md` | スケジュール表記の cron が `TUE,THU,SAT` のままだった（実測は `SUN,TUE,THU,SAT`）ので合わせた |

## 8. 展開と実機確認

- ECR `:latest` digest `sha256:ac3d7b8d…` →（✅規約の追加で）`sha256:bcdaed63…`
  →（S10の修正で）`sha256:13e72042…` →（日付を焼かない方針で）`sha256:d456f010…`。
  タスク定義は `:latest` 参照なので更新不要
- `s3://akira-workspace/tools/watch_releases.py`（21,6xxB）と
  `make_og_cards.py`（10,941B）を差し替え
- 既存のOGカード32枚は**日付なしのままで正しい**（方針変更で描き直し不要）。
- `akira-config/site_plan` に QWEN-BLOCK を差し込み、同日に **2回** `run-task`（追いラン）
  1. 06:52〜07:07（15分33秒・18.6円）… 見張り9社が実機で動いた（`見張り 9/12社`）。
     ただし QWEN-BLOCK をやらずに ✅ を付けた（§6）
  2. 07:11〜07:26（14分47秒・32.1円）… site_plan を1項目に絞ったら**自分で直した**。
     `/pricing/` ja/en の Qwen ブロックが現在形になり、grep 検算つきで記録
- 追いランのログで見つけた新しい誤検知: xAI の見出しアンカー
  `grok-47-fast-pricing-cursor-and-grok-build-only` が「新モデル1件」として日報に出た
     → `NOISE_SEGMENTS` で除去（本物の `grok-4.20` / `grok-4.7-latest` は残ることをテストで固定）
- 本日の LLM 費用: 朝の定時ラン 135円 ＋ 追いラン 18.6／32.1円 = **約186円**（月予算 9,300円）
- 回帰: `20261201: 78/78`、`1119 / 1121(96) / 1122 / 1124 / 1127 / 1128 / 1129(43)` は ALL PASS

## 9. G: キービジュアルの日付を焼いていなかった（S10 の誤判定の裏側）

日報の一行「あのママは今日も『本文にある日付が画像に無い＝S10不一致』と言ってきた。
焼いてない日付の話だ。相変わらず視認は補助、正はピクセルと台帳だ」を検証した。

### 実際に見たもの

`/deepseek-v4-1-flash/` のカード（`ja-deepseek-v4-1-flash.png?v=20261128`）を開くと:

- `DeepSeek V4.1 Flash` / `入力 $0.15 / 出力 $0.60`
- 箇条書き3行。2行目に **`現行モデルは V4.1-Flash-1017（2026-10-17）`**
- フッターは URL だけ。**右下にページの日付は無い**

つまり Gemini の「`-1017` は画像内にありません」は**誤読**（はっきり書いてある）。
同時に「日付は焼かれていない」は**正しい**。

### なぜ焼かれていなかったか

描画器が2つある。

| | 使う人 | 日付 |
|---|---|---|
| `og_card.py`（リポジトリ） | `--wire` 用・手動 | `as_of`（無ければ `generated`）を右下に焼く（2026-11-29 の課題230対応） |
| `tools/make_og_cards.py`（workspace のツール） | **Akira・エンジニアが実際に使う** | 焼かない（11-29 の対応が入っていない） |

11-29 に「画像に焼く日付は `as_of`、R5 も `as_of`」と決めたが、**実行側のツールに
入っていなかった**ので、現場のカードは日付なしのままだった。日付が無いと
① S10 は永久に「本文の日付が画像に無い」としか言えない ② 人間が画像を見ても
古いかどうか分からない ③ R5 は台帳（`og_specs`）だけを見るので、`og_specs` が
ずれていれば気づけない、という三重の穴になる。

### 打ち手

1. **カードに「いつ時点か」は焼かない**（okamo 判断・2026-12-01）。
   - 画像URLは `?v=<generated>` で内容が変われば変わるが、**SNS側のキャッシュはURL単位で
     数日〜数週間残る**。日付を焼くと、取り直されなかったときに**古い日付が読者に見える**
     （サイトが古く見える）。焼かなければ、中身が事実（モデル名・単価）である限り古く見えない。
   - 「2026年12月版」のような**月だけの表記も焼かない**。月はキャッシュで翌月に残ると嘘になる
     し、R9（見出しの年月）と同じ保守負担を画像に持ち込む。
   - 鮮度の表明は HTML（updated-bar / JSON-LD / sitemap・max-age=300）に一本化。
     「画像が本文より古い」の検出は **R5**（`og_specs` の `as_of`/`generated` と dateModified）が
     担うので、ピクセルに日付を焼く必要はない。
   - 実測: 公開中のカード8枚を調べたところ**右下に日付は無かった**（`make_og_cards` は元々
     焼いていない。`og_card.py` の日付も公開物には入っていない）。→ 全32枚の描き直しは不要。
2. `make_og_cards` と `og_card.py` の両方から日付描画を外した（11-29 の「as_of を焼く」を撤回）。
   課題230 の意図（描き直しただけで緑にしない）は R5 の比較対象を `as_of` にすることで満たす。
3. S10 を判定可能な形にする: **焼かれたモデル名・単価が本文の現行と違わないか**の1点だけ。
   **日付の有無は判定に使わない**。画像1枚の依頼では S1〜S9/S11/S12 を判定しない。
   **読めなかった文字を「無い」と断定しない**（今回の `-1017` がまさにそれ）。

### なぜ「日付を焼く」をやめたか（判断の理由）

「画像に日付があった方が、人間が古さに気づける」は正しい。ただし:

- キャッシュされたプレビューは**こちらが描き直しても更新されない**。古い日付だけが残る。
- 日付がなくても、**古い単価・旧モデル名**が残っていれば読者は誤る。本当に守るべきは
  そちらで、それは S10 と R5 が見る。日付は「古さの目印」にしかならず、しかも
  目印だけが古くなる。
- 読者に鮮度を伝えたいなら `og:description`（テキスト）に書く。HTMLと同じく
  300秒で再検証され、URLが変われば取り直される。

### 残る問題（モデル側）

Gemini の視認そのものは直せない。今回も「画像に無い」と言い切った文字が画像にあった。
だから**最終判定はピクセルと台帳**（`notes/og-verify-20261201.md` の手法）で、
Gemini の指摘は「読めなかった候補」として扱う。ここは Akira の運用（視認は補助）が正しい。

## 10. 前提が変わったときの要注意事項

| 前提 | 崩れたとき |
|---|---|
| 見張りは**素のHTTPで取れる料金ページ**を持つ9社 | 5社目以降のサイトがJSレンダリングや bot 遮断に変えたら、その社は `failed_sources` に落ちる。「0件」ではなく「不明」として日報に出ることを確認する |
| 初回スキャンの社は基準のみ | `release_watch.json` を消すと、その日は新モデルが出ない。**状態ファイルも台帳の一部**として扱う |
| `grok-4.20` は 4.2 系（小数点以下1桁で切る） | xAI が `grok-4.10` のような**2桁が正当な版**を出したら、その系列は候補に出なくなる。`_FAMILY` の grok を疑う |
| 窓サイズ 40 は履歴肥大の対策 | 窓を広げると依頼文は残るが、費用が二次関数的に増える（2026-10-17 に 190ツールで 170円）。**窓ではなく system に置く**のが筋 |
| `strands_tools.shell` の出力は UTF-8 | 上流が `read_output` を直したら、この差し替えは不要（二重に当てても壊れないよう冪等にしてある） |
| `?v=` は `generated`（描いた日） | これは**URL**の話で、画像に焼く日付ではない。`as_of`（本文の最終更新日）と混ぜない（課題230） |
| カードに日付を焼かない | 焼くとSNSのキャッシュに古い日付が残る（12-01 に一度焼く実装にして撤回した）。「月だけ」も同じ理由で焼かない |
| 古さの検出は R5（`og_specs` の `as_of`/`generated` × dateModified） | `og_specs` を更新し忘れると R5 が緑のまま画像が古い。**描いたら spec も直す**（`facts` を変えたら `generated` も） |
| Gemini の視認は「補助」 | 判定の正はピクセル検査と台帳。Gemini の「画像に無い」は**誤読を含む**（12-01 に実在する `-1017` を「無い」と言った）。それを根拠に描き直させない |

## 11. 追記（同日 08:31〜08:53 の追いラン3）

okamo 指摘「トークン計算機の Gemini Carbon と Gemini Argon がプロモ価格（11/30まで）のまま。
pricing の方は変更できてるが、calculator のほうは更新漏れ」を受けて、**別の4件**を修正・デプロイし、
Fargate を手動起動して Akira に直させた。詳細は
`docs/incident-2026-12-01-calculator-price-and-false-green.md`。

- **計算機は台帳に追随していなかった**: `render_models_json` は新規行の追加だけで、既存行の
  `input/output` を一度も更新していなかった。Argon/Carbon が `2.0/10.0`（台帳 4.0/20.0）、
  **GPT-5.6 Sol が `4.0/20.0`**（台帳 5.0/30.0）。`data/models.json` の `updated` は 11-29 のまま。
- `self_check` は**ゲートが1本も動かなくても「公開可（ERROR 0）」**と言っていた（`rc=127` を
  数えていなかった）。→ 判定不能にした。
- WARN 287 の内訳が出ていなかった（285 が page_shape で、shared-text / og:title / sot-drift が埋没）。
  → 種類別に集計し、**珍しい種類から**見せる。追いランの日報は種類を列挙した。
- GPT税理士のレビューが**空振り**（依頼文のパスが `・` 区切りで、レビュー側は1パスとして読もうとした）。
  → `read_site_file`（SITE_LOCAL_DIR 基準・`・` 区切り対応・`NOT FOUND` を明示）を全員に配布。
- 追いランの成果: CALC-PRICE-SYNC ✅ / QWEN38-FRESH ✅（監査 ERROR 1→0、誤情報の訂正）/
  SOL-PROMO-END ✅、副産物で **Qwen4-Max のコンテキスト仕様の誤り（台帳20箇所）**。最終 ERROR 0。
