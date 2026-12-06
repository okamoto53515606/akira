# OGカードの作り方（SVG原本 → PNG配信）

対象: `llm.okamomedia.tokyo` の `assets/og/*.png`（1200×630）とページ先頭のキービジュアル。

## 今回の前提

| 前提 | 内容 |
|---|---|
| 画像の中身 | タイポグラフィ＋図形（グラデ背景・アクセントバー・箇条書きの点）。写真・イラストは使わない |
| 文面の正 | `data/og_specs.json`（1ページ1件。`title` / `facts[3]` / `kicker` / `url` / `generated` / `_source`） |
| 配信形式 | **PNG**。X / Facebook / LinkedIn / Slack / LINE は `og:image` の SVG を描画しない |
| 原本 | **SVG**（`data/og_svg/<image>.svg`）。PNG はこの SVG を焼いたもの |
| 生成手段 | ローカルのみ。**画像生成モデルもLLMも使わない**（`og_card.build_svg` → `_rasterize`） |
| 日付 | カードに焼かない。鮮度は HTML（updated-bar / JSON-LD / sitemap）で表明する |

## 構造

```
data/og_specs.json  ──build_svg()──▶  data/og_svg/ja-pricing.svg  ──rasterize──▶  assets/og/ja-pricing.png
      （唯一の真実）                      （原本・grep/diffできる）                  （配信物・1200×630）
```

- `og_card.py`
  - `build_svg(spec)` … 台帳から決定的に SVG を組み立てる。文字はすべて `<text>`（`<title>` / `<desc>` に alt 相当も入れる）。
  - `_layout(spec, get)` … 折り返しと座標。**文字幅の計測だけ** Pillow を使う（描画には使わない）。SVG の `<text>` は自動折り返しをしないため、改行位置はここで決める。
  - `_rasterize(svg, png)` … `cairosvg`（既定）→ `rsvg-convert` の順。`AKIRA_SVG_RASTERIZER` で固定できる。
  - `_verify_png(png)` … 実寸 1200×630 と「背景だけになっていない」ことを確認。落ちたら例外（fail-closed）。
  - `wire_site()` / `--wire` … `og:image` / `twitter:image` / 本文 `key-visual` の `?v=<generated>` を揃える。
- `tools/make_og_cards.py` … 台帳を読んで描き、`?v=` を配線し、`generated` を今日にする。**描画は `og_card.render` に委譲**（自前の背景・折り返し実装は持たない）。
- `scripts/build_og_specs.py` … 既存画像の文面を台帳へ回収する一度きりの移行。`_source` に出どころを残す（`ledger` / `legacy` / `auto`）。

## フォント

- `/tmp/ogfonts/NotoSansJP-{Bold,Regular}.otf`（Docker ビルド時に取得して焼き込み）。
- cairo/fontconfig は `/tmp` を走査しないため、`og_card._prepare_fontconfig()` が `/tmp/ogfonts.fonts.conf` を書いて `FONTCONFIG_FILE` を差す。
- フォントが見つからない場合、`_fonts()` が例外で止まる（豆腐を「成功」にしない）。`_verify_png` も単色画像を弾く。

## 運用

1. ページ本文を直したら `data/og_specs.json` の `title` / `facts` を直す（日付・年月は書かない）。
2. `python3 /workspace/tools/make_og_cards.py <path>` または `--all`。
   - SVG が `data/og_svg/` に、PNG が `/tmp/site/assets/og/` に出る。
   - `og:image` の `?v=YYYYMMDD` まで同時に配線される。
3. `site_upload` で公開。CloudFront は最大5分で追随（invalidationは打たない）。
4. `page_audit.py` の R5 が「`generated` がページの `dateModified` より古い」を ERROR にする。

全ページを一括で作り直す場合:

```
python3 /workspace/tools/make_og_cards.py --all
```

### 初回の一括差し替え（2026-12-05 に実施した手順）

スナップショットではなく**公開中の現物**を落として作業する（HTMLを丸ごと上げ直すと、
その間の本文更新を巻き戻す）。

```
aws s3 sync s3://akira-llm-site/ /tmp/site-live/
aws s3 cp s3://akira-workspace/data/og_specs.json /tmp/ws-live/data/
# 台帳を現物から作り直し（既存台帳 → 旧スクリプト → ページの h1/h2 の順で回収）
python scripts/build_og_specs.py --site /tmp/site-live --workspace /tmp/ws-host \
    --in /tmp/ws-live/data/og_specs.json --out /tmp/ws-live/data/og_specs.json
python og_card.py --specs /tmp/ws-live/data/og_specs.json \
    --out /tmp/site-live/assets/og --svg-dir /tmp/ws-live/data/og_svg
python og_card.py --specs /tmp/ws-live/data/og_specs.json --wire /tmp/site-live
```

上げるのは**差分だけ**（PNG 52 ＋ `?v=` が変わったHTML 52）。ヘッダは
`text/html; charset=utf-8` + `public, max-age=300, must-revalidate`、
`image/png` + `public, max-age=3600`。

画像は `?v=` が変わっても、CloudFront のキャッシュキーはクエリを見ない設定なので、
同じパスの古い画像が最大1時間残る。**公開直後だけ `/*` を1パス invalidation**する
（月1,000パスの枠に対して1）。

## 検証（S10 の置き換え）

**OGカードをLLMに視認させない。** 2026-12-06、Gemini が `en/china-ai` のカードを「GLM-4」と誤読し、
存在しないモデル名でカードを疑った（11-17 にも「Qwen 4 は学習中」を読み違えている）。
`page_audit.mission_line()` と `prompts.py` の S10 から「Gemini に視認させる」を外した。
カードの一致判定は `tools/audit_og_cards.py`（決定論・LLMコスト0）が行う。

画像を視認させる代わりに、次の3つを機械で突き合わせる。

1. `og_specs.json` の `title` / `facts` / `kicker`
2. `data/og_svg/*.svg` の `<text>`（＝PNGに焼かれる文字そのもの）
3. ページ HTML の見出し・表

`og_card.render()` は描いた後にSVGを読み戻し（`verify_svg`）、焼いた文字を
`burned` / `burned_sha` / `png_md5` として台帳に残す。`spec_vs_svg()` は台帳と焼かれた文字を
空白を除いて比べるので、「台帳だけ直して描き直していない」が検出できる。
既存カードは `og_card.py --backfill <SITE_DIR>` で実物から記録を埋められる。

### 焼けないものの扱い

- 日付・年月（`kicker` を含む）は `assert_no_dates` が**描画前に例外**で止める。
- 入り切らない箇条書きは「…」で切らず、**丸ごと落として `dropped_facts` に記録**する。
  監査が ERROR にするので、文面を短くして描き直す。
- 日付を削った残骸（「はでも」「as of」末尾など）は監査の正規表現で拾う。

## コスト

- OGP 1枚あたり: 画像生成モデル `$0.05`（`IMAGE_PRICE_USD`）＋ Gemini 視認 1回 → **0円**。
- `ask_gemini_mother` は 12 ツールを持つエージェントで、1ターンごとに全履歴を再送する。OGP の視認を外すことで、**平均額よりも「1回で1,245円」型の上振れリスク**が消える（実績値は `main.py` のコメント）。
- 画像生成モデル（`BANNER_MODEL`）と `ask_gemini_mother` 自体は残す。図解・ページ全体のUXレビューは SVG 化では代替できない。

## 前提が変わったときの要注意事項

| 前提 | 崩れた場合に必要になること |
|---|---|
| 配信は PNG（SNSがSVG非対応） | 将来 SVG を直接配信できる媒体が出ても、**併用**にする（PNGを消さない）。`og:image` の宣言サイズと実体の一致は `check_site_pages` が見ている |
| カードは文字＋図形だけ | 写真・ロゴ画像を入れるなら `<image>` の埋め込みとラスタライザの対応確認が要る（`_verify_png` の ink 判定も見直す） |
| ラスタライザは cairosvg | `resvg` に替える場合は **glibc 依存**に注意（2026-12 時点の linux バイナリは glibc 2.43 要求。`python:3.12-slim` = Debian bookworm は 2.36 で動かない）。動く版を固定し、`AKIRA_SVG_RASTERIZER` で指定する |
| フォントは Noto Sans JP（`/tmp/ogfonts`） | 書体を変えるなら `FAMILY`（`AKIRA_OG_FONT_FAMILY`）と `_prepare_fontconfig()` の両方を見る。ファミリ名が合わないと豆腐になり、`_verify_png` では検出できない |
| 台帳が全ページを網羅している（2026-12-05 時点で52件） | 新しいページを追加したら `og_specs.json` に1件足す。無いページは `check_site_pages` の「実ファイルが無い」で止まる |
| 文面はページから機械生成してよい（`_source: auto`） | 人が読む価値の高いコピーを載せたくなったら `title` / `facts` を手で書き換え、`_source` を `ledger` にする（再生成で上書きされない） |
| 日付は焼かない | 「いつの情報か」を画像で示す必要が出たら、焼かずに HTML 側（updated-bar）で見せる。焼くと SNS のキャッシュに古い日付が残る |
