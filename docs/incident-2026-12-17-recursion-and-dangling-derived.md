# 2026-12-17 インシデント — 314ツール目の RecursionError と、未公開ページを指す導線の自動公開

## 1. 何が起きていたか

12-17 の自動ラン（05:11:24〜05:43:48・exit 0）の日報には「エラーで停止した」とだけ
書かれていたが、ログを追うと**2つの独立した不具合**が同じランのなかで連続していた。

### 1.1 Claudeエンジニアが 314 ツール目で落ちた（同じ失敗を2回）

新ページ `/december-2026-pricing/`（日英）を作成中、Claudeエンジニア（DeepSeek節約モード）が

```
ERROR | strands.event_loop.event_loop | exception=<RecursionError> | event loop cycle failed
ERROR | akira | Claudeエンジニア の呼び出しが例外で中断しました
      （EventLoopException: maximum recursion depth exceeded / ツール実行316回 / 約249.6円）
```

で中断。ハーネスは「例外なら状態確認つきで1回だけ再依頼」するので同じ依頼を再送し、
**314ツール目（約209.3円）で同じ例外**。合計 **約459円と約30分**を使い、ページは
`site_upload` / `publish_and_verify` の手前で未公開のまま止まった。

### 1.2 後処理が「未公開ページを指す導線」だけを先に公開した（こちらが本体）

エンジニアが落ちた後、ランの後処理 `sync_ledger_derived_pages()` が
「描画物の公開漏れ」として 7 ファイルを S3 へ自動公開した:

```
描画物の公開漏れ: 7件を公開（changelog/index.html, en/changelog/index.html,
  en/pricing/index.html, en/timeline/index.html, pricing/index.html, sitemap.xml ...）
```

しかしそのなかの `sitemap.xml`・`/pricing/`・`/timeline/`（日英）は、エンジニアが
`/tmp/site` で編集した**未公開の `/december-2026-pricing/` へのリンクごと**上がった。
実測（12-17 夜）:

| 対象 | 状態 |
|---|---|
| `sitemap.xml` | `december-2026-pricing` の URL が 2 本入っている |
| `/pricing/`・`/en/pricing/`・`/timeline/`・`/en/timeline/` | 各ページに `/december-2026-pricing/`（または `/en/...`）への href が 1 本 |
| `/december-2026-pricing/`・`/en/december-2026-pricing/` | **403**（ページの実体が無い） |

公開後の契約チェックが違反 2 件（`sitemap.xml: ... の実体が公開されていません`）を
検出したが、これは**公開した後**の検出で、しかも修復対象外（ログに出るだけ）。
公開サイトにリンク切れと 404 の sitemap 項目が残った。

さらに日報は「ローカルに完成形が残っている」と書いたが、`/tmp/site` はタスク終了で
消えるため、次ランに残るのは `/workspace` に保存された OG SVG 2枚・`og_specs.json`・
`facts.json` のリンク・`llms.txt` の記述だけだった（ページ HTML は再作成が必要）。

## 2. 真因

### 2.1 再帰の深さ（strands のイベントループが1ツールごとに再帰する）

`strands`（1.48.0。1.42 も同じ）のイベントループは、ツール実行のたびに
async generator を**再帰**している:

```
event_loop_cycle → _handle_tool_execution → recurse_event_loop → event_loop_cycle → ...
```

1ツールあたり 3〜4 フレーム積み上がるため、Python 既定の `recursionlimit=1000` では
**約314ツール**で `RecursionError: maximum recursion depth exceeded` に達する。
12-17 の 316 回・314 回はこの境界にちょうど一致している。モデル側の暴走ではなく、
「ツールを多く使う依頼」で**必ず**起きる構造的な上限だった（12-11 は 253 回で完走）。

### 2.2 RecursionError を再依頼していた

`_run` の例外処理は「例外＝ターンが途中で死んだ＝未完だから1回だけ続きを頼む」。
だが RecursionError は**決定的**で、同じ依頼を同じ手順で流せば同じ深さでまた落ちる。
初回だけで打ち切り、到達点の確認と site_plan 記録を指示すべきだった。

### 2.3 自動公開が「参照先が公開済みか」を見ていなかった

`_add_unpublished_derived()` の判定は「S3 と中身が違うか（ETag 比較）」だけ。
台帳から描かれた面を LLM の作業漏れから救う仕組み（12-11 追加）だが、
**同じランのローカル作業で増えた未公開ページへのリンク**が入っていても気にしない。
`/tmp/site` にはページ本体があるのでローカル検査は通る。S3 にだけ無い。

## 3. 直したこと

### 3.1 再帰上限の引き上げと、明示的なターン上限（main.py）

- `_RECURSION_LIMIT = 20000` を起動時に設定（`sys.setrecursionlimit`）。
- 委任呼び出しに `limits={"turns": _DELEGATION_MAX_TURNS=350}` を渡す。
  - 250 回を超えて成功した実績（12-11: 253回）があるため 350 は余裕を持たせる。
  - `AgentResult.stop_reason == "limit_turns"` のときは、最後のツール結果
    （巨大な生ログ）をそのまま返さず、機械側で「ターン上限に到達」のメッセージに
    置き換えて Akira に到達点確認と site_plan 記録を指示する。
  - `limits` を受け取れないテスト用モックは `inspect.signature` で見て素で呼ぶ
    （`_invoke_agent`）。

### 3.2 再帰由来の例外は再依頼しない（main.py）

- `_is_recursion_error(exc)`: `RecursionError` を原因チェーン（`__cause__`）まで
  辿って判定（strands は `EventLoopException` で包むため）。
- `_should_retry_delegation(exc)` を追加し、再帰由来は再依頼しない。
  中断時は「同じ依頼を再送しても同じ結果になる（再依頼は禁止）」と明示して返す。

### 3.3 未公開ページを参照するファイルは自動公開しない（tools.py）

`_add_unpublished_derived()` にリンク整合ゲートを追加:

1. 候補ファイル（HTML / `sitemap.xml` / `llms.txt`）から、サイト内参照を抽出する。
   - HTML: `href=` / `src=` の root-relative パス（`/pricing/` など）と
     `https://llm.okamomedia.tokyo/...`
   - `sitemap.xml`: `<loc>`
   - `llms.txt`: `https://llm.okamomedia.tokyo/...`
2. URL を S3 キーへ正規化（`/pricing/` → `pricing/index.html`、
   `/assets/style.css` → `assets/style.css`、`/foo` → `foo/index.html`）。
3. 参照先が「同じアップロードバッチに含まれる」「S3 に既にある」「この判定で
   安全と確定した候補」のいずれでもなければ**そのファイルを公開対象から外す**。
   - 一括列挙（`list_objects_v2`）できれば集合で判定、できない環境
     （テストのモック等）は `head_object` にフォールバック。
   - 候補同士の依存（pricing → timeline 等）は fixpoint で解く。
   - 見送りは `logger.warning` と `_LAST_DERIVED_BLOCKED` に残し、
     `sync_ledger_derived_pages()` が `status="blocked"` と `blocked` 一覧を返す。
     日報の機械欄は「N件を公開／M件は未公開ページを参照するため見送り（ファイル名）」
     と出す（「0件（一致）」と書かない）。

### 3.4 規約（prompts.py SITE_RULES）

- `/tmp/site` はタスク終了で消える。未公開のまま終えるかもしれないときは完成 HTML を
  `/workspace` に保存してから検証を続ける。未公開ページを参照するリンクや sitemap を
  先に公開させない（ページと導線は同じランで公開）。

## 4. 検証

- 新規 `test_regression_20261217.py` **22項目 ALL PASS**:
  recursionlimit / RecursionError 判定 / 再依頼可否 / limits 受け渡し /
  URL→S3キー変換 / 未公開参照の timeline・sitemap を止める / 同時バッチなら通す /
  S3 に既にあれば通す / `sync_ledger_derived_pages` が blocked を返し
  アップロードしない。
- 既存回帰: 11-19 / 11-21(96) / 11-22(20) / 11-24(8) / 11-27(35) / 11-28(38) /
  11-29(44) / 12-01(74) / 12-02(12) / 12-02b(29) / 12-03(30) / 12-06(14) /
  12-06b(28) / 12-08(24) / 12-11(31) **すべて green**。
  （`test_regression_20261205.py` は日本語フォント不在の環境依存で落ちる。今回の
  変更とは無関係・以前から。）
  - `test_regression_20261211.py` は `_add_unpublished_derived` の戻り値2タプル
    互換を維持したまま通る（テストのモックを壊さない）。
- イメージ内検品: `recursion 20000 / turns 350`、`_dangling_targets`・
  `_site_key_for_url` の存在を確認。

## 5. デプロイ

| 対象 | 内容 |
|---|---|
| ECR `akira:latest` | `sha256:a3018b25cfbd8dc27280c0c93b38a5441e5f42b7db7dd470007374959cc788f8`（2026-12-17 06:31 JST push・main.py / tools.py / prompts.py） |
| タスク定義 | `akira-daily:24`（`:latest` 参照のため**更新不要**） |
| DynamoDB `akira-config/site_plan` | 12-17 夜の実態（sitemap/pricing/timeline が未公開ページを先に公開したこと・HTML は消えていること・ハーネス修正）に更新 |

## 6. 手動再実行（Fargate・自律修正）

### 6.1 1回目（06:32:51〜07:18:12・45分21秒・exit 0・約590.6円）

修正版イメージ（`sha256:a3018b25…`）で起動。

- **再帰上限の修正は実機で効いた**: 以前は314ツールで `RecursionError` だったが、
  今回は落ちずに走り続け、**新しいターン上限（350）で正常中断**した
  （`Claudeエンジニア はターン上限(350)に到達して停止（ツール357回 / 約244.3円）`）。
  再依頼は禁止されず、Akira は「前回の依頼はターン上限350で打ち切られ、何も書かれずに
  終わった」と認識して**最小手順に絞って再依頼** → 177ツールで達成した。
- **自律修正の結果**（いずれも公開サイトで実測）:
  - `DEC-PRICING-1217 ✅`: `/december-2026-pricing/`・`/en/december-2026-pricing/`
    を再作成して公開（**両ページ 200**、sitemap に2 URL、`/pricing/`・`/timeline/`
    日英に href 各1本）。台帳へ 12-18 TTS 停止3本・`lyria-realtime-exp`・Robotics
    の改定を sources 付きで追加。
  - `GEMINI-LIVE-DECISION-1217 ✅`: 未分類だった `gemini-live-1`・
    `gemini-live-duplex-1`・`gemini-decision-2` を台帳化し、pricing / timeline /
    speech-api-pricing / multimodal に着地。
  - `FIX-DECISION2-DATE ✅`／`MULTIMODAL-OG-1217 ✅`（OG 2枚を再描画）。
  - 後処理の契約チェック違反は **0件**（未公開ページを参照する自動公開も発生せず）。
- 教訓: ターン上限は「落ちる」を「止まる」に変えるが、**上限までの研究で終わって
  成果物を書かない**ことがある（357ツール/244円で空振り）。上限に近づく前に
  「最小手順・参照ファイルパスを明示」で依頼を絞る必要がある（Akira 自身も
  site_plan の「ハーネスの教訓」に記録した）。

### 6.2 2回目（Gemini Titanium を timeline に載せる・07:20:54〜07:32:57・12分3秒・exit 0・約69.8円）

1回目のラン完了後、見張り（`tools/watch_releases.py`）に Gemini Models の
ブログ RSS を追加して S3 ワークスペースへ配布し（md5 `305cbd87…`）、
`site_plan` に「Gemini Titanium を台帳＋`/timeline/` 日英に載せる（最優先）」を
追記してから起動した。

- 起動直後の見張りが **`gemini-titanium` を候補（台帳に無いモデルID 1件）**として
  出し、ミッションの企画候補1番に載った（ログに titanium ヒット 337件）。
- エンジニア3回（94・38・15ツール）で完了。**台帳に `gemini-titanium` を追加**:
  `released 2026-12-16` / `status trusted-access` / `price 6.0 / 30.0` /
  `shown_on: [timeline, pricing]`、Fairwind Beacon 限定・一般 Gemini API 未提供の
  注記つき。
- 実測の公開状態:
  - `/timeline/`・`/en/timeline/` に `id="gemini-titanium"` の記事1本ずつ
    （2026-12-16・サイバー防御特化・$6.00/$30.00・Fairwind Beacon 限定）＋
    updated-bar の「追加:」ティッカー
  - `/pricing/`・`/en/pricing/` に**注記**1件（Gemini API の料金表には載らないため
    表行は作らない）
  - 日報の S3 実体にも反映（公開 HTML は max-age 300 のため数分後に追随）
- 終状態: 公開契約違反 **0件**、`self_check` ERROR 0、`日報公開: 87件`。

## 8. 追加対応 — Gemini Titanium を見張りが拾えなかった（同日・okamo指摘）

- okamo 指摘: 「Akira たちは Gemini Titanium に気づけてるか？」
- 実測: 12-17 の自動ラン・1回目の再実行のログ、`/workspace/data/facts.json`、
  公開サイトのいずれにも `titanium` は **0件**。
- 理由: Titanium は 2026-12-16 に **blog.google の Gemini Models ブログ**で発表され、
  **Fairwind Beacon（審査制の限定提供）** のため `ai.google.dev` の料金ページには
  載らない。見張りが Google で見ていたのは pricing と changelog の2ページだけだった。
  さらに `_looks_like_model()` は「版番号（数字）が無いIDはモデルではない」として
  `gemini-titanium` を弾く作りだった。
- 修正（`tools/watch_releases.py`）:
  - `BLOG_SOURCES` を追加し、Gemini Models の RSS
    （`https://blog.google/innovation-and-ai/models-and-research/gemini-models/rss/`）を
    取得。プロバイダ `google` の集計に合算する。
  - タイトルの `Gemini <名称>` から `gemini-titanium`・`gemini-live-1`・
    `gemini-decision-2` 等を抽出。スラッグは**版番号で終わるものだけ**採用
    （`nano-banana-3` → `gemini-nano-banana-3`、`gemini-4-builders-projects` は捨てる）。
  - `_looks_like_model(mid, allow_versionless=False)` にし、**ブログ由来だけ**
    版番号なしIDを許可（`gemini-api` / `gemini-models` 等の共通語は引き続き弾く）。
  - ブログ由来の版番号なしIDは「系列不明（unclassified）」ではなく**直接候補**
    （`unknown_in_ledger`）に入れ、ミッション先頭に「最優先で調べる」と出す。
- 検証: `test_regression_20261217.py` を 22→**33項目**に増やし ALL PASS
  （実 RSS からの抽出・ノイズ除去・scan 通しで `gemini-titanium` が候補・台帳に
  入れると消える）。既存 `20261211`(31)・`20261201`(74)・`20261201b`(29) も PASS。
  実データ・実ネットワークでも `unknown_in_ledger == ['gemini-titanium']` を確認。
- 配布: `s3://akira-workspace/tools/watch_releases.py`（md5 `305cbd87…`）。
  （watch はイメージではなくワークスペースから読まれるため、S3 配布が本番反映）

## 7. 再発防止の一般則

1. **再帰するイベントループは「ツール回数＝スタックの深さ」。**
   既定の `recursionlimit` は 300 ツール程度で尽きる。深さを上げるなら、
   同時にターン上限を置いて暴走も止める。再帰由来の失敗は再依頼しない。
2. **「描いたのに公開されていない」を救う自動処理は、依存先の公開も確かめる。**
   中身の差分だけ見ると、未公開ページを指す導線だけが先に公開されて
   リンク切れを作る。ゲートは公開の**前**（自動公開の候補選び）に置く。
3. **失敗後に「ローカルに残っている」と書かない。**
   コンテナの `/tmp` はタスク終了で消える。翌ランに残るのは `/workspace` に
   保存したものだけ。
