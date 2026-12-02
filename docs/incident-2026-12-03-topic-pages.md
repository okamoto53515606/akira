# インシデント 2026-12-03 — 新モデルを「3面」だけ通して、能力別の特集ページが腐る

対象: okamo 指摘「今日の自動ランでおかしかった点。`/timeline/` に Gemini 4 Live
Translate と Gemini 4 Live が追加されたが、以下関連ページの修正がない。
`/speech-api-pricing/` と `/multimodal/`」。

2026-12-03 05:11〜05:36 の自動ラン（日報・CloudWatch）と、公開物の実測にもとづく。
同日 06:29〜06:55 に再実行（§7）し、06:34 の追加指摘（OGカードの日付・§6）にも対応した。

## 0. 先に結論

| # | 事象 | 事実 | 打ち手 |
|---|---|---|---|
| A | 新モデルは年表・料金表・計算機に載った | `gemini-4-live` / `gemini-4-live-translate`（2026-12-02 公開）は3面すべてに着地し、Akira は `WATCH-NEW-1203` を DONE にした | — |
| B | 能力別の特集ページは空振り | `/speech-api-pricing/` は「Gemini 4 Live」0件。`/multimodal/` も0件で、同ページの「リアルタイム音声対話」の行は **Gemini 3.8 Live のまま** | 着地先を機械が名指しする（C） |
| C | 原因は「着地面の語彙が3つしかない」 | `_surfaces_shown()` も `shown_on` も timeline / pricing / calculator だけ。特集ページは `features` の文章で、台帳から自動では生えない＝**着地させる主体がいないと静かに腐る** | `features.<slug>.covers` ＋ `topic_pages` を台帳に持たせ、gate とミッションで見る |
| D | Akira は気づいていた | 05:18:03 のログに「gemini-4-live は Live API のモデル。multimodal ページに関係するかも」と自分で書いている。だが**合格条件（accept）にその2ページが無かった**ので作業に入らなかった | accept の型を規約に固定（下記 §4） |
| E | 同じ型が他にもある | `/pricing/` の Anthropic 節に「2026-11-03 確認」の注記が残り、そこだけ読むと Fable 5.1 が最新に見える（Akira 自身が site_plan に記録） | 追いランで `PRICING-NOTE-FRESH-1203` として修正済み（§7） |
| F | OGカードに日付が残っていた | `/timeline/` の `ja-timeline.png?v=20261203` に「2025年1月〜2026年11月。」「GLM-5.4（2026-11-23）」が焼かれていた（同日 06:34 の okamo 追加指摘） | 文面の日付検出＋描画拒否（§6） |

## 1. 実測（公開物）

```
GET /speech-api-pricing/  … gemini[- ]4[- ]live* = 0件
GET /multimodal/          … 0件
GET /timeline/            … Gemini 4 Live 6件 / gemini-4-live 2件 /
                            Gemini 4 Live Translate / gemini-4-live-translate 各2件
```

`/multimodal/` の該当ブロック（台帳 `features.multimodal.blocks[2]`、id `dedicated-h`
「ライブストリーミング・音声/画像/動画生成は『別モデル』に分化」）の
「リアルタイム音声対話」行は次のままだった。

| 用途 | モデル例 | In / Out |
|---|---|---|
| リアルタイム音声対話 | Gemini 3.8 Live / 3.8 Live Extended Thinking / 3.1 Flash Live Preview / 2.5 Flash Native Audio | 音声⇄音声 |

`/speech-api-pricing/` は TTS（読み上げ）と STT（文字起こし）だけを扱っており、
音声→音声の同時通訳（`gemini-4-live-translate`）を受ける節が存在しない。
タイトルも「【2026年11月版】」のまま。

## 2. なぜ機械が黙っていたか

1. **`_surfaces_shown()` の語彙が3つ**。台帳のモデルが「公開ページのどこに出ているか」を
   実物から判定する関数だが、見るのは `timeline/index.html`・`pricing/index.html`・
   `data/models.json` だけ。特集ページは対象外。
2. **`shown_on` の語彙も3つ**。`render_site.write_back_shown_on()` は
   `compute_shown_on()` の結果（3面）で台帳を上書きする。
3. **企画候補の文言が「3面に載せる」で終わっていた**。
   `_propose_themes()` の A0 は「料金比較・計算機・年表の3面に載せる」としか言わない。
   Akira はその通りにやって DONE にした＝**指示に従った結果の抜け**。
4. **特集ページは台帳の文章**。`features.<slug>.blocks[]` を書かない限り1文字も変わらない。
   `render_site` が描くのは既にあるブロックの書き戻しだけで、新しい能力の節は生えない。

つまり「Akira が怠けた」のではなく、**着地面の一覧がコードに無かった**。

## 3. 再発防止（実装）

### 3.1 台帳に「どのページが何を扱うか」を持たせた

- `facts.features.<slug>.covers` = `{"providers": [...], "modalities": [...]}`
  （`"*"` は全プロバイダ）。現在の宣言:

  | ページ | providers | modalities |
  |---|---|---|
  | speech-api-pricing | `*` | audio |
  | image-api-pricing | `*` | image |
  | multimodal | `*` | audio / image / video |
  | china-ai | DeepSeek, Alibaba(/Qwen), Zhipu/Z.ai, Moonshot, Xiaomi, MiniMax, StepFun | （指定なし＝全モダリティ） |
  | mai | Microsoft | （指定なし） |

- モデル側は `modalities`（text / audio / image / video）と
  `topic_pages`（`{"<slug>": "covered"|"n/a"}`）を持つ。
  **covered は「そのページの日英本文に名前と単価が実物で入っている」の意味**。
- `gemini-4-live` / `gemini-4-live-translate` は
  `modalities: ["audio"]`、`topic_pages: {"speech-api-pricing": "covered", "multimodal": "covered"}`
  を宣言した。**宣言と実物が食い違っているので、いま gate は ERROR 4件**（下記）。

### 3.2 公開ゲート `check_facts_consistency` に C9 を追加

```
[ERROR] topic-page-coverage
  - covered と宣言したページの**日英どちらか**に名前が無い（片肺も止める）
  - topic_pages のキーが台帳 features に無い／値が covered・n/a 以外
[WARN]  topic-page-coverage
  - 直近30日・単価ありのモデルに、covers が当てはまるページがあるのに
    topic_pages を一度も書いていない（着地先が未決定）
```

推測で全ページに撒かないために、**候補を出すのは `covers` があるページだけ**。
`covers` を持たないページは判定しない（誤爆より「決めない」を選ぶ）。
判定できないとき（ページが読めない）は「未掲載0件」ではなく **WARN『判定できず』**。

### 3.3 ミッションに「関連ページの追随」を追加

`main._topic_pages_line()` が毎朝、gate と同じ関数（`topic_page_gaps`）で
未着地を名指しする。

```
## 関連ページの追随（機械検知。料金比較・計算機・年表の3面だけでは終わらない）
- `/multimodal/` の日英本文に**名前が無い**: gemini-4-live（2026-12-02）・gemini-4-live-translate（2026-12-02）
- `/speech-api-pricing/` の日英本文に**名前が無い**: （同上）
- ここは台帳の `topic_pages` で **covered と宣言済み**＝載っていないのが違反。
  `check_facts_consistency`（topic-page-coverage）が **ERROR で公開を止める**。
- 依頼するなら accept に「`/multimodal/`・`/speech-api-pricing/` の**日英両方**の本文に
  <モデル名> と単価が実物で入っている（grep の件数を報告）」を必ず入れる。
```

`_propose_themes()` の A0 も「3面に載せる」→「3面に載せ、**その能力を扱う特集ページにも
着地させる**」に変えた。

### 3.4 規約は実行者側にも置いた

- `SITE_RULES`（Akira が読む）: 「新モデルの着地は3面で終わらせない」＋
  `topic_pages` の書き方＋載せないなら `n/a` と理由を site_plan に1行。
- `CLAUDE_ENGINEER_PROMPT`（実際に書く側）: 同じ規則＋
  **特集ページは台帳 `features.<slug>.blocks[]` が正**で、節を増やすときは
  HTML の `<section>` と台帳を同数・同順で足す（`render_features` は件数不一致だと
  触らない）こと。

## 4. 検証

- `test_regression_20261203.py` **22 passed / 0 failed**。
  ① 音声モデルは speech-api-pricing と multimodal にだけ紐づく（image/china-ai に誤爆しない）
  ② covered 宣言と実物の食い違いは ERROR／日英とも載せれば 0
  ③ 未決定は WARN（黙って緑にしない）
  ④ ja だけ入れたら en を名指しして ERROR
  ⑤ 素のテキストモデルは鳴らない
  ⑥ mission に着地先が名指しされる／`{topic_line}` が雛形にある
  ⑦ ページが読めないときは「判定できず」
- 既存回帰: 20261119 ALL PASS／20261121 96／20261122 20／20261124 8／20261127 35／
  20261128 38（`topic_line` 追加に合わせて format 呼び出しを1行更新）／20261129 44／
  20261201 78／20261202 12。
- 実データ（公開中の5ページ＋S3の台帳）で gate を実行 → `topic-page-coverage` ERROR 4件
  （2モデル × 2ページ）。**宣言と実物の食い違いがそのまま出る**ことを確認。

## 5. デプロイ

- ECR `:latest` … `sha256:8f558987…`（main.py / prompts.py / og_card.py）
- S3 `akira-workspace/tools/check_facts_consistency.py` … 30,291 B（C9 追加）
- S3 `akira-workspace/tools/make_og_cards.py` … 12,747 B（日付ガード追加）
- S3 `akira-workspace/data/facts.json` … covers / modalities / topic_pages を追加
- S3 `akira-workspace/data/og_specs.json` … timeline / china-ai の facts から日付を除去
- S3 `akira-llm-site/assets/og/{ja,en}-{timeline,china-ai}.png` … 差し替え
- CloudFront `E1V1Y3U21T20G` … 画像4パスを無効化（`I9IX1E71K9OVBR0FEZJS0H4XQA`）
- タスク定義は `:latest` 参照なので更新不要。

## 6. 追加指摘 — OGカードに日付・年月が残っていた（同日 06:34 okamo）

指摘: 「OGがぞうには日付いれないルールだったはずだが、本日更新した `/timeline/` の
`assets/og/ja-timeline.png?v=20261203` に日付と月が残ったまま」。

実測（公開中の画像）:

```
• 2025年1月〜2026年11月。発表日・料金・出典を1行ずつ
• GLM-5.4（2026-11-23）Loop Transformer・750B を追加
```

`og_card.render()` は 2026-12-01 に **as_of の行を描かない**ようにしたが、
**箇条書きの文面は素通し**だった。`make_og_cards`（実際に描くのはこのワークスペース
ツール）も同じ。描画側で日付を消すだけでは、`facts` に書かれた日付は焼かれる。

対策:

- `og_card.date_like_phrases()` / `assert_no_dates()`: `title` と `facts` の全文を検査し、
  日付・年月があれば**描かずに ValueError**（`render_page` は `dry` でも止める）。
- `make_og_cards._date_like()`: 同じ正規表現で事前検査し、該当ページは**描画せず**
  「描画しませんでした（日付）」と差し戻す（`generated` も `?v=` も進めない）。
- 検出対象: `2026-11-23` / `2026/11/23` / `2026.11.23` / `2026年11月(23日)` /
  `November 2026` / `23 Nov 2026`。
  **対象外**: モデル名の版数（`GPT-5.6 Sol`・`V4.1-Flash-1017`）・金額（`$0.75`）・
  コンテキスト長（`1.05M`・`128K`）・パラメータ数（`750B`）。
- `/timeline/` の `facts` から日付を外して描き直し、`?v=` を配線、CDNを無効化。
- 規約は `SITE_RULES` と `CLAUDE_ENGINEER_PROMPT` の両方に追記（実行者側にも届かせる）。

同じ理由で日付が残っているカードが他に11枚ある（`/deepseek-v4-1-flash/`・
`/gemini-3-8-flash/`・`/glm-5-3-flash/`・`/gpt-6/`・`/gpt-6-1-sol/`・
`/gemini-3-5-flash-lite/`・`/jpy-pricing/` の日英）。**次に描き直すときに差し戻される**
ので、そのときに文面から日付を外す（リリース日・知識カットオフも含めて焼かない）。
なお `/china-ai/` の ja/en も同じ理由で日付が入っていたため、この作業で一緒に
外して描き直した（12-03 のランの終盤に Akira が描き直した2枚）。

## 7. 自律再実行（Fargate）

`aws ecs run-task --cluster akira --task-definition akira-daily`（06:29:33〜06:55:08・
**25分35秒・exit 0・約106.0円**）。依頼文は書かず、ミッションとゲートだけを渡した。

| # | item | 結果 | 根拠（実物） |
|---|---|---|---|
| 1 | TOPIC-COVERAGE-1203 | ✅ 58.4円 / 96ツール | 朝の self_check が `topic-page-coverage` **ERROR 4**（2モデル×2ページ）。台帳 `features` の blocks に日英で追加して描画・公開。実物 grep: `/multimodal/` ja に Gemini 4 Live 12件・Translate 5件、en 11/5、`/speech-api-pricing/` ja/en 7/2/3 |
| 2 | PRICING-NOTE-FRESH-1203 | ✅ 15.1円 / 39ツール | `/pricing/` の「2026-11-03 確認・Fable 5.1/Mythos 5.1 を反映」注記を 2026-12-03 の1回取得に統合。旧文言 ja/en 0件 |
| 3 | OG-CHINA-CHECK-1203 | ✅ 8.4円 / 29ツール | `/en/china-ai/` のカードが **2026-11-21 の MiniMax 行のまま**配信されていた（`og_specs` の stored digest がその版）。R5 は日付しか見ないので緑だった。ja/en 描き直し・`?v=20261203` 配線 |

- **ゲートが仕事をした**: 起動時の `self_check` が ERROR 4 を出し、Akira は「3面だけでは
  終わらない」と判断して特集ページを直した。ミッションの名指し（`_topic_pages_line`）と
  同じ内容が2方向から届いた形。
- 修正後に同じゲートを再実行して **`topic-page-coverage` 0件**を確認（ローカルの
  公開物コピーで実測）。
- GPT税理士が `$0.005/分 → $0.0045/分` をクリティカル指摘し、反映されている
  （Akira の依頼文に前日の数字が残っていたのを、レビューが止めた）。
- **残**: `og_specs` の `digest` と実物の食い違いを見る検査が無い（R5 は日付だけ）。
  Akira が site_plan の次回1番に「全ページの digest 総ざらい」を入れた。