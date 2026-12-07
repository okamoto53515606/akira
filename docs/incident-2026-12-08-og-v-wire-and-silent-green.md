# 2026-12-08 インシデント — 「?v=今日」を要求する監査が、毎朝52枚のカードを描き直させていた

## 1. 何が起きていたか

12-08 の自動ラン（05:11:24〜05:26:05・exit 0・79.3円）は **結果としては緑**で終わった。
`self_check` ERROR 0、公開 170 ファイル、`verify_publish` 170/170、公開契約 違反 0。
だが日報にこう書かれている。

> `audit_og_cards` の `v-today` は「?v=今日」を全50ページに要求する。だから毎朝の自己点検は
> ERROR 150件前後で始まる。故障じゃない、前日の `?v=` が残っているだけだ。ただし今日は
> そのせいで **PNG 52枚の再描画**を強いられた。毎日これをやるのは馬鹿げている。

つまり **ゲートが「異常」と言い続け、その"修理"が毎朝の作業になっていた**。
修理の内容は「何も変わっていない画像を描き直し、URL のクエリだけを今日にする」で、
読者には何の影響も無い。金と時間だけが消える。

## 2. 真因（1行）

`?v=` は**キャッシュバスター**で、値は「その画像を最後に描いた日（`generated`）」。
`render_site.py` / `check_site_pages.py` / `make_og_cards.py` は元からそう扱っていたのに、
`audit_og_cards.py` の rule 10 だけが **「今日」**を要求していた。

```
audit_og_cards.py:  want_v = '?v=' + today.replace('-', '')      ← ここだけ日付が違う
render_site.py:     og += "?v=" + spec["generated"].replace('-','')
check_site_pages:   version = "?v=" + spec["generated"].replace('-','')
make_og_cards:      _wire_page() が spec['generated'] を書く
```

1本だけ違う期待値を持つゲートは、**毎日必ず赤くなる**。赤が常態化すると
「赤は故障ではない」と学習してしまい、本物の赤も読まなくなる（これが一番高い損害）。

## 3. 巻き添え（こちらが本体かもしれない）

`make_og_cards --all` は `generated` を全ページ当日にする。すると
`page_audit` の **R5（キービジュアルが本文より古い）が `generated` で代用していた**ため、
`as_of` を持たない **28ページで R5 が永久に緑**になった。

```
R5 の旧実装: gen = spec["as_of"] or spec["generated"]   ← as_of が無いと描いた日で判定
12-08 の状態: og_specs.json の 52ページすべてが generated=2026-12-08、as_of は24ページのみ
```

つまり「毎朝の無駄な再描画」を止めるだけでは足りない。**その再描画が、鮮度チェックを
殺していた**。12-03 の「digest は spec 文書のハッシュなので spec と画像のズレしか見ていない」
と同じ型で、**日付を"描いた日"で代用すると、描くたびに緑になる**。

## 4. 直したこと

### 4.1 監査の期待値を `generated` に（課題252 ✅）

- `audit_og_cards.py`: rule 10 を `v-today` → `v-wire` に改名し、期待値を
  **各ページの `spec.generated`** にした。`--allow-stale-v` は従来どおり WARN に落とす。
- 検査本体を純関数 `v_wire_errors(key, spec, html)` に切り出した（テストできる形にする）。
- 「今日」は表示だけに残した（`今日=2026-12-08 / ?v= は各ページの generated と比較`）。

### 4.2 `generated` と `as_of` の役割を分ける

| 台帳のキー | 意味 | 誰が見るか |
|---|---|---|
| `generated` | その画像を最後に**描いた日** | `?v=`（キャッシュバスター） |
| `as_of` | そのカードが映している**本文の日付** | `page_audit` R5（鮮度） |

- `make_og_cards.py`: 描画時に `as_of` を**ページの JSON-LD `dateModified` から**埋める。
  ただし進めるのは **`digest` が変わったとき（＝facts を直したとき）だけ**。
  文面を変えずに描き直しても `as_of` は据え置き＝**描き直しで R5 を緑にできない**。
- `make_og_cards.py`: 焼いた PNG が前回と**バイト一致**なら `generated` を動かさない。
  中身が同じなのに `?v=` を変えるのは、CDN・ブラウザ・SNS に取り直させるだけ。
- `page_audit.py` R5: **`as_of` だけで判定**。無い場合は ERROR にせず WARN で
  「内容日付が台帳に無い＝判定できない」と名指しする（黙って緑にしない）。

### 4.3 台帳の修復

`og_specs.json` の `as_of` 欠落 28ページを、公開中 HTML の `dateModified` から埋めた
（52/52）。**その結果、R5 が新たに 6ページで鳴る**:

| ページ | カードの as_of | 本文 | 差分 |
|---|---|---|---|
| `/pricing/`・`/en/pricing/` | 2026-12-03 | 2026-12-06 | 3日 |
| `/multimodal/`・`/en/multimodal/` | 2026-12-03 | 2026-12-06 | 3日 |
| `/image-api-pricing/`・`/en/image-api-pricing/` | 2026-11-15 | 2026-11-26 | 11日 |

これは**偽の赤ではなく、今まで見えていなかった本物の指摘**。カードの文面が、その間に
本文へ増えた内容を落としている可能性がある。次回のランで facts を直してから描き直す
（描き直すだけでは `as_of` は動かないので、R5 は鳴り続ける）。

### 4.4 ついでに塞いだ「道具が無い」穴

12-08 のランで Akira は `/workspace/tools/audit_og_cards.py` を読もうとして
`file_read(mode="search")` を **10回以上空振り**した。`strands_tools.file_read` の引数名は
`search_pattern` で、`pattern` で渡すと空文字として扱われ
`Search pattern cannot be empty` になる。`read_site_file` は `SITE_LOCAL_DIR` 専用なので
**作業場を検索する手段が無かった**。

→ `tools.grep_workspace(pattern, rel_dir, glob, max_hits)` を追加（`cache/` と `trace/` は
見ない／範囲外は拒否／0件なら「走査したファイル数」を明示）。Akira・エンジニア・Gemini に配布。

### 4.5 規約（prompts.py）

- `?v=` は `generated`。`--all` はレイアウト変更のときだけ。朝の `v-wire` 大量発生で
  `--all` を叩くな。
- `as_of` は facts を直したときだけ進む＝描き直しでは緑にならない。
- `/workspace` の検索は `grep_workspace`。

## 5. 検証

- `test_regression_20261208.py` **26項目 ALL PASS**
  （`?v=` 期待値／generated 欠落／据え置き／as_of の進み方／R5 の3状態／grep_workspace）。
- 既存テストの赤も直した（**どれも 12-05〜12-08 の変更で静かに腐っていた**）:
  - `20261119`: R5 の期待を `as_of` に（`generated` では鳴らないことを追加）
  - `20261201`: `_render` の戻り値が tuple のまま（12-05 に dict へ変更）／
    S10 の役割変更（12-06）に追随／`og_card` へ移った `_bg`・`_font` を見ていた節を削除
  - `20261206`: 監査の fixture に `twitter:image` が無く、12-06 以外の日は必ず赤
- 全15本: **11-19/21/22/24/27/28/29/12-01/02/02b/03/05/06/06b/08 すべて green**。
- イメージ内 import 検品（`budget, config_store, prompts, report, settings, tools, main,
  page_audit`）＋ `grep_workspace` の存在確認。

## 6. デプロイ

| 対象 | 内容 |
|---|---|
| S3 `akira-workspace/tools/` | `audit_og_cards.py`・`make_og_cards.py` |
| S3 `akira-workspace/data/` | `og_specs.json`（as_of 52/52） |
| ECR `akira:latest` | `sha256:dad4213b…`（tools.py / page_audit.py / prompts.py / main.py） |
| タスク定義 | `:latest` 参照のため**更新不要** |

## 7. 再発防止の一般則

1. **同じ値を複数の道具が見るなら、期待値の作り方を1箇所にする。**
   1本だけ「今日」を見ていると、毎日赤くなり、赤が常態化する。
2. **「描いた日」を「内容の日付」の代わりに使わない。**
   描く行為は内容を変えない。代用すると、描くたびに鮮度チェックが緑になる。
3. **ゲートが「修理」を強制するなら、その修理が読者に効くかを確かめる。**
   効かない修理を毎朝やらせているなら、直すべきはゲートのほう。
4. **赤いテストは放置すると別の赤を隠す。**
   12-01 のテストは 12-05 の契約変更で落ちたまま、その先の3件（S10の役割変更）を
   隠していた。落ちたテストは「その日のうちに」直す。

## 8. GitHub の警告について（同日の判断）

- **`Your main branch isn't protected`** → 保護を有効化した。
  `allow_force_pushes=false` / `allow_deletions=false`（`enforce_admins=false`＝管理者は
  非常時に解除できる）。CI が無いので status checks は要求していない。
  11-28 に実キー混入のコミットを `--force-with-lease` で差し替えた運用があるため、
  **強制pushの禁止は「事故ったときに直せない」と紙一重**。解除手順をここに残す:
  `gh api -X PUT repos/okamoto53515606/akira/branches/main/protection -F allow_force_pushes=true …`
- **Dependabot（12-07 に 123件のアラート・7本のPR）** → **自動マージはしない**。
  `uv.lock` はイメージの `uv sync --frozen` が読むので、マージした瞬間ではなく
  **次にイメージをビルドした瞬間**に本番へ入る（＝遅れて壊れる型）。
  `strands-agents` / `litellm` / `mcp` は基幹なので、回帰テストとイメージ内検品を通してから。
  ノイズ対策として `.github/dependabot.yml` を追加（週1・パッチ/マイナーは1本に集約・
  同時3本まで・基幹4つはメジャー/マイナーの自動PRを出さない）。
- **critical 11件の内訳**（12-08 実測）: Pillow 5（Ghostscript 経由の RCE・ヒープ破壊）／
  litellm 3（Proxy の認証バイパス・SQLi・SSTI）／PyJWT 1／certifi 1／anyio 1。
  litellm の3件は **Proxy機能の穴**で、ここはライブラリとしてプロバイダ接続に使うだけ
  （Proxy を立てていない）＝到達しない。Pillow も Ghostscript を呼ばない。
  到達しうるのは **certifi**（CAバンドル）だけだったので PR #5 をマージし、
  **同じ日にイメージを再ビルド**して `certifi 2026.10.18` を実測した
  （`sha256:c7c901bd…`）。残りは「到達しない」を根拠に、上げるときは回帰テストと一緒に。

### 8.1 同日のうちに 0 件まで（okamo依頼）

12-08 終業時点で **Dependabot アラート 0 件 / オープンPR 0 本**。

| 手 | 消えたアラート |
|---|---|
| **LiteLLM を依存ごと削除**（未使用） | **17**（critical 3） |
| pillow 12.3 → 13.0.0（`override-dependencies` で制約を外す） | 36（critical 4） |
| aiohttp・cryptography・pyjwt・pyasn1・urllib3・soupsieve・certifi・idna・multidict・yarl | 約20 |
| filelock 4.3.3 | 36 |
| mcp 1.30 / boto3 1.44 / dotenv / strands-agents-tools 0.8.12 / opentelemetry / anyio / pydantic-settings | 8 |
| strands-agents 1.43 → 1.48.0 | 2 |

判断の分かれ目は3つ。

1. **到達するか**。litellm の17件はすべて Proxy／APIサーバー機能の穴で、ここは
   Proxy を立てていない＝到達しない。ただし「到達しないから残す」ではなく、
   **使っていないのでパッケージを消した**。`fastapi` / `orjson` も同じ理由で消えた
   （DeepSeek を Anthropic互換へ移した時点で不要になっていた）。
2. **制約が邪魔をするとき**。Pillow の critical 4件は 13.0.0 でしか直らないが、
   strands-agents-tools が `pillow<13.0.0` を要求する。外部URLの画像が
   `fetch_image_from_url` → `image_reader` → Pillow に届く以上、制約を理由に
   残す判断はしない。`[tool.uv] override-dependencies` で外し、
   `image_reader` と `og_card.render` を個別に実測した。
3. **どこで止めるか**。`strands-agents-tools` は **0.8.12 で止めた**。0.9.0 で
   `shell` / `editor` / `file_read` / `file_write` / `image_reader` が削除され、
   移行先の `strands.vended_tools` は strands 1.69 以降にしか無い。日次ランの
   実行部隊がこの5本を使うので、**上げるとエンジニア委任が起動しない**（再現済み）。
   strands-agents 本体は 1.48 に上げても tools 0.8.12 と共存できたので、そちらだけ
   上げて `FileSessionManager` の2件を解消した（当ハーネスは `session_manager` を
   一度も渡していないため、元から到達しない2件ではある）。

PR 9本は内容を取り込み済み／方針として見送りのうえで全部クローズし、理由を
それぞれに残した。**閉じたPRを放置すると「レビュー待ち9本」に見えて、次に来た
本物の1本が埋もれる。**

デプロイ: ECR `:latest` `sha256:c02127d4…`（py 3.12.16 / strands 1.48.0 /
strands-agents-tools 0.8.12 / pillow 13.0.0 / boto3 1.44.20 / mcp 1.30.0）。
