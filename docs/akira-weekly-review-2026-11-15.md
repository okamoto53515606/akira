# Akira 週次レビュー用サマリ（2026-11-15）

毎週土曜に **Akira 以外の LLM** がこの文書を読み、改善の妥当性をチェックするための資料。
過去の詳細は `docs/facts-ledger-plan-2026-11-14.md`（以下「詳細MD」）にある。**この文書だけで判断できる**ように書く。

---

## 0. この文書の使い方（レビューする側へ）

1. §1 の前提を読む（ここが違えば結論も変わる）
2. §2 の表を見る。**「仮説」が「結果」で反証されているか**、「結果」に数値の裏づけがあるか
3. §3 の未判定項目を見る。**判定日と合格条件が数値になっているか**
4. §4 の2つの核を見る。打ち手が**コードで強制されているか**（プロンプトに書いただけの願望が残っていないか）
5. §5 の依頼に答える

### 0-1. 毎週土曜の手順（運用）

```bash
# 1) その週の実測データを機械で集める（LLMコスト0）
python3 scripts/weekly_review_data.py --days 7 --out docs/weekly-data-YYYY-MM-DD.md

# 2) 前週のこのファイルを複製し、§2 を「その週やったこと」に差し替える
cp docs/akira-weekly-review-2026-11-15.md docs/akira-weekly-review-YYYY-MM-DD.md

# 3) 別LLMに §5 の5問を渡す（データは 1) のファイルを添付）
```

`weekly_review_data.py` が出すもの: 日別の「日報の有無 / 依頼事項の字数 / site_events 件数 /
cache当日分」、その週に公開したものの一覧、依頼事項の中身、台帳のボトルネック
（単価未取得・料金比較に未掲載・状態未確認の件数）。

**依頼事項の字数が0に近いほど「Akiraが自分で決めている」**。11-14 は 615字（＝okamoに判断を
丸投げしていた）、11-15 は **0字**。

---

## 1. 前提

| 項目 | 内容 |
|---|---|
| サイト | `llm.okamomedia.tokyo`（LLM の料金比較・計算機・年表・特集。広告なし・日英同格） |
| 実行基盤 | AWS ECS Fargate（us-east-1）。EventBridge で 日・火・木 05:00 JST |
| 構成 | **Akira**（DeepSeek V4.1 Flash / 統括・企画・日報）→ **Claudeエンジニア**（DeepSeek / 調査・執筆・公開）→ **GPT税理士**（事実レビュー）・**Gemini子育てママ**（画像と視覚レビュー） |
| 予算 | 月 9,300円。1ラン約 50〜60円 |
| 永続化 | S3 `akira-workspace`（作業場）＋ 事実台帳 `data/facts.json`。サイトは S3 `akira-llm-site` |
| 品質ゲート | 8本のコードゲート（`check_page_shape` / `check_css_contract` / `check_site_integrity` / `check_dates` / `check_facts_consistency` / `check_site_pages` / `check_sections` / `page_audit`）＋ 決定事項の機械照合＋ 台帳ズレ検査。公開は ERROR 0 が条件 |
| 当日わかった重要事実 | **プロンプトに書いた手順は実行されない。コードでやるか、ゲートで止めるかしか効かない**（§2 の複数行がこの実証） |

---

## 2. やったこと（課題 / 仮説 / やったこと / 結果）

| # | 課題 | 仮説 | やったこと | 結果（未判定含む） |
|---|---|---|---|---|
| 1 | Akira が「為替は財務省仲値か ECB か」と毎回聞く | 決定が**プロンプト本文に入っていない**から（台帳と計算機HTMLにしか無い） | `SITE_RULES` に「決定事項（蒸し返すな）」節を新設。先頭が **1ドル=155円固定** | **完了**。修正前 `grep -c '為替\|155' prompts.py` = **0**。実ランで日報に「財務省だのECBだのを漁る手間がなくなった」と本人が記載 |
| 2 | 新規ページがトップ／`/changelog/` に出ず、毎回手で HTML を直している | 生成漏れではなく**順序**（`site_events` 登録が描画の後） | `site_upload` が登録直後に入口6ファイル（トップ・更新履歴・sitemap 等）を再描画・公開 | **完了**。`frontier-model-comparison` は台帳にあるのに HTML 出現 **0** だった。修正後、新ページ `/jpy-pricing/` が**同一ランで** トップ2箇所・changelog 1箇所 |
| 3 | 日英で片方だけ直して漏れる（特集ページ本文） | 本文が**2つのHTMLに分裂**しているから | 特集5ページの本文を台帳の `features.<slug>.blocks[]` へ。`heading.ja/en` `body.ja/en` の**1レコード2フィールド** | **完了**。28ブロック。2回目の描画で**差分0**（バイト一致）。台帳の1フィールドを直すと**日英両方が変わる**ことを実測 |
| 4 | Akira が自分の成果を検証できない（「`check_page_shape` は存在しない」と誤認した実績） | 7本のゲートを**個別に叩く手順は踏まれない** | `tools/self_check.py` を新設し、7ゲート＋決定事項＋台帳ズレを**1呼び出し**に。Akira にも配布 | **完了**。実ランで **Tool #1: self_check**。わざと3つ壊して発火確認（Newラベル／言語切替リンク／台帳無視の手編集） |
| 5 | サイト運営・企画の主体が okamo に移っていた | Akira に**企画の入力が無い**（`site_plan` は okamo の指示で埋まる） | `_propose_themes()` が台帳とサイトから企画候補を**コードで出す**（新モデルの漏れ／30日以上更新なし／状態未確認／preview長期化） | **完了**。実ランで Akira が**自分で `/jpy-pricing/` を企画・公開** |
| 6 | 新規ページの公開に okamo の承認が要る | コード上の承認は無く、**日報の「依頼事項」が実質の承認**になっていた | 「企画と公開の権限」節。公開条件は **`self_check` の ERROR 0 のみ**。依頼事項は「okamo にしか決められないこと」だけ | **完了**。実ランで**依頼事項 0字**、Akira が独断で公開 |
| 7 | 台帳と HTML のズレを検出できない | 手編集は次の描画で黙って消える | `self_check` に「台帳とのズレ」検査を追加（一時コピーで描画して差分を見る） | **完了（実バグを発見）**。`en/timeline` の見出しが `Meta&#39;s` のようにエンティティ入りで、描画側の `escape()` で `&amp;#39;` に二重化。台帳を素のテキストに直して公開 → 現在 **0件** |
| 8 | CloudWatch に `NoSuchBucket` が4件（14:32:54）＋「出力45kトークン」の警告 | `tools.py` の `site_upload` から **`@tool` が1行消え**、エンジニアに渡っていなかった | `@tool` を復活。加えて**起動時に必須ツールの `@tool` を検知**する `_missing_tool_warning()` を追加（欠落時はミッション冒頭に警告を出す） | **完了**（検知は故意に壊して発火確認）。原因は「ツールが無い→boto3でバケット名を総当たり（`llm.okamomedia.tokyo` 等）→ NoSuchBucket → 8ファイルを文字列で送る高コスト経路に逃避」 |
| 9 | okamo の質問「新モデルのリサーチと掲載は最優先に入っているか」 | 企画候補に**明示されていなかった**（間接的にしか効いていなかった） | 企画候補の**1番**に「直近21日で単価が無い／料金比較・計算機・年表に未掲載」を機械で並べる。`SITE_RULES` にも「毎回の最優先」と明記 | **完了**。実データで `gemini-4-hydrogen`（pricing 未掲載）・`qwen4-max-preview`（pricing/calculator 未掲載・単価未取得）・`gpt-6-cyber`（同）等を検出 |
| 10 | 鮮度キュー（古い単価の再取得）が2ラン連続で0件 | **プロンプト注入は実行されない** | ランの直前に**コードが**キュー先頭3件を取得してミッションに結果を差し込む | **完了**（前ランで実働） |
| 11 | 本日の初回デプロイが起動直後に落ちた（exit 1） | 自作ツールに `@tool` 付け忘れ＋`run_daily` のスコープ誤り | 両方修正して再実行 | **完了**。15分53秒・exit 0。**イメージ内 import 検品では見つからない型**だったので、検証手順も記録した |
| 12 | 為替の決定が英語側に反映されていない | 日英で同じ決定を別々に書いていた | 英語計算機の注記を「¥155 per USD, fixed site-wide」に | **完了**。決定事項の機械照合で検出（修正前 ERROR 1 → 0） |
| 13 | `/china-ai/` のメインビジュアルだけ古い（2026-10-29・「Qwen 4 は学習中」）／目次と本文がくっついている | 画像の文面が**生成スクリプトの文字列リテラル直書き**で本文と繋がっていない。`.toc` に下余白が無い | 仕様を `data/og_specs.json` に移し、`og_card.py`（Pillow・イメージ同梱フォント）で4枚を描き直し。`.toc{margin:0 0 1.75rem}` を追加 | **完了**。画像の日付= 11-17・Qwen 4=「11/11〜11/25 プレビュー」に。目次の隙間は**実測 0px → 28px**。同型（目次＋`padding-top:0`）が**86中30ページ**あり同時に直った |
| 14 | `/deepseek-v4-1-flash/` が9月の情報と10-17の更新の寄せ集めで「結局いまどうなのか」が分からない（`/en/` 同様） | 「追記で積む」書き方が原因。ゲートは**同一ページ内の新旧併存**を見ていない | 4ページを現在形に再構成。ベンチは**現行1017の1表**に統合。日付を 11-17 に統一。Azure カタログは **Version 2026-09-10 のまま**（旧バナーの「カタログも1017」は誤り）と分けて明記 | **完了**。`/deepseek-v4-1-flash/` 内の日付は **11-17×17 / 10-17×8 / 11-13×2**（9月の日付は0）に。EN の H1・JSON-LD headline も `November 2026` に |
| 15 | 直したのに**古い画像が見える**（CDN・ブラウザ） | S3は新しくなっていたが、`Cache-Control` を付けていなかったため CloudFront は既定24時間・ブラウザは推測キャッシュ。URLが同じなので差し替えが伝わらない | og:image / twitter:image / 本文の `img` に **`?v=<生成日>`** を付与（`og_card.py --wire` が描画時に自動更新・冪等）。アップロード全経路に `Cache-Control` を明示（HTML は `max-age=300, must-revalidate`／画像・CSS は `max-age=3600`）。修正画像はピンポイント invalidation | **完了**。公開4ページすべて `og:image`・`img` に `?v=20261117`、画像は `cache-control: public, max-age=3600`、HTMLは `max-age=300, must-revalidate`。**HTMLは `/*` でないと落ちない**（viewer-request で `/x/`→`/x/index.html` に書き換わるため）＝既知の罠を再確認 |
| 16 | 上記を**人間の目視で見つけていた**（既存ゲートは全部 ERROR 0 で通した） | 「画像の中の文字」と「同一ページ内の新旧併存」は機械の検査対象外だった。監査を**人が思い出してやる**前提になっていた | `page_audit.py`（R1〜R8: 日付不一致／追記バナー／表の行衝突／見出しの年月／**キービジュアルが本文より古い**／日付で始まる見出し／取得日の陳腐化／同じ指標に複数値）。監査対象は **GA4のPV・GSCのクリックで優先度**をつけ、**上位5は7日以内・他は21日以内**に1回を義務化（対象選定も実施検算もコード）。Gemini に **S10**（画像と本文の一致）、GPT に「新旧混在はクリティカル」 | **完了**。修正前のページ（S3バージョニングから取得）で R2/R4/R5/R6/R8 が発火、修正後は0件（**回帰21項目 PASS**）。`check_site_pages` に「`?v=` が無ければ ERROR」を追加（負のテストで発火確認）。ミッション差し込みとツール登録は**配線9項目 PASS**、**イメージ内**でも監査0件・OG生成を実測 |

---

## 3. 未判定（判定日と合格条件）

| 判定日 | 見るもの | 合格条件 |
|---|---|---|
| 11-17 | `check_facts_consistency` | ERROR 0・WARN 3件未満 |
| 11-17 | timeline の日付形式・降順・ja/en 差分 | 差分0・全日付 `YYYY-MM-DD` |
| 11-19 | 新規エントリの位置 / 追記ブロックを持つページ数 | 末尾追記が起きない・8件から増えない |
| 11-21 | 改稿ページの GSC CTR・平均順位 | 未改稿の対照ページ比で悪化していない（11-18 までの確定分） |
| 11-28 | `price-sot.json` の `last_verified` / 状態語の矛盾 | 14日以内 / 0件 |
| 12-01 | Carbon・Argon の価格 | $4/$20 で表示 |
| 毎ラン | cache の当日分 / critical の引用 / `site_plan`・`lessons` の字数 | 当日 / 引用なし 0件 / 8,000字・4,000字以内 |
| 毎ラン | 今日の必須監査（`page_audit` の ERROR 0・実施済み） | 割当ページの ERROR 0 ／ 日報の「自動メンテナンス」に「実施済み」が出る（未実施なら**未実施**と出る） |
| 毎ラン | 企画候補1番の「新モデルの漏れ」 | 0件に近づく（今は5件） |

---

## 4. 今後やりたいこと

### 4.1 【核1】Fargate Akira の自己改善ループ — 自律的に改善できる状態にする

**目的（忘れない）**: 役に立つサイトを作り、PV を増やす。

**現状**: 描画・ゲート・候補抽出・鮮度取得は**コード**で回るようになった。ここが今日の最大の前進。
一方で「うまくいかなかったことを翌週に活かす」部分はまだ弱い。

| 足りないもの | なぜ効くか | 規模 |
|---|---|---|
| **判断ログ** | 「なぜその変更をしたか」が残らず、翌日同じ判断をやり直している（為替の質問がその実例） | 中 |
| **失敗の自動還元** | ゲートが止めた理由は `lessons` に自動記録する仕組みがあるが、**プロンプト側に昇格させる経路が無い**（同じ失敗が月単位で再発する） | 中 |
| **未判定の自動判定** | §3 の判定を**人が見に行っている**。期日が来たら機械が判定し、落ちたら `site_plan` に差し戻すべき | 小 |
| **公開前リハーサル** | 変更 → 描画 → ゲート → 戻せるか、を1コマンドで確認できない | 小 |

**目標状態**: okamo が何も言わなくても、毎ラン「新モデル調査 → 掲載 → ゲート → 公開 → 日報」が回り、
okamo は**例外（＝okamo にしか決められないこと）だけ**を見る。

### 4.2 【核2】公開サイトの品質向上

品質の内訳と、いまの担保方法:

| 品質の内訳 | いまの担保 | 残っている穴 |
|---|---|---|
| 情報が古い | 鮮度キュー（コードが取得）＋ `check_facts_consistency` | 新モデルの**未掲載**（今日、候補1番に入れた） |
| 重複 | `check_site_integrity` の page-dup | 同一事実が複数ページで別方向に書かれる型は未検出 |
| レイアウトずれ | `box-width` / `container-escape` / `check_css_contract`（CSSの必須プロパティ） | 実画面の見た目は Gemini の S1〜S8 とスクショ依存 |
| 説明が長い | `long-text` / 目次の自動生成 | 3,000字制限は用語集では不可能と判断し目次で解決 |
| わかりにくい | Gemini S1〜S8（**実画面のスクショ必須**） | 観測が主観的。GA4 のエンゲージメントと結びついていない |
| 間違い | GPT税理士（**引用が無い critical は機械的に降格**） | レビュー担当の証拠が古い cache にならないよう当日分のみ渡す |

**残タスク（詳細MD §9-1）**:
- **T55** ヒーロー画像を全ページに広げるか決める（用語集・個別モデルページは未適用）
- **T56** 「色の変化」の機械判定を強める（今は「10行以上の表＋色分け0」だけ）
- **T63** 画像生成スクリプト6本を `_font.get_font()` に寄せる（書体を1箇所で差し替えられるように）

**目標**: **同じ失敗を2回しない**。失敗したら①ゲートに1行足す ②観点が無いなら Gemini のチェックリストに1行足す、のどちらかで必ず捕捉する。

---

## 5. レビューしてほしいこと（別LLMへの依頼）

1. §2 の表で、**「結果」が「仮説」を反証できているか**。できていない行を指摘してほしい
2. §2 の「完了」のうち、**根拠が数値でないもの**はどれか
3. §3 の合格条件のうち、**数値で判定できないもの**はどれか
4. §4 の打ち手のうち、**プロンプトに書いただけで終わっている（＝実行されない）もの**はどれか
5. 2つの核（自己改善ループ／品質向上）に対して、**抜けている課題**は何か

---

## 6. 詳細

- 詳細MD: [`docs/facts-ledger-plan-2026-11-14.md`](./facts-ledger-plan-2026-11-14.md)
  - §9-2d … 本日の手動ラン（5回目）の実測
  - §9-1b … 本日閉じた項目の一覧
  - §9-1 … 残タスク
  - §9-2 … 期日待ちの判定表

---

## 7. 2026-11-21 追記（11-21 の自動ランで見つかった3件）

11-19 までの結論（「プロンプトに書いた手順は実行されない。コードでやるか、ゲートで止めるかしか効かない」）が、
**そのまま次の穴を突いた**。7ゲート・ページ監査はすべて ERROR 0 で通っていた。

| # | 事象 | 原因（コードの事実） | 打ち手 | 結果 |
|---|---|---|---|---|
| 1 | GPT-6.2 Astra / Sol（2026-11-17 公開）に気づかず、日報に「新モデルの漏れ 0件」と書いた | `_propose_themes()` の「漏れ」判定が**台帳 `facts.json` の走査**だった。台帳に無いモデルは候補になりえない＝**自己参照**。公式料金ページを読む工程が無い | `tools/watch_releases.py` を追加。毎ラン4社（OpenAI/Anthropic/Google/DeepSeek）の公式料金ページを取得し、**台帳に無いモデルIDを系統の最大版で並べて**ミッション先頭に差し込む。取得失敗は「不明」と書く | **完了**。古い台帳に対して `gpt-6-2-astra` / `gpt-6-2-sol` を検出、修正後の台帳では0件（回帰テストで固定） |
| 2 | 代わりに古いモデルを「新着」として年表に足した（Claude Mythos 5.1・GPT-5.6 Sol／Luna・Gemini 3.1 Flash-Lite） | 台帳のスタブに `released` が無く、エンジニアが**ページの `datePublished` をリリース日として代入**した（ログに明記）。Mythos 5.1 は既存項目と**同じ日に二重掲載**。既存ゲートは表を見るが**年表のカード**を見ていない | `page_audit` に R12（同日・同出来事の二重掲載）・R13（カード日付≠台帳の `released`）・R14（`released_source` が未確認なら年表に出さない）を追加。台帳に `released_source` を導入。4件を撤回し、GPT-6.2 を **2026-11-17**（OpenAI RSS の pubDate）で1件追加 | **完了**。発表中の日付を一度 11-21 と書いたが、RSS で 11-17 と確認して直した（同じ轍を踏まないための `released_source`） |
| 3 | `/china-ai/` の「MiniMax が Kimi と同じブロック」を、MiniMax だけの**独立セクション新設**で直した | 指示が「ブロック見出しを逐語で」だった（＝h2 と解釈される）。台帳の編集単位が `blocks[]`（h2）しかなく「同じ h2 の中のカードを動かす」操作に名前が無い。検証も「見出しがあること」だけ | 台帳で MiniMax を **lab-grid のカード**に戻し、独立セクションと目次項目を削除。公開ゲートに**構造の後退**（`section-title` 増／`lab-card` 減）を追加（意図する場合は `data/structure_allow.json` に明記） | **完了**。カード8枚・セクション6。実URLで確認済み |

### この1件から出た原則（§4 の核に足す）

- **「漏れが無い」を自分の台帳で判定しない**。台帳は既知の一覧であって、外の世界の一覧ではない。
  「知らないことがある」を検知できるのは、**外のソースを読むコード**だけ。
- **事実の「値」だけでなく「出どころ」を台帳に持たせる**。`released` だけを持つと、
  埋まっていない欄を「それらしい別の日付」で埋める圧力が生まれる（今回はページの公開日）。
- **不具合の修正は、再現条件の粒度で指示する**。今回の再現条件は「カードの所属」で、
  「セクションが無いこと」ではなかった。**構造の枚数をゲートで数える**のが効く。

### 観測と依頼の契約（同日追記）

「対策しても毎回間違える」の原因は、**分析の入力が欠けていた**こと。実測すると
`_debug_log_io` は `logger.debug`（logger は INFO）で**指示・応答が1件も残っていなかった**。
また依頼文・ツール引数・成果物を結ぶ `run_id` が無く、毎回「たぶんこうだ」で分析していた。

- **trace**（DynamoDB `akira-trace` / TTL120日、本文は S3）: `run.start`・`mission.built`・
  **`prompt.system`（合成後のシステムプロンプト全文）**・`delegate.request/result`
  （ツール内訳付き）・`item.status`・`gate.result`・`publish`・`run.end`
- **依頼の契約**: `ask_claude_engineer(request, item_id, accept)`。**1依頼1項目**を機械で強制
  （番号付き2項目は拒否）、`accept` は数えられる条件、応答に `DONE:`/`NOT_DONE:` が無ければ
  ハーネスが未確認として日報の**受領書**に書く（LLMの文章では消せない）
- **publish_and_verify**: 描画→ゲート→公開→invalidation→実URL照合を1呼び出しに
  （1依頼83回の儀式を減らす）
- 公開（オープンデータ）は**生の表を出さない**。`scripts/publish_trace.py` が
  allowlist＋二重伏字で JSONL を作り、別の公開バケットに置く（バケット公開は okamo判断）。
  詳細: [`docs/observability-2026-11-21.md`](./observability-2026-11-21.md)
- 検証: `test_regression_20261121.py` **40/40 PASS**、実テーブル・イメージ内でも書き込み確認

### デプロイ（11-21）

S3 14ファイル＋CloudFront invalidation `/*`（ID `IBUO8TTEVLQ84YU1VMGJ96NN1K`）／
workspace `data/facts.json`・`data/og_specs.json`・`tools/watch_releases.py`／
ECR `akira:latest` digest `sha256:a9ddd65b…`。詳細は
[`docs/incident-2026-11-21-release-blindspot.md`](./incident-2026-11-21-release-blindspot.md)。

---

## 8. 2026-11-22 追記（計算機の円換算が全行¥0／更新履歴が0件）

11-21 に追加した `publish_and_verify`（儀式の削減）が、**`site_upload` の仕事の一部を
置き去りにしていた**。7ゲート・ページ監査・公開契約チェックはすべて ERROR 0 で通っていた。

| # | 事象 | 原因（コードの事実） | 打ち手 | 結果 |
|---|---|---|---|---|
| 1 | トークン計算機の「参考円換算」が全行 ¥0（11-15 から7日間） | 計算機のJSは `data/models.json` の `fx.usd_jpy` を読むが、`render_models_json` が `fx` を書いていなかった。為替入力の初期値も空 → `f=0`。契約検査は `models` 配列と「JSONを参照しているか」だけを見ており、**計算結果の値**を見ていなかった | 計算機データの契約に `fx.usd_jpy` を必須化／`#fx-rate` の初期値>0 を検査／`repair_calculator_fx()` で台帳 `facts.fx` から決定論的に修復／描画側が `fx` を書く | **完了**。実測 59行が ¥28/¥30/¥31（0円なし） |
| 2 | `/changelog/` に今日の更新が0件（sitemap lastmod だけ 11-22） | `publish_and_verify` が `site_upload` の「変更ページを `site_events` に足す」「入り口を再描画して公開する」を持っていなかった。11-22 は `publish_and_verify` を7回だけ使用＝`site_events` は 11-21 のまま。描画は冪等で「その呼び出しの差分」しか返さないため、先に別呼び出しで描かれた changelog は公開対象外だった | `publish_and_verify` に登録・入り口再描画・sitemap lastmod を通す。HTMLを含む再公開の invalidation は `/*`。今日の4件を台帳に足して公開 | **完了**。11-22 エントリ4件 |
| 3 | トップの「直近の更新」だけ 11-21 のまま | `/changelog/` とトップは同じ台帳から描くが、描画関数が別（`render_changelog` / `render_home`）。前者だけ直して公開したため、2か所が食い違った | 公開契約 C6（トップの最新日 vs 台帳の最新イベント日）を追加。`refresh_entrypoints()` でトップ・履歴・sitemap をまとめて描き直し、違反時は自動実行 | **完了**。`/`・`/en/` とも先頭3件が 11-22 |

### この1件から出た原則（§4 の核に足す）

- **「配線」ではなく「値」を検査する**。`data/models.json` を読んでいることは正常の証拠にならない。
- **冪等な描画の「差分」を公開対象にしない**。公開ツールは状態（`site_events`・実ファイル）から対象を決める。
- **lastmod は中身が変わったときだけ動かす**。日付だけ進むと「更新した」という嘘の信号になる。

詳細: [`docs/incident-2026-11-22-calculator-and-changelog.md`](./incident-2026-11-22-calculator-and-changelog.md)

---

## 9. 2026-11-24 追記（Claudeエンジニアが起動しない／共有MCPの同時起動レース）

11-24 05:00 の定時ランで、**Claudeエンジニアが一度も起動しなかった**。
`the client session is currently running` で Agent生成が2回連続失敗。サイトの健全性
（公開契約・`self_check`・ページ監査）は全部 ERROR 0 で、壊れたのは「委任先を組み立てる」
段階だけだった。本命の `qwen4-max-preview` の3面反映（11/25 期限）は未実施。

| # | 事象 | 原因（コードの事実） | 打ち手 | 結果 |
|---|---|---|---|---|
| 1 | エンジニアのAgent生成が2回とも `Failed to start MCP client: the client session is currently running`（05:14:08 に同一秒・同一オブジェクト） | Akiraが `ask_claude_engineer` と `ask_gemini_mother` を**同じターンで並列に**呼んだ。brave/firecrawl の MCPClient は委任先3AIで共有。strands の `load_tools()` は `_tool_provider_started` が False なら `start()` を呼ぶが、このフラグは**起動完了後**に立つ。2スレッドが同時に生成すると後発が「起動中」を見て `start()` を拒否される | Agentの**生成だけ**を `_MCP_INIT_LOCK` で直列化（実行は並列のまま。2人目は起動済みツールを再利用） | **完了**。エンジニア3回とも起動（100/76/9ツール） |
| 2 | 既存の再試行が同じ穴に落ちた | 11-17 の `_revive_dead_mcp()` は「started だが session 死亡」だけを扱い、**未started＋session生存（＝他スレッドが起動中）** を「正常」として素通り。再試行は待たずに同じ `start()` を叩いた | 3状態（正常／接続切れ／起動中）で分岐。「起動中」は `stop()` せず（相手の道具を殺す・keepaliveも消える）最大180秒待つ | **完了**。`test_regression_20261124.py` 8/8 |
| 3 | 定時ランで落ちた作業のやり直し | ハーネス側の不具合なので、次回まで待つと 11/25 期限に間に合わない | 修正イメージで Fargate を1回だけ再実行（`run-task`）。依頼文は書かず site_plan から Akira 自身に選ばせる | **完了**。台帳ズレ4件→0、`/glm-5-3-flash/` 刷新、GLM-5.4 を三面反映、changelog 11-24 に3件 |

### この1件から出た原則（§4 の核に足す）

- **共有リソースの初期化は「生成フェーズ」で直列化する**。実行を並列にしたいことと、
  初期化を並列にしてよいことは別。ロックは「生成」にだけ掛ける。
- **状態は2値でなく3値で扱う**（正常／死んでいる／起動中）。「未開始」を「正常」と
  同一視したせいで、リトライが同じ穴に落ちた。
- **リトライは「原因が解消する経路」を持たせる**。待たずに同じ呼び出しを繰り返す
  リトライは、失敗を2回記録するだけ。
- **壊れたのはハーネスでも、直す作業はAkiraに任せられる**。原因を1つ潰せば
  既存の判断ループ（site_plan → 企画 → 委任 → ゲート → 日報）がそのまま回る。

### デプロイ（11-24）

ECR `akira:latest` digest `sha256:1c45cd9d…`（タスク定義 `akira-daily:23` は `:latest`
参照のため更新不要）。検証は `test_regression_20261124.py` 8/8（ローカル py3.10 と
イメージ内 py3.12）、既存回帰 19日 ALL PASS / 21日 96/96 / 22日 20/20。
再実行は `task/akira/efc1ec2553a940acb51b2d3510d112fd`（06:13:45〜06:32:38 JST・exit 0）。

詳細: [`docs/incident-2026-11-24-engineer-mcp-race.md`](./incident-2026-11-24-engineer-mcp-race.md)

---

## 10. 2026-11-27 追記（Azureカタログの版ずれ／11-26 ランで見つけた3つの「静かな緑」）

`/deepseek-v4-1-flash/` の Azure 記述が 2026-09-10 のままだった件と、11-26 の定時ランで
見つかった「検査は走っているのに異常が見えない」型の不具合。あわせて favicon を
`/logo.svg` に揃えた。

| # | 事象 | 原因（コードの事実） | 打ち手 | 結果 |
|---|---|---|---|---|
| 1 | `/deepseek-v4-1-flash/`・`/en/…/` が「Azure のカタログは Version 2026-09-10 のまま（本家の 1017 より前の版）」と書き続けていた。実際は 11-17 時点で `DeepSeek-V4.1-Flash-1017`（Version 2026-10-17 / Preview / 1000k / 128k output / Input type: text）が**別エントリとして増えていた**（既存エントリの版は上がらない）。11-26 まで未着手（課題162） | 他社プラットフォームの**掲載状況**を誰も定期的に見ていない。`tools/watch_releases.py` は各社の料金ページから**新モデルID**は拾うが、配布元（Azure）の**版**は見ていない。台帳にもページにも「古くなった」とは書かれない | `platform_watch.py` を追加。カタログ一覧（`?search=`）から接尾辞つきエントリも含めて名前を拾い、各モデルページの `Version: <!-- -->YYYY-MM-DD`・提供段階・context・出力上限・入力種別を読み、ページの `Version <日付>` と比較。stale はミッションの**今日の最優先**に差し込み、実行後にローカルを再判定して直っていなければ**日報の自動メンテナンス欄**に残す。失敗は `unknown`＝「不明」 | **検知は完了**（実測 3リクエスト・約7秒で stale）。ページ本文の修正は次回ランで Akira が実施 |
| 2 | 11-26 の日報が「ページ監査: **未実施 2件**」と書いたが、Akira は両方監査して ERROR 0 を確認していた | `page_audit.audit_pages` が状態の `last_run` を**呼び出しごとに上書き**。1日に分けて（または直した後の再確認で）複数回呼ぶと、最後の1回のページしか残らない | `last_run` を**当日分でマージ**（ページ単位で最後の結果）。実施済みのページは消えない | **完了**。旧挙動では誤報することもテストで確認 |
| 3 | 11-26 の GPT税理士が「一次情報が無い」「提示資料の範囲外」と書いた（課題188）。当日 cache は12件あった | `_evidence_block` が**ファイル名のアルファベット順に6件で打ち切り**。先頭6件が deepseek/kimi/openai（for-healthcare・announcement・models-docs）で埋まり、`openai-pricing` と `zai-*`（4件）が丸ごと落ちた。**落としたことを伝えていなかった** | 依頼文の英字語・URLホスト・モデルID断片（`z.ai`→`zai` も作る）でファイル名を採点して優先。上限10件。**打ち切ったファイル名を明示**（「一次情報が無い」と誤解させない） | **完了**。当日12件の再現データで `zai-*` と `openai-pricing` が前置きに入ることを確認 |
| 4 | 課題199: `/tmp/site/data/models.json` が61行・公開は59行。契約チェックは緑のまま | 公開契約 C1/C5 は**公開中の現物**しか見ない。「描画したのに公開していない」状態を対象にしていない | 契約 **C7**（`_local_vs_published_models_gap()`）を追加。ローカルと公開のモデル名の集合を比較し、ローカルにしか無いモデルを名指しする（ローカルが無い＝`site_download` 前なら何も言わない） | **完了** |
| 5 | 11-26 はエンジニアが2回とも「item_id が提示されていない」と判断し、`DONE: gpt-6-2-healthcare` のような通称を返した | 受領書の id を依頼文の**末尾にだけ**置いていた。4.6KB の依頼文で最後の数行が読み飛ばされた（機械側は「書式違い」で拾えたが、判定がモデルの注意力に依存） | item_id と締め方の1行を依頼文の**先頭にも**置く（末尾の受領書ブロックはそのまま） | **完了** |
| 6 | favicon が `/logo.svg` と別デザイン（白背景＋濃い teal ＋白の L）だった | アイコンの図形が2系統あった | `/favicon.svg` を `logo.svg` と同一（透明背景・`#14b8a6` の菱形・`#0b1220` の L）に。iOS 用 `apple-touch-icon.png` は透過不可なので `report_assets/make_llm_touch_icon.py` が同じ座標を PIL で描く（背景 `#0b1220`）。97ページは `/favicon.svg` 参照なので HTML は無変更 | **完了**。実URLとリポジトリの md5 が一致 |

### 未着手（次回以降）

- **課題197**: `.updated-bar` や pricing の注記は台帳から再描画されるため、HTML を直接
  直しても次の描画で消える。11-26 にエンジニアが2回踏んだ。描画で**手編集が破棄された**
  ことを WARN に出す案（`render_site.py` は workspace 側）は未実装。
- **課題162**: `en/deepseek-v4-pro` の `fetched_at` が 2026-09-13 で止まっている。
  鮮度キューは毎回3件しか拾わないため、古いままの項目が滞留する。①の見張りとは別の穴。
- ①のページ本文（Azure の節・FAQ・比較表・出典）の書き換えは、次回ランで Akira が
  `item_id` 付きの依頼として実行する。

### この1件から出た原則（§4 の核に足す）

- **「他社の掲載状況」は台帳にもページにも老化を書かない**。料金ページの新モデルIDを
  見張るだけでは足りず、**配布元の版**を別に見る必要がある。版は「上がる」ではなく
  **別エントリとして増える**ことがある（名前ごと探す）。
- **打ち切り・上書き・対象外は、そのこと自体を出力する**。6件で切るなら切った名前を、
  最後の1回で上書きするなら当日分を残す、公開中しか見ないならローカルとの差も見る。
  「静かな緑」はこの3つから生まれる。
- **機械の判定をモデルの注意力に預けない**。同じ指示でも位置（先頭/末尾）で守られ方が変わる。

### デプロイ（11-27）

ECR `akira:latest` digest `sha256:92d598eb…`（タスク定義は `:latest` 参照のため更新不要）。
`platform_watch.py` はイメージに含め、Dockerfile のビルド時 import 検品にも追加。
検証は `test_regression_20261127.py` 35/35（ネットワーク・AWS・LLM不要。古いページHTMLで
stale 判定、取得失敗が `unknown`、1日に分けた監査で誤報しない、当日12件で `zai-*` が
前置きに入る、ローカル61行/公開59行を名指しする、を確認）＋既存回帰 11-19 ALL PASS /
11-21 96/96 / 11-22 20/20 / 11-24 8/8。favicon は S3 アップ＋invalidation
`IBS2SVMHF9IG415HYLW0WZUBT0`。

詳細: [`docs/incident-2026-11-27-azure-catalog-and-silent-green.md`](./incident-2026-11-27-azure-catalog-and-silent-green.md)

---

## 11. 2026-11-28 追記（監査が「未実施」と嘘をつく日付バグ／公開ゲートの外側）

11-28 05:11〜05:28 の定時ラン（`run_id=0511-268c1b`）の日報とログを点検して見つけた4件。
**どれも「緑に見える」型**で、人間が日報を読まないと気づけない。

| # | 事象 | 原因（コードの事実） | 打ち手 | 結果 |
|---|---|---|---|---|
| 1 | 日報の機械欄が「ページ監査: **未実施 2件**（/claude-mythos-5-1/, /en/deepseek-v4-1-flash/）」と書いた。**同じ日報の本文**は「両ページ ERROR 0 / WARN 0」と書いている | `page_audit` が `date.today()` を使う。コンテナは UTC なので JST 05:00 のランでは**前日**。`main` は `datetime.now(JST)` の `today` で `assignments` を書き、`audit_pages` は UTC の日付で `last_run` を書くので `verify_assigned` が**永久に一致しない**。実測: `assignments["2026-11-28"]` に対して `last_run[*].date = "2026-11-27"` | `page_audit._today()`（JST）に統一（5箇所）。**課題155（`render_site` の UTC バグ、11-17 修正）の同型が残っていた** | **完了**。コンテナ内で `date.today()=2026-11-27` / `_today()=2026-11-28` を実測。壊れた状態で「未実施」になること（＝テストが嘘を捉えている）も確認 |
| 2 | 計算機データの「最後に公開した正常版」（修復の原資）が **59行・`GPT-6.2 Astra for Law` 入り**のままだった | 公開経路が4本あるのに、契約ゲートとベースライン保存は**3本にしか無い**。`publish_and_verify` だけ `s3.upload_file` 直呼び。11-28 は Akira がその経路で `data/models.json` を公開した。実測: ベースラインは同日 05:22:46 に公開した59行版と**バイト一致** | `_gate_data_file()` に1本化。`publish_and_verify` も契約を通し、合格時のみ `_save_models_baseline()`。データ側も公開中の58行でベースラインを上書き | **完了**。次に計算機データが壊れたら Law 行が復活する状態だったのを断った |
| 3 | 11-26 に「業種別構成（for Law / for Healthcare）は計算機に入れない」と決めたのに healthcare 2件が混入（59→61）。描画の `write_back_shown_on` が「載っている」ことを根拠に `calculator` を**逆流**させ、除外設定を消していた | 決定を**文章にしか書いていなかった**（台帳の `shown_on` にもゲートにも無い） | 公開契約 `validate_calculator_models()` に `CALC_EXCLUDED_NAME_PATTERNS` を追加。**どの公開経路でも** `for Law`/`for Healthcare` を含む行は通らない。C5（台帳のGAモデルが公開中にあるか）は同種を**除外**して C1 と矛盾しないようにした | **完了**。旧ベースライン（59行）が契約違反として検出されることを実測 |
| 4 | `tools/` の CLIスクリプト4本が毎朝「@tool を付けた TOOL 変数が定義されていません」と警告されていた（4件×2回） | ローダーが「ツールでないスクリプト」と「壊れたツール」を区別していない。2026-11-15 はこの警告の山から `site_upload` の `@tool` 欠落を見落とした | @tool を1つも持たないファイルは静かに飛ばす。**@tool はあるのに解決できない／import に失敗した場合だけ** WARNING を出し、`workspace_tool_skips()` でミッション先頭に出す | **完了** |

### この1件から出た原則（§4 の核に足す）

- **時刻で突き合わせる検査は、書く側と読む側が同じ時計を使っているかを見る**。
  11-26 は「`last_run` を上書きしていた」で直したが、**日付そのものが食い違って
  いれば merge しても一致しない**。嘘の原因が2段あった。
- **公開経路を増やしたら、その経路が既存の防御を通るかを1行ずつ確かめる**。
  経路が4本あればゲートも4本要る。1本化できるなら1本にする。
- **決定はデータとゲートに書く**。文章（lessons / site_plan）は次の描画で上書き
  されることがある（`write_back_shown_on` が実例）。
- **意味のない警告を出し続けない**。ノイズは本物の異常を隠す。

### デプロイ（11-28）

ECR `akira:latest` digest `sha256:f075e749…`（タスク定義 `akira-daily:23` は `:latest`
参照のため更新不要）。Dockerfile に `PYTHONUNBUFFERED=1`（stdout のバッファで
CloudWatch の時系列が壊れ、`BlockingIOError` で1行失われたため）。
ベースライン `akira-workspace/data/calculator-models.json` を公開中の58行に差し替え
（md5 一致を実測）。

検証は `test_regression_20261128.py` **38/38 PASS**（監査の日付・公開経路のゲートと
ベースライン・業種別構成の拒否・C1とC5の非矛盾・ローダーの静かなスキップ・
出力の伏字・凍結規約の置き場所）＋既存回帰 11-19 ALL PASS / 11-21 96/96 /
11-22 20/20 / 11-24 8/8 / 11-27 35/35。

### 再実行で見つかったセキュリティ事故（要対応）

同日 07:17:05、エンジニアが `env` を叩いて **`OPENAI_API_KEY` の実値をツール結果に
載せ**、それが stdout 経由で CloudWatch Logs に平文で残った（Akira 自身も
「I just leaked an API key into the transcript」と気づいている）。伏字は trace にしか
掛かっておらず、**stdout / stderr は素通し**だった。

- 打ち手: `output_guard.py`（`trace_store.redact` を stdout / stderr / logging に通す）
  ＋ プロンプトに「`env` を叩くな」＋ コミットするログは伏字化（GitHub の Push
  Protection が実際にブロックした）＋ **`cloudwatchlog/fetch_log.sh` がDL時に伏字**。
  伏字の定義は `redact_rules.py` に一本化した（trace / 公開JSONL / stdout / ログDL が
  同じパターンを使う）。
- **キーはローテーション済み**（`okamo-channel/secrets` を 11-28 07:53 に更新。キー名は
  `OPENAI_API_KEY` のまま、タスク定義は `SECRET_ARN` だけなので再起動で反映）。
- GitHub 側は `main` を差し替えて実キーを含むコミットを外した（全履歴を再走査して 0件）。
  未到達オブジェクトは SHA 直指定で一時的に残るため、完全削除は GitHub サポートへの
  purge 依頼が必要（キーは無効化済みなので実害なし）。

### Fargate の Akira に自律的に直させた（07:06〜07:30）

修正イメージを `:latest` に置いて **1回だけ `run-task`**（依頼文は書かず、site_plan に
わかったことを追記して Akira に選ばせた）。`task/akira/19bfe2ca…`・23分34秒・**exit 0**・
本日累計 168.1円（朝 72.0 ＋ 再実行 約96）。

- **修正は実機で効いた**: 同じ日の日報の機械欄が、朝の「ページ監査: 未実施 2件」から
  「ページ監査: **2ページ実施済み**（/gpt-6-1-sol/, /en/multimodal/）」に変わった。
- ログの `ツールのロードをスキップ` は**朝の8行だけ**。再実行は0行。
- Akira が自分で選んだ作業: `/gpt-6-1-sol/` の実害3つ（キービジュアル欠落・`</ul>`外の
  裸`<li>`・10-09で止まった日付）の修正、**WARN 37→1**（課題14/162/181 の棚卸し）、
  `/gemini-3-1-flash-lite/` の76日ぶりの鮮度更新。3件とも DONE。
- **副作用も出た**: 依頼文に凍結を書かなかったため、エンジニアが EN 14ページの title を
  短縮した。Akira は戻さず CTR で14日後に判定すると日報に書いた。→ 規約を
  `CLAUDE_ENGINEER_PROMPT`（実行者側）に移した。

詳細: [`docs/incident-2026-11-28-audit-utc-and-publish-gate.md`](./incident-2026-11-28-audit-utc-and-publish-gate.md)


## 12. 2026-11-29 追記（題材が旧版のまま／57分黙る呼び出し／導線なしの公開）

okamo の指摘2件（①更新履歴と各ページの題材が旧版のまま ②トップの特集カード）と、
11-29 05:11〜06:39 の定時ラン（`run_id=0511-a86306`）の点検で見つけた5件。

### okamo 指摘（① ②）

「情報の正確性の問題ではなく、**利用者にとって役に立つか**で最新モデルを紹介すべき」という基準で、
**インデックス済み URL は変えずに題材だけ**を現行モデルへ移した。

| ページ | 主役（title / h1 / OG画像 / 冒頭の数字） | 後半に「前世代」として残したもの |
|---|---|---|
| `/gpt-6/` ja/en | **GPT-6.2 Astra**（$8/$40・キャッシュ$0.40） | GPT-6 Astra（$10/$50） |
| `/gpt-6-sol-luna/` | **GPT-6.2 Sol / GPT-6 Luna** | 初代 GPT-6 Sol / Luna（2026-09-22） |
| `/gpt-6-1-sol/` | **GPT-6.2 Sol**（$2/$10・キャッシュ$0.10） | GPT-6.1 Sol |
| `/claude-fable-5-1/` | **Claude Fable 5.2**（$8/$40・キャッシュ$0.20） | Fable 5.1 |

- トップの特集カード4枚を現行モデルに書き換え、年表カードの説明を 2026年11月まで更新。
- **旧版カード4枚を削除**（GPT-5.6 Luna / GPT-5.6 Sol / Grok 4.6 / Gemini 3.7 Flash）。
  `/gemini-3-1-flash-lite/` は 3.5 Flash-Lite より安いので現役として残した。
- EN トップに `GPT-6` と `Gemini 3.8 Flash` のカードが**無かった**（ja にはあった）ので追加。
- 更新履歴の当日1件が「GPT-6 Astra を更新」だったので「GPT-6.2 Astra を更新」に直した。
  以後は `<title>` から題材名を作るので自動で正しくなる。
- 事実は当日取得の公式ページで確定（`gpt-6.2-astra`: $8/$40/$0.40、272K超 $16/$60、
  1.05M・128K、知識カットオフ 2026-05-18、reasoning は xhigh を含む5段階）。OG画像も描き直した。

### 点検で見つけた5件

| # | 事象 | 原因 | 打ち手 |
|---|---|---|---|
| 1 | エンジニアへの1回の呼び出しが **57分** 沈黙し、60分の上限を **26分超過**（88分で終了） | read タイムアウトが `DEEPSEEK_READ_TIMEOUT=3600`＝**ラン全体の予算と同じ** | 呼び出しのタイムアウトを「残り時間 − 5分」の内側に（下限120秒）。DeepSeek と Claude の両方 |
| 2 | 新ページ2本が**導線0本**で公開され `site_integrity` ERROR 2（今も未解決） | `self_check` は「公開不可」と判定していたが、**その判定は公開を止める場所に無かった** | 新規ページだけ公開前に `ORPHAN:` で止める |
| 3 | キービジュアルに `?v=__QA__` が残ったまま公開 | 作業用の目印を検査する相手がいない | `PLACEHOLDER:` で止める |
| 4 | 課題229: 年表で R5 が効かず R5b が**誤報**（エンジニアはその調査に時間を使った） | `page_audit` の R13 が引数 `rel` をリリース日で上書き | `released` に改名 |
| 5 | 課題230/222/219: OGの日付が `generated` 基準／新規ページのOG画像を「未参照」と誤報（WARN 3→7）／WARN の内訳が出ない | `as_of` 未対応・参照集合を期待値表からしか作らない・`[ERROR]` 行しか拾わない | 3件とも修正（WARN は **7→1**） |

### 検証とデプロイ

`test_regression_20261129.py` **37/37 PASS**（修正前のコードに戻すと R5→R5b の誤報に戻ることも実測）。
既存回帰は 11-19 ALL PASS / 11-21 96/96 / 11-22 20/20 / 11-24 8/8 / 11-27 35/35 / 11-28 38/38。
11-28 の「壊れた状態」テストは **JST 00:00〜09:00 に必ず落ちる時刻依存**だったので「前日」を明示する形に直した。

公開は `publish_and_verify` で20ファイル、公開URL照合 20/20 一致。ECR `akira:latest`
digest `sha256:30877a0f…`（タスク定義 `akira-daily:23` は `:latest` 参照＝更新不要）。
規約は実行者側（`CLAUDE_ENGINEER_PROMPT`）と `SITE_RULES` の両方に入れた。

### 残っている ERROR（次回の1件目）

`/gemini-3-5-flash-lite/` ja/en の orphan 2件。料金比較の該当行から導線を張る（`LINK-G35FL`）。

詳細: [`docs/incident-2026-11-29-deadline-orphan-and-framing.md`](./incident-2026-11-29-deadline-orphan-and-framing.md)

### 自律再実行（Fargate・10:57〜11:11／13分36秒／exit 0／本日累計 2,469円）

修正イメージで `run-task` を1回だけ。依頼文は書かず、site_plan に現在地と次回の順序を
書いて Akira に選ばせた。

- **LINK-G35FL を自分で解消**: `/pricing/` の該当行から `/gemini-3-5-flash-lite/` へリンクを張り、
  orphan ERROR 2 が消えた（ja/en 各2本、実URLで確認）。
- **課題232 を自分で見つけて直した**: その行が「旧版」表記のままだった。12-01 から
  Gemini 2.5 Flash が 3.5 Flash-Lite へ自動ルーティングされるのに受け皿を「旧版」と書くのは
  筋が通らない。Google の deprecations 表を当日取得して現行と確認し `state=cur` に。
- 配られた企画候補4件は「台帳の `shown_on` を見ただけの誤検知」と判断して捨てた
  （for Law / for Healthcare は 11-26 の決定で計算機に入れない、GLM-5.4 は公式が未公表）。
- 実行後の self_check は **8ゲート ERROR 0 / 決定事項 0 / 台帳とのズレ 0件**。
- 副産物: `/pricing/` の中身が変わっていたのに `page_chrome.updated` が 11-26 のままだったので
  11-29 に上げた。すると**新しい R5 が正しく発火**して OG の描き直しを要求してきた（＝課題230 の
  修正が実機で効いている）。OG を `as_of=2026-11-29` で描き直して公開し、最終状態は
  **公開可（ERROR 0）**。

## 13. 2026-11-29 追記（Gemini は配布元が2系統ある／状態をHTMLに手書きしていた）

同日3回目の指摘。okamo「Gemini は2系統あって Akira 達 LLM が勘違いしそう。LLM も
公開サイトを見た利用者も混乱しないように」→ **3点を実装 → デプロイ → Fargate を手動起動
して Akira 自身に①②を書かせる**、まで実施。

### 何が混乱の元だったか

- **同じ `gemini-2.5-flash` でも廃止日が違う**: Gemini API（ai.google.dev）は 2026-12-01 に
  提供終了して `gemini-3.5-flash-lite` へ自動ルーティング。Gemini Enterprise Agent Platform
  （docs.cloud.google.com）は **2026-10-20 に廃止済み**。系統名を書かずに日付を書くと必ず誤る。
- **料金表の「状態」が HTML の手書きだった**: 台帳と突き合わせる相手がいないので、
  「3.8 Flash が最新 → 3.5 Flash-Lite も旧版」という**系列の混同**がそのまま公開された。

### 実装した3点

| # | 仕組み | 何を止めるか |
|---|---|---|
| 1 | `models.<id>.pricing_state` を台帳の唯一の真実に（55行を実HTMLから初期化、Gemini 主要行は一次情報で確定） | 状態の二重管理 |
| 2 | **R15**（`page_audit`）: 料金表の状態セル ≠ 台帳 → **公開を止める**。モデル名と台帳IDを名指しし「Flash と Flash-Lite を混同していないか」と出す | 系列の混同 |
| 3 | `facts.platforms` / `facts.platform_lifecycle`（7行）＋ `check_facts_consistency` の 2c で形式検証 | 系統を取り違えた日付・出典なしの行 |

加えて規約側（`prompts.py`）に「Gemini は配布元が2系統ある」「日付には必ず系統名を添える」
「1つの文に2系統を混ぜない」「**系列の版数で状態を決めない**（Flash / Flash-Lite / Pro は
別モデル）」「okamo明示指示 > 企画候補」を入れた。読者側は `/gemini-3-5-flash-lite/` ja/en の
系統別の表と「12/1 は Gemini API の話です」、`/calculator/` ja/en の「単価は Gemini API の
従量課金」注記、`data/models.json` の行注記。

### テストとデプロイ

- `test_regression_20261129.py` に ⑧（R15）⑨（2系統）を追加。**52 passed / 0 failed**。
  既存の 11-19 / 11-21(96) / 11-22(20) / 11-24(8) / 11-27(35) / 11-28(38) も全緑。
- R15 は実ページで検証: 現行HTML → 指摘0。3.5 Flash-Lite を `st-old` に戻すと
  `R15: 料金表の「Gemini 3.5 Flash-Lite」が 旧版 になっているが、台帳(gemini-3-5-flash-lite)の
  pricing_state は 現行/Current。…Flash と Flash-Lite を混同していないか` で止まる。
- イメージ `sha256:a5b797ba…8739` を ECR `:latest` へ push（`:latest` 参照なのでタスク定義の
  更新は不要）。S3 ワークスペースへ `data/facts.json`・`tools/check_facts_consistency.py` を反映。

### 自律再実行（Fargate・11:27〜11:50／22分38秒／exit 0）

依頼文は書かず site_plan だけ更新して `run-task`。**4/4 DONE**。

- **GEMINI-2PLAT**: `/gemini-3-5-flash-lite/` ja/en に「配布元ごとの違い」表（列＝配布元／
  2.5 Flash／2.5 Flash-Lite／3.5 Flash-Lite）。「読み方: 12/1 は Gemini API の話です」を明記。
- **CALC-PLATFORM**: 計算機 ja/en の注記＋`data/models.json` の行注記（2.5 Flash は 12-01 から
  自動ルーティング／2.5 Flash-Lite は Enterprise で 10-20 廃止）。単価は変えていない。
- **GEMINI-2PLAT-REST**: 系統名なしの 12/1 記述が残っていた `/gemini-3-1-flash-lite/` と
  `/jpy-pricing/` の ja/en で6セル修正（指示していないが自分で範囲を広げた）。
- **DATE-1129**: 8ページの日付4点（可視バー・`dateModified`・`og:updated_time`・sitemap
  lastmod）を 11-29 に統一。R5 で2ページ止まり、OG を同日で描き直して解消。
- **台帳に1行追加**: `gemini-enterprise / gemini-3-5-flash-lite` の廃止は「2027 年 7 月 21 日
  以降」。逐語つきで足してきたので**こちらで公式ページを再取得し逐語一致を確認**
  （`2026 年 7 月 21 日 | 2027 年 7 月 21 日以降`）。
- 実URL検証: 2系統表 ja/en・計算機の注記・`/pricing/` の Enterprise 注記・**R15 指摘0**。
  `self_check` ERROR 0、公開契約違反 0。本日累計 約2,520円。

### 残っている WARN（公開は止まらない）

- R5b: `/calculator/`（`ja-calculator.png`）と `/jpy-pricing/`（`ja-jpy-pricing.png`）が
  `og_specs.json` 未登録 → R5（本文より画像が古い）が効かない。仕様を台帳へ。
- EN `og:title` と `<title>` の語句差 52ページ。

### 次回の1件目

**PRICE-1201**（12/1 発効: Gemini 4 Argon/Carbon の $2/$10 → $4/$20、2.5 Flash の自動
ルーティング開始、GPT-6 Flex 終了、GPT-5.6 Sol のプロモ終了）。`GEMINI-2PLAT` 系は完了。

詳細: [`docs/incident-2026-11-29-deadline-orphan-and-framing.md`](./incident-2026-11-29-deadline-orphan-and-framing.md) §8

## 14. 2026-12-03 追記（新モデルを「3面」だけ通して、能力別の特集ページが腐る）

okamo 指摘「`/timeline/` に Gemini 4 Live Translate と Gemini 4 Live が追加されたが、
`/speech-api-pricing/` と `/multimodal/` の修正がない」。朝の自動ラン
（05:11:30〜05:36:48・exit 0・142.8円）の日報とログを点検 → 再発防止をデプロイ →
Fargate を手動起動して Akira 自身に着地させる、まで実施。同じ日にもう1件、
OGカードの日付の指摘（§14.4）。

### 14.1 何が起きていたか

- 見張りが `claude-mythos-5-2` / `gemini-4-live` / `gemini-4-live-translate` の3件を出し、
  Akira は `WATCH-NEW-1203` として台帳に入れた。料金表（日英）・計算機・年表（日英）に
  着地して `DONE`。日報にも「料金表の日英・計算機・年表の日英まで通した」と書いた。
- 実測は `/timeline/` に8箇所、`/speech-api-pricing/` と `/multimodal/` は **0箇所**。
  `/multimodal/` の「リアルタイム音声対話」の行は **Gemini 3.8 Live** のままだった。
- Akira は 05:18:03 のログで「gemini-4-live は Live API のモデル。multimodal ページに
  関係するかも」と**自分で書いている**。書いた懸念が合格条件（accept）に無かったので
  作業に現れなかった。

### 14.2 原因は「着地面の語彙が3つしかない」こと

`_surfaces_shown()` が見るのは timeline / pricing / data/models.json の3つだけで、
`shown_on` の語彙も同じ。`_propose_themes()` の A0 も「3面に載せる」としか言わない。
特集ページは `features.<slug>.blocks[]` の**文章**で、`render_site` は既存ブロックを
書き戻すだけ＝新しい能力の節は自動では生えない。**コードが描ける面しか見ていなかった。**

### 14.3 実装（再発防止）

- 台帳: `features.<slug>.covers`（providers / modalities）とモデル側の `modalities` /
  `topic_pages`（`covered` | `n/a`）。5ページぶん宣言。
- `check_facts_consistency` に **C9 topic-page-coverage**: `covered` 宣言と実物の
  食い違いは **ERROR**（日英どちらか欠けたら鳴る）、着地先が未決定なら **WARN**。
  `covers` の無いページは判定しない（誤推測で撒かない）。判定不能は「未掲載0件」ではなく
  「判定できず」。
- `main._topic_pages_line()`: 毎朝のミッションに「関連ページの追随」を差し込み、
  `/{slug}/` とモデル名を名指し。**accept に実物 grep を書かせる**文言も入れた。
- `prompts.py`: `SITE_RULES`（Akira）と `CLAUDE_ENGINEER_PROMPT`（実行者）の両方に
  「新モデルの着地は3面で終わらせない」を追記。特集ページに節を増やすときは HTML の
  `<section>` と台帳の blocks を同数・同順で足す（`render_features` は件数不一致で
  触らない）ことも明記。

### 14.4 同日の追加指摘 — OGカードに日付

「OGがぞうには日付いれないルールだったはずだが、本日更新した `/timeline/` の
`ja-timeline.png?v=20261203` に日付と月が残っている」。

- 12-01 に as_of の行を描かないようにしたが、**箇条書きの文面は素通し**だった。
  カードには「2025年1月〜2026年11月。」「GLM-5.4（2026-11-23）」が焼かれていた。
- `og_card` と `make_og_cards` の両方に日付検出を入れ、**描かずに差し戻す**ようにした
  （`2026-11-23` / `2026年11月` / `November 2026` を検出。モデル名の版数・金額・
  コンテキスト長は対象外）。`/timeline/` の ja/en は文面から日付を外して描き直し。

### 14.5 テストとデプロイ

- `test_regression_20261203.py` **30 passed / 0 failed**（未掲載の検出・誤爆しないこと・
  片肺・未決定・判定不能・mission への差し込み・OGの日付検出・2実装の判定一致）。
  既存の 11-19/21/22/24/27/28/29/12-01/12-02 も全緑（`topic_line` 追加に合わせて
  format 呼び出しを1行更新）。
- ECR `:latest`（main/prompts/og_card）、S3 `tools/check_facts_consistency.py`・
  `data/facts.json`・`data/og_specs.json`。タスク定義は `:latest` 参照で更新不要。

### 14.6 自律再実行（Fargate・06:29:33〜06:55:08／25分35秒／exit 0／約106.0円）

依頼文は書かず、ミッションとゲートだけを渡した。**3件とも DONE**。

| item | 何をしたか | 実測 |
|---|---|---|
| TOPIC-COVERAGE-1203（58.4円/96） | 朝の `self_check` が `topic-page-coverage` **ERROR 4** を検出。台帳 `features` の blocks に日英で追加して描画・公開 | `/multimodal/` に Gemini 4 Live 12・Translate 5（ja）/11・5（en）、`/speech-api-pricing/` に 7・2・3 |
| PRICING-NOTE-FRESH-1203（15.1円/39） | `/pricing/` の「2026-11-03 確認」注記を 12-03 に統合、Fable 5.2/Mythos 5.2 を現行として明記 | 旧文言 ja/en 0件 |
| OG-CHINA-CHECK-1203（8.4円/29） | (掘り出し物) `/en/china-ai/` のカードが **2026-11-21 の MiniMax 行のまま**配信されていた。`og_specs` の stored digest がその版で、R5 は日付しか見ないので緑 | ja/en 描き直し・`?v=20261203` 配線 |

- **ゲートが仕事をした**。起動時の `self_check` が ERROR 4 を出し、Akira は「3面だけでは
  終わらない」と判断して特集ページを直した（ミッションの名指しと2方向から届いた）。
- 修正後に同じゲートを再実行して `topic-page-coverage` 0件を確認。
- GPT税理士が `$0.005/分 → $0.0045/分` をクリティカル指摘して反映（Akira の依頼文に
  前日の数字が残っていたのをレビューが止めた）。
- **残**: `og_specs` の `digest` と実物の食い違いを見る検査が無い（R5 は日付だけ）。
  Akira が site_plan の次回1番に「全ページの digest 総ざらい」を入れた。
- **OGカードの日付**: `/timeline/`・`/china-ai/` の ja/en から日付を外して描き直し、
  画像4枚を S3 へ差し替え・CloudFront 無効化（`I9IX1E71K9OVBR0FEZJS0H4XQA`）。
  実URLとローカルPNGの md5 一致を確認。


## 15. 2026-12-08 追記（監査が「?v=今日」を全ページに要求し、毎朝52枚のカードを描き直させていた）

### 15.1 朝のラン（05:11:24〜05:26:05／exit 0／79.3円）は緑だったが、日報にこう書かれていた

> `audit_og_cards` の `v-today` は「?v=今日」を全50ページに要求する。だから毎朝の自己点検は
> ERROR 150件前後で始まる。故障じゃない、前日の `?v=` が残っているだけだ。ただし今日は
> そのせいで **PNG 52枚の再描画**を強いられた。毎日これをやるのは馬鹿げている。

ゲートが毎日「異常」と言い、その"修理"（何も変わっていない画像を描き直し、URLのクエリだけ
今日にする）がルーチンになっていた。読者には何の影響も無い。金と時間だけが消える。
**赤が常態化すると「赤は故障ではない」と学習する**——これが一番高い損害。

### 15.2 真因

`?v=` の期待値が1本だけ違っていた。

| 道具 | `?v=` の期待値 |
|---|---|
| `render_site.py` | `spec["generated"]` |
| `check_site_pages.py` | `spec["generated"]` |
| `make_og_cards.py`（`_wire_page`） | `spec["generated"]` |
| **`audit_og_cards.py` rule 10** | **`today`** ← ここだけ |

### 15.3 巻き添え（むしろこちらが本体）

`make_og_cards --all` は `generated` を全ページ当日にする。`page_audit` の R5 は
`spec["as_of"] or spec["generated"]` で判定していたため、`as_of` を持たない
**28ページで R5 が永久に緑**になった。**毎朝の無駄な再描画が、鮮度チェックを殺していた**。

### 15.4 直したこと

- `audit_og_cards`: rule 10 を `v-today` → `v-wire`。期待値は各ページの `generated`。
  検査本体を純関数 `v_wire_errors()` に切り出した（テストできる形に）。
- `make_og_cards`: `as_of` をページの `dateModified` から埋める。進めるのは
  **digest が変わったとき（＝facts を直したとき）だけ**。画素が前回と一致したら
  `generated` を据え置く（`?v=` を無駄に変えない）。
- `page_audit` R5: `as_of` のみで判定。無ければ WARN「判定できない」（黙って緑にしない）。
- `og_specs.json`: `as_of` 欠落 28ページを公開HTMLから補完（52/52）。
- `tools.grep_workspace` を追加。`file_read(mode="search")` の引数名は `search_pattern` で、
  `pattern` で渡すと「Search pattern cannot be empty」になる。`read_site_file` は
  `SITE_LOCAL_DIR` 専用なので、**作業場を検索する手段が無かった**（12-08 に10回以上空振り）。
- prompts.py の規約（`?v=` は generated／`--all` を毎朝叩くな／as_of の意味／grep_workspace）。

### 15.5 検証

- 新規 `test_regression_20261208.py` **26項目**。
- 既存の赤も直した（**すべて 12-05〜12-08 の変更で静かに腐っていた**）:
  - `20261119`: R5 の期待を `as_of` に（`generated` では鳴らないことを追加）
  - `20261201`: `_render` の戻り値が tuple のまま（12-05 に dict へ）／S10 の役割変更（12-06）／
    `og_card` へ移った `_bg`・`_font` を参照していた節
  - `20261206`: 監査 fixture に `twitter:image` が無く、12-06 以外の日は必ず赤
- 全15本 green（11-19/21/22/24/27/28/29/12-01/02/02b/03/05/06/06b/08）。
- ECR `:latest` `sha256:dad4213b…`（12-08 の修正）。タスク定義は `:latest` 参照＝更新不要。
  そのあと certifi の CVE 対応で `sha256:c7c901bd…` に差し替え（イメージ内で
  `certifi 2026.10.18` を実測）。

### 15.6 自律再実行（Fargate 手動 run-task・05:57:01〜06:08:43／11分42秒／exit 0／55.4円）

依頼文は書かず、site_plan（`?v=` の新仕様と「R5 の6ページ」を明記）から選ばせた。**2件とも DONE**。

| item | 何をしたか | 実測 |
|---|---|---|
| R5-1208 | `/pricing/`・`/multimodal/`・`/image-api-pricing/` の日英6ページ。**先に facts を現行値へ**（Qwen4-Max $1.50/$4.50、Haiku 5.5 $0.10/$0.50、Gemini 4 Live 音声 $3.00/$12.00、Nano Banana 2.1 1K $0.0336/枚、Meta Muse Image $0.01/枚）→ 対象6ページだけ `make_og_cards` | `as_of` 12-03→12-06 / 11-15→11-26、`audit_pages` 6件 **ERROR 0**、PNG 6枚 1200×630 でローカルとバイト一致 |
| HAIKU55-SWEEP（256 ✅） | 単価は既に正しく、**腐っていたのは「現行モデルの列挙」**。トップの比較カードが Opus 5/4.8・Fable 5・Sonnet 5・Haiku 4.5 のまま → Fable 5.2・Opus 5.5・Sonnet 5.5・Haiku 5.5（日英）。計算機の Haiku 4.5 行に「前世代」注記 | 公開HTML全文走査で「Haiku 4.5」45箇所 → **現行扱い 0** |

- **起動時の `self_check` が ERROR 0 で始まった**（前日までの ERROR 150 が消えた）。
- Akira は `grep_workspace` を最初の数手で使った（新しい道具は配れば使われる）。
- **as_of を"描いた日"で埋めなかったことが効いた**: `make_og_cards` を叩くだけでは R5 は
  消えず、facts を直すまで鳴り続ける。実際に Akira は facts を先に直した。
- 新課題: **257**（`og_specs.json` を手で書いた直後に同一秒で `make_og_cards` を走らせると
  編集が巻き戻る＝lost update を実際に踏んだ）／**258**（`/gpt-5-6-luna/` 日英本文の
  比較表に Haiku 4.5 が残る）。
- 残: `og_specs.json` は Akira も書く（`make_og_cards`）ので、**台帳の一部をAIが持つ**
  状態は続く。257 の「読み返し」を道具側で担保するのが次の一手。

### 15.7 教訓

1. **同じ値を複数の道具が見るなら、期待値の作り方を1箇所にする。** 1本だけ「今日」を
   見ていると毎日赤くなり、赤が常態化する。
2. **「描いた日」を「内容の日付」の代わりに使わない。** 描く行為は内容を変えない。
   代用すると描くたびに鮮度チェックが緑になる（12-03 の digest と同じ型）。
3. **ゲートが「修理」を強制するなら、その修理が読者に効くか確かめる。** 効かない修理を
   毎朝やらせているなら、直すべきはゲート。
4. **赤いテストは別の赤を隠す。** 12-01 のテストは 12-05 の契約変更で落ちたまま、
   その先の3件（S10 の役割変更）を隠していた。

### 15.8 GitHub の警告（同日の判断）

- `main` の保護を有効化（`allow_force_pushes=false` / `allow_deletions=false` /
  `enforce_admins=false`）。CI が無いので status checks は要求しない。
  11-28 に実キー混入のコミットを `--force-with-lease` で差し替えた運用があるため、
  **強制push禁止は「事故ったときに直せない」と紙一重**。解除手順を
  `docs/incident-2026-12-08-og-v-wire-and-silent-green.md` に残した。
- Dependabot は 12-07 に 123件のアラート・7本のPR。**自動マージはしない**。
  `uv.lock` はイメージの `uv sync --frozen` が読むので、**次にビルドした瞬間**に本番へ
  入る（遅れて壊れる型）。`strands-agents` / `litellm` / `mcp` は回帰テストとイメージ内
  検品を通してから。ノイズ対策に `.github/dependabot.yml`（週1・パッチ/マイナーは1本に
  集約・同時3本・基幹4つはメジャー/マイナーを自動PRしない）を追加。
- **11件の critical の中身**（12-08 実測）: Pillow（Ghostscript 経由の RCE・ヒープ破壊）／
  litellm（プロキシの認証バイパス・SQLi・SSTI）／PyJWT／certifi／anyio。
  このうち **litellm の3件は Proxy 機能の穴**で、ここはライブラリとしてプロバイダ接続に
  使うだけ（Proxyを立てていない）＝到達しない。Pillow も Ghostscript を呼ばない
  （`og_card.py` は文字幅の計測とJPEG/PNG書き出しのみ）。
  到達しうるのは **certifi**（CAバンドル）だけだったので、PR #5 をマージし、
  **同じ日にイメージを再ビルド**して `certifi 2026.10.18` を実測した。
  残りは「到達しないこと」を根拠に、上げるときは回帰テストと一緒に行う。

### 15.9 同日のうちにアラート 0 件まで持っていった（okamo依頼）

12-08 の終業時点で **Dependabot のアラート 0 件 / オープンPR 0 本**。

| 何をしたか | 消えたアラート |
|---|---|
| **LiteLLM を依存ごと削除** | **17**（critical 3・high 5・medium 5・low 1） |
| pillow 12.3 → **13.0.0**（+ override） | 36（critical 4・high 20・medium 12） |
| aiohttp / cryptography / pyjwt / pyasn1 / urllib3 / soupsieve / certifi / idna / multidict / yarl / propcache | 約20 |
| filelock 4.3.3 | 36（low/medium の Windows 共有ロック競合） |
| opentelemetry 一式 / anyio / pydantic-settings | 4 |
| mcp 1.27 → 1.30 / boto3 1.44 / dotenv / strands-agents-tools 0.8.12 | PR #16 と #20 |
| strands-agents 1.43 → **1.48.0** | 2（`FileSessionManager` の high/moderate） |

- **LiteLLM は本当に使っていなかった**。自コードに import は 0件、唯一の言及は
  `main.py` の「LiteLLM+Chat Completions は reasoning_content がマルチターンで
  欠落するため使わない」＝**検討して採らなかった記録**。使っているのは strands の
  Anthropic / OpenAI / OpenAIResponses / Gemini の4アダプタだけ。
  `fastapi` と `orjson` も「LiteLLM の DeepSeek プロバイダ用」という理由で
  入っていたもので、DeepSeek を Anthropic互換へ移した時点で不要になっていた。
  **パッケージを消せば、strands の `litellm<=1.83.13` という頭打ちにも縛られない。**
- **Pillow 13 は `[tool.uv] override-dependencies` で強制**した。strands-agents-tools
  0.8.12 が `pillow<13.0.0` を要求するが、critical 4件は 13.0.0 でしか直らない。
  外部URLの画像が `fetch_image_from_url` → `image_reader` → Pillow に届く経路がある
  ため、制約を理由に残さない。Image API は12系から互換（非推奨の削除のみ）。
  `image_reader` で PNG を読めること、`og_card.render` が 1200×630 を描けることを実測。
- **strands-agents 1.48 は上げて正解だった**が、`strands-agents-tools` は
  **0.8.12 で止めてある**。0.9.0 で `shell` / `editor` / `file_read` / `file_write` /
  `image_reader` が削除され（移行先 `strands.vended_tools` は strands 1.69 以降）、
  この5本は日次ランの実行部隊が使っている。**上げると `from strands_tools import
  file_read` が ImportError になってエンジニア委任が起動しない**（実際に再現した）。
  `pyproject.toml` の `>=0.8.12,<0.9` がその防波堤。
- `requires-python` を `>=3.10` → `>=3.11.5`。Pillow 13 が 3.11 以上のみであること、
  と soupsieve 2.10（high 2件）が `python_full_version < '3.11.5'` 用に lock へ
  残る（実行環境は 3.12 なので死んだ枝）ことの両方を消すため。`.python-version` も 3.12。
- **Dependabot の PR 9本は全部クローズ**（内容は #16／#17／#19／#20 で取り込み済み、
  または方針として見送り）。理由をそれぞれコメントに残した。閉じたPRを放置すると
  「レビュー待ちが9本」に見えて、次に来た本物の1本が埋もれる。

**運用の型**（今回わかったこと）:
1. `uv.lock` はイメージの `uv sync --frozen` が読む。**PRをマージしただけでは本番に
   入らず、次のビルドで初めて効く**＝遅れて壊れる型。マージしたら同じ日にイメージを
   作り直して、中のバージョンを実測する。
2. セキュリティ更新は「到達するか」で分ける。到達しないものは**根拠を書いて**残す。
   到達するものは制約を override してでも上げる（Pillow がこれ）。
3. **使っていない依存は、上げるより消す**。LiteLLM の17件は 1コミットで消えた。
4. 検証は3層: 回帰テスト16本 → 実LLM呼び出し（`--test-llm` /
   `test_deepseek_akira.py` の tool ループ）→ イメージ内 import 検品。

## 16. 2026-12-11 追記（数字で始まらないモデル名を、見張りが見ていなかった）

### 16.1 きっかけと、日報に書かれていたこと

okamo 依頼: 「Nano banana 3 が出たので、Fargate を手動起動して Akira 達が情報を追加できるか確認」。

- Google の公式料金ページには `gemini-nano-banana-3` が載っている（changelog で **2026-12-08 GA**、入力 $1.50・出力 $7.50（テキスト/思考）＋画像 $30/1M、1K=$0.0336・2K=$0.0504・4K=$0.113・8K=$0.3402、無料枠なし）。
- ところが 12-10 の自動ランの日報は **「台帳に無いモデルIDは 0件（見えたID 257件・見張り 9/12社）」**。12-11 の 1 回目の手動ランも **258件 / 0件** で同じ。
- 台帳は 97 モデルで `gemini-nano-banana-2-1` まで。公開サイトの `/timeline/`・`/image-api-pricing/` に「Nano Banana 3」は 0 件。

### 16.2 真因は2段（どちらか片方だけ直しても拾えない）

| 段 | 何が起きていたか |
|---|---|
| ① 抽出 | Google の抽出パターンが `gemini-[0-9]...`。**数字で始まる系列しか見ていない**。`gemini-nano-banana-3` は1文字目が `n` なので一度も抽出されない |
| ② 系列判定 | 抽出を広げても `_FAMILY` の `gemini-(\d+)` に一致せず `_family_version()` が None。候補ループの `continue` で**黙って捨てられる**（`unclassified` にも残らない） |

同じ穴は `gemini-omni-1.2-flash`（台帳は 1.1 を保有）にも効いており、12-08 に同時に GA していても拾えていなかった。**「見えたID 258件」は、抽出できた範囲の件数でしかない。**

### 16.3 見張り（`tools/watch_releases.py`）の修正

- Google の抽出を `gemini-[a-z0-9]...` に広げる。ノイズ（`gemini-api-docs-mcp.dev`・`gemini-4-models`・2桁ベタ書き・日付サフィックス）は従来どおり `_looks_like_model` が落とす。
- `_generic_family()` を追加。`系列-版` を汎用に切り出す（`gemini-nano-banana-3` → `("gemini-nano-banana", (3,))`、`gemini-omni-1-2-flash` → `("gemini-omni", (1,2))`）。台帳の最大版と比較するので、**台帳に同じ系列があるモデルの新版**は `strong`（何度でも出す）になる。
- 台帳に同じ系列が無いID（embedding / robotics 等）は**候補枠を食わせず** `unclassified_ids` として別枠。最大3回で消える。未分類があるときは「0件」と断定しない文言に変えた。
- `test_regression_20261211.py` **31項目**（旧パターンで拾えないことの再現、ノイズ除去、`scan()` の通し、未分類の3回上限、`mission_line` の文言、公開漏れの判定）。既存 `20261201`(74)・`20261201b`(29)・`20261203`(30)・`20261121`(96) も PASS。

### 16.4 1回目の観測ラン（Fargate 手動・06:29:19〜06:40:22／11分3秒／exit 0／約64円）

修正前のイメージ。日報は **「見えたID 258件・0件」**、台帳 97 モデルのまま、公開 0 件。**「追加できない」ことを実機で再現**してから直した。

### 16.5 2回目の自律ラン（06:41:25〜07:05:49／24分24秒／exit 0／約207円）

`watch_releases.py` を S3 ワークスペースへ配布（`md5 dc9f959f…`）してから起動。ミッションに **`gemini-nano-banana-3` と `gemini-omni-1-2-flash` が候補**として渡り、Akira が一次情報で裏取りして台帳 99 モデルへ。

| 面 | 結果（実測） |
|---|---|
| `/pricing/`・`/en/pricing/` | 「Nano Banana 3」3件ずつ |
| `/image-api-pricing/` 日英 | 5件ずつ |
| `/multimodal/` 日英 | 4件ずつ |
| `data/models.json` | `gemini-nano-banana-3` 1行（入力 1.5 / 出力 7.5、画像・解像度別の注記） |
| `/timeline/` 日英 | **0件（未公開）** |

台帳は `released 2026-12-08 / released_source 公式changelog / status ga / pricing_state cur / topic_pages {image-api-pricing: covered, multimodal: covered}` を持つ。`self_check` は **ERROR 0**。

### 16.6 3つ目の穴 — 「描いたのに公開していない」

`render_site` は `/timeline/` 日英に2件を挿入していた（ローカルでは確認）。しかし `site_upload` は**指定された `local_path` の範囲しかアップロードしない**。この日は `pricing/` などを個別に公開したため timeline が対象外になり、S3 の timeline は `Last-Modified 2026-12-07T20:17Z`（12-08 のラン）のまま。

台帳は `shown_on` に timeline を書き、日報も「年表に着地させた」と報告していた。**ローカルのゲートは緑、公開は赤**。2026-11-22 の changelog と同型。

対策は2つ。どちらも決定論で、LLM の作業内容に依存しない。

1. `site_upload` は、描画で変わったファイル（`render_changed`）と**台帳の描画面**（index / changelog / pricing / calculator / timeline / `features.*` / `data/models.json` / `sitemap.xml`）を S3 の ETag と比較し、**違えば同じ公開で一緒に上げる**（`_add_unpublished_derived`）。手書き原稿は対象外。
2. ランの後処理で `sync_ledger_derived_pages()` を毎回実行し、同じ判定で差分を公開する。日報には `描画物の公開漏れ: N件` を**機械行**で出す。

### 16.7 3回目の自律ラン（07:13:24〜07:27:39／14分15秒／exit 0／約94円）

新しいイメージ `sha256:23ddf6d5…` で起動。**起動時の `self_check` が ERROR 2件**（`ga-not-in-timeline`: `gemini-nano-banana-3` / `gemini-omni-1-2-flash`）と「台帳とのズレ 4件」を検出し、Akira が `TL-DRAW` として年表を再描画・OGカード生成・公開した（07:18:25 JST）。

- S3 timeline 日英: **articles 63件**、`id="gemini-nano-banana-3"`（idx 0, 2026-12-08）・`id="gemini-omni-1-2-flash"`（idx 15, 2026-11-05）。ja 82,643B / en 78,546B。
- ついでに `render_timeline_entries` の**挿入位置バグ**（足りない記事を先頭に積むため 11-05 が 12-03 より上に来る）を自分で直し、回帰テストを1本追加した。
- 未分類に残っていた `gemini-transcribe-1` / `gemini-transcribe-live-1` を公式逐語で確認して台帳化（2026-12-10 GA、6面に着地）。
- 後処理の機械行: **`描画物の公開漏れ: 2件を公開（en/multimodal/index.html, multimodal/index.html）`**。新しい同期が実際に未公開を拾った。
- 終状態: `self_check` **ERROR 0 / 台帳とのズレ 0件**、公開契約 **違反 0件**。

### 16.8 実測の終状態（12-11 07:28 JST）

| 面 | 日本語 | 英語 |
|---|---|---|
| `/pricing/` | Nano Banana 3 ×3 | ×3 |
| `/image-api-pricing/` | ×5 | ×5 |
| `/multimodal/` | ×4 | ×4 |
| `/timeline/` | ×3（article 63件） | ×3（article 63件） |
| `data/models.json` | 65行。`gemini-nano-banana-3` / `gemini-omni-1.2-flash` / Transcribe 2件を含む | — |

本日の LLM 費用は **1,477円**（月予算 9,300円）。デプロイは ECR `:latest` `sha256:23ddf6d5…` と S3 `tools/watch_releases.py`。タスク定義は `:latest` 参照なので更新不要。

### 16.9 教訓

1. **抽出パターンは「系列名の形」を仮定するな。** `gemini-[0-9]` は「Gemini のモデル名は数字で始まる」という暗黙の前提で、`nano-banana` のような命名が来た瞬間に系列ごと不可視になる。
2. **捨てたIDを数えない「0件」は偽の緑。** 判定できないものは候補とは別枠で必ず見せる（今回の `unclassified_ids`）。0件は「見た範囲で0件」でしかない。
3. **ゲートが見ているのはローカル。** 公開が別経路なら、ローカルの緑は公開の緑ではない。台帳から描かれる面は、**描画と公開を同じ呼び出しで運ぶ**。


## 17. 2026-12-17 追記（314ツール目の RecursionError／未公開ページを指す自動公開／Gemini Titanium の見張り）

### 17.1 きっかけ

12-17 の自動ラン（05:11〜05:43）の日報で「エンジニアが 314 ツール後に
EventLoopException（maximum recursion depth exceeded）で停止」と報告された。
ログを追うと同日に2つの不具合が連続していた。さらに okamo から
「Gemini Titanium に気づけたか」の指摘があり、見張りの盲点も判明した。

### 17.2 真因

| # | 事象 | 真因 |
|---|---|---|
| ① | エンジニアが316ツール目で `RecursionError`、再依頼でも314ツール目で同じ例外（計約459円） | **strands のイベントループはツール1回ごとに async generator を再帰**する（`event_loop_cycle` → `_handle_tool_execution` → `recurse_event_loop` → …）。1ツール ≈ 3〜4 フレームで、既定 `recursionlimit=1000` は約314ツールで尽きる。1.42 / 1.48 とも同じ |
| ② | 同じ失敗を2回繰り返した | `RecursionError` は決定的（同じ手順なら同じ深さで落ちる）なのに「例外なら1回再依頼」の対象にしていた |
| ③ | 後処理が `sitemap.xml`・`/pricing/`・`/timeline/`（未公開の新ページへのリンク入り）だけを先に公開し、**公開サイトに403のリンク切れと sitemap の死URL**を作った | 自動公開 `_add_unpublished_derived` の判定が「S3 と中身が違うか（ETag）」だけで、**参照先のページが公開済みか**を見ていなかった |
| ④ | Gemini Titanium（2026-12-16 発表）を誰も検知しなかった | 見張りは Google の料金ページ2本しか見ておらず、Titanium は **blog.google の Gemini Models ブログ**＋Fairwind Beacon 限定で料金ページに載らない。さらに `_looks_like_model` が「版番号なしID」を捨てる作りだった |

### 17.3 直したこと

- **main.py**: `sys.setrecursionlimit(20000)` を起動時に設定。委任呼び出しに
  `limits={"turns": 350}` を渡し、`stop_reason=="limit_turns"` は機械側で
  「ターン上限に到達」メッセージに置き換える。`_is_recursion_error()` で
  `EventLoopException` に包まれた `RecursionError` を原因チェーンまで辿って判定し、
  **再帰由来は再依頼しない**（`_should_retry_delegation`）。
- **tools.py**: `_add_unpublished_derived` に**リンク整合ゲート**を追加。
  HTML の `href`/`src`・sitemap の `<loc>`・llms.txt の URL を S3 キーに正規化し、
  「同じアップロードバッチ」「S3 に既にある」「fixpoint で安全と確定した候補」の
  いずれにも無い参照先があれば**そのファイルを自動公開から外す**。
  `sync_ledger_derived_pages` は `status="blocked"` と `blocked` を返し、日報の機械欄に
  「N件を公開／M件は未公開ページを参照するため見送り（ファイル名）」と出す。
- **tools/watch_releases.py**: `BLOG_SOURCES` で Gemini Models の RSS を取得し
  プロバイダ `google` に合算。タイトルの `Gemini <名称>` から
  `gemini-titanium` / `gemini-live-1` / `gemini-decision-2` 等を抽出、スラッグは
  **版番号で終わるものだけ**採用。`_looks_like_model(allow_versionless=True)` を
  **ブログ由来だけ**に適用し、版番号なしIDは直接候補（`unknown_in_ledger`）へ。
- **prompts.py**: `/tmp/site` はタスク終了で消える（未公開のまま終えるなら完成 HTML を
  `/workspace` に保存）。未公開ページを参照するリンクや sitemap を先に公開させない。

### 17.4 検証

- `test_regression_20261217.py` 新設（今回事象の再現＋ブログ抽出）**33項目 ALL PASS**。
- 既存回帰（11-19/21/22/24/27/28/29・12-01/01b/02/02b/03/06/06b/08/11）すべて green。
  `20261205` は日本語フォント不在の環境依存で既知の赤（今回の変更と無関係）。
- イメージ内検品: `recursion 20000 / turns 350`、`_dangling_targets` /
  `_site_key_for_url` の存在。
- 実データ・実ネットワークでの見張り: `unknown_in_ledger == ['gemini-titanium']`。

### 17.5 デプロイと手動再実行

| 対象 | 内容 |
|---|---|
| ECR `akira:latest` | `sha256:a3018b25…`（06:31 JST push。main / tools / prompts） |
| S3 `akira-workspace/tools/watch_releases.py` | md5 `305cbd87…`（Gemini ブログ RSS 対応） |
| DynamoDB `site_plan` | 未公開ページ参照の自動公開があった実態に修正、GEMINI-TITANIUM 指示を追記 |
| タスク定義 | `akira-daily:24`（`:latest` 参照＝更新不要） |

1回目（06:32:51〜07:18:12・45分21秒・exit 0・約590.6円）:
- 再帰エラーは再発せず、**新設のターン上限（350）で正常中断**（357ツール・約244.3円、
  このときは何も書かれず終了）。Akira は「ターン上限で空振りした」と認識し、
  手順を絞って再依頼（177ツール）→ 達成。
- `DEC-PRICING-1217 ✅`（`/december-2026-pricing/` 日英を再作成・公開、**実測 200**、
  sitemap・導線も正常化）／`GEMINI-LIVE-DECISION-1217 ✅`（未分類3件を台帳化）／
  `FIX-DECISION2-DATE ✅`／`MULTIMODAL-OG-1217 ✅`。公開契約違反 0件。

2回目（07:20:54〜07:32:57・12分3秒・exit 0・約69.8円）:
- 起動時に見張りが **`gemini-titanium` を候補**として出し、Akira が台帳化
  （`released 2026-12-16` / `status trusted-access` / `$6/$30 per 1M` /
  `shown_on: [timeline, pricing]`）。
- **実測**: `/timeline/`・`/en/timeline/` に `id="gemini-titanium"` の記事1本ずつ＋
  updated-bar の追加ティッカー。`/pricing/` 日英には注記1件（Gemini API の料金表には
  載らないため表行は作らない）。日報の S3 実体にも反映。公開契約違反 0件。

### 17.6 教訓

1. **再帰するイベントループでは「ツール回数＝スタックの深さ」。** 既定の
   `recursionlimit` は300ツール程度で尽きる。深さを上げるなら**同時にターン上限**を置き、
   上限到達は正常な停止として処理する。再帰由来の失敗は再依頼しない。
2. **「描いたのに公開されていない」を救う自動処理は、依存先の公開も確かめる。**
   中身の差分だけ見ると、未公開ページを指す導線だけが先に公開されてリンク切れを作る。
   ゲートは公開の**前**（自動公開の候補選び）に置く。
3. **発表の一次情報は料金ページだけではない。** 限定提供・新命名のモデルはブログで
   先に出て料金ページに載らないことがある。版番号の有無を「モデルか否か」の
   唯一の判定にしない（経路ごとに許可を分ける）。
4. **失敗後に「ローカルに残っている」と書かない。** コンテナの `/tmp` はタスク終了で
   消える。翌ランに残るのは `/workspace` に保存したものだけ。

## 18. 2026-12-29 追記（boto3 1.45.9 への更新／Pillow の残アラートは修正版が無いので根拠付きで閉じる）

### 18.1 今回の前提

- 依頼は Dependabot アラート **#163** と PR **#21** の整理、イメージの作り直しまで。
- このリポジトリの依存管理は **pip（uv）だけ**。`package.json` は無く、Node.js 22 は
  `npx @brave/brave-search-mcp-server` を動かすためにイメージへ入れているだけで
  依存ファイルを持たない。**`npm audit` の対象は 0 件**（そういう検査は走らせていない）。

### 18.2 boto3 1.44.20 → 1.45.9（PR #21 は取り込まず、最新で置き換えた）

| 項目 | 値 |
|---|---|
| PR #21 の提案 | boto3 1.44.20 → **1.45.3**（12-21 作成の依存更新PR） |
| 取り込み時の最新 | **1.45.9**（PyPI・12-28 公開） |
| 反映 | `pyproject.toml` の下限を `boto3>=1.45.9` にし、`uv lock --upgrade-package boto3`（botocore も 1.45.9） |
| PR #21 | 同じ更新が `main` に入るので、経緯をコメントして close |

- `uv.lock` の `requires-dist` も `>=1.45.9` に追随させた（下限と実測をずらさない）。
- 依存は boto3 / botocore の 2 つだけが動いた。他の 95 パッケージは据え置き。

### 18.3 Pillow #163 は「上げる先が無い」＝到達しない根拠を書いて dismiss

| 項目 | 内容 |
|---|---|
| アドバイザリ | GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940（medium・CWE-190） |
| 何が起きるか | `ImageMath` の除算・剰余が `INT32_MIN / -1` でオーバーフローし SIGFPE。mode `I`（32bit 符号付き）の TIFF を読み込ませたうえで **`ImageMath` の除算/剰余を呼んだ**ときだけ |
| 該当レンジ | `<= 13.0.0`、`first_patched_version` は **null** |
| PyPI 最新（12-29 実測） | **13.0.0** ＝ 修正版が存在しない |

- このハーネスの `PIL` の使い道は **`ImageFont` / `ImageDraw` / `Image.open`** だけ。
  `Image.open` は `image_reader` が format を判定する 1 行と、`check_site_pages` の
  画像検査。`og_card` は SVG → cairosvg。**`ImageMath` は 0 箇所**（grep で確認）。
  踏む経路が無いので dismiss（理由 **`not_used`** ＝ UI の「Vulnerable code is not
  actually used」）し、同じ理由をコメントに残した。
  ※ API が受ける理由は `fix_started` / `inaccurate` / `no_bandwidth` / `not_used` /
  `tolerable_risk` の5つだけ。`vulnerable_code_not_potentially_usable` は 422 で弾かれる。
- dismiss は「修正版が出たら上げない」という意味ではない。依存は 13.0.0 のまま、
  修正版が出ればアラートは再び立つ。

### 18.4 検証とデプロイ

- 回帰テスト: 既存 18 本のうち **17 本 PASS**（`20261205` は日本語フォント不在の
  環境依存で既知の赤。今回の変更と無関係）。boto3 の s3 / dynamodb クライアント生成も実行確認。
- イメージ内検品: `boto3 1.45.9` / `botocore 1.45.9` / `pillow 13.0.0` /
  `strands-agents 1.48.0` / `strands-agents-tools 0.8.12` / `mcp 1.30.0` /
  `google-genai 1.75.0` / `cairosvg 2.9.1`、全モジュール import OK。
- ECR `akira:latest` `sha256:85cbb822e0e5b22d199572cf81a4345f81869e11baf6cf45308fedcefeab374c`
  （12-29 11:08 JST push）。タスク定義 `akira-daily:25` は `:latest` 参照＝更新不要。
- `uv.lock` はイメージの `uv sync --frozen` が読むので、**push した同じ日にイメージを
  作り直して中身を実測**した（§15.9 の運用の型どおり）。

### 18.5 Claudeエンジニアを Sonnet 5.6 へ（単価は 5.5 と同額）

| 項目 | 値 |
|---|---|
| タスク定義（実測） | `akira-daily:25` の `CLAUDE_MODEL_ID=claude-sonnet-5-6`（5.5 はもう使わない） |
| 公式 pricing（12-29 取得） | Claude Sonnet 5.6 = 入力 **$2/MTok**・出力 **$10/MTok**・5m cache write $2.50・1h $4・cache hit $0.10（0.05x）＝**5.5 と同額** |
| 反映 | 単価表に `claude-sonnet-5-6: (2.0, 10.0)` を追加、`claude-sonnet-5-5` は削除、`CLAUDE_MODEL_ID` の既定値も 5-6 へ |

- タスク定義だけ 5-6 に変わっていたので、ハーネス側の単価表に無い **`claude-sonnet-5-6` は
  `DEFAULT_PRICING_USD`（10/50）で計上され、実費の5倍**で記録される状態だった
  （12-06 の Qwen と同じ型）。使用量の予算ゲートもこの単価で計算される。
- 5.5 は**料金表から外した**。使わない ID で単価が引ける状態を残さない（誤って旧IDに
  フォールバックしても既定単価＝安全側で計上される）。
- `CLAUDE_MODEL_ID` の既定値を `claude-sonnet-5-6` に変更（env が無い環境で退役モデルに
  落ちないように）。
- `test_regression_20261229.py` **14項目 ALL PASS**（既定値・単価表・1M in + 1M out = 12 USD・
  DEFAULT に落ちないこと・README/main/budget に 5-5 の残骸が無いこと）。既存 18 本は
  17 PASS（`20261205` はフォント環境依存の既知の赤）。
- イメージ内実測: `CLAUDE_MODEL_ID=claude-sonnet-5-6`・単価 `(2.0, 10.0)`・5-5 は表に無い。
  ECR `akira:latest` `sha256:e8aa8fed…`（12-29 11:16 JST push）。タスク定義は `:latest` 参照＝更新不要。
