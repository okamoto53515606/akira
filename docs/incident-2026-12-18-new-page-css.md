# 2026-12-18 インシデント — 新ページに共通CSSが効いていなかった

## 1. 何が起きていたか

okamo 指摘: 「新ページに CSS が効いてない」。

- 対象: `/december-2026-pricing/` と `/en/december-2026-pricing/`（12-17 のランで
  エンジニアが新規作成したページ）。
- 実測: 両ページの `<head>` に **`<link rel="stylesheet" href="/assets/style.css">`
  が無く**、インライン `<style>`（表・`blockquote` 用の補助ルールのみ）しか無かった。
  既存の `/pricing/` 等は共通CSSを読み込んでいる。
- 結果: ヘッダ・本文・表・カード等の共通スタイルが効かず、素の HTML で表示されていた。
- 公開中の全 101 HTML を確認したところ、共通CSSが無いのはこの2ページ＋`404.html`
  だけだった。

## 2. 原因

- 新規ページはエンジニアが手書きの HTML テンプレートで作る。共通CSSの `<link>` を
  書き忘れても、既存の公開ゲート（`check_site_pages` = JSON-LD / GA4 / hreflang /
  nav / リンク切れ / meta 等）は**CSSの読み込みを見ていなかった**ため、`self_check`
  ERROR 0 のまま公開された。
- `render_site.py` のテンプレートには link があるが、手書きページはそれを通らない。

## 3. 直したこと

### 3.1 公開ページの修正（即時）

- 両ページの `<head>`、GA4 タグの直後・インライン `<style>` の前に
  `<link rel="stylesheet" href="/assets/style.css">` を追加。
- S3 `akira-llm-site` へアップロード（`Content-Type: text/html; charset=utf-8`、
  `Cache-Control: public, max-age=300, must-revalidate`）し、CloudFront
  `E1V1Y3U21T20G` を `/*` で無効化（`IAFJXW7EV3ZFTLBKYYC4TSOZ9K`）。
- 実測: 両URLとも HTTP 200、`<link rel="stylesheet" href="/assets/style.css">` が1本。

### 3.2 再発防止（ゲート＋規約）

- S3 `akira-workspace/tools/check_site_pages.py`（公開ゲート・`self_check` から実行）:
  `404.html` を除く全 HTML に共通CSSの `<link>` が無ければ **ERROR**
  `missing <link rel="stylesheet" href="/assets/style.css">` を出すよう追加。
  → 修正前のサイトで両ページが ERROR になること、修正後に ERROR 0 になることを確認。
- `prompts.py` の `SITE_RULES`「ページの型」に、新規ページは共通CSSの link を必ず
  入れる（インライン `<style>` だけにしない）旨を明記。イメージ再ビルド・push 済み
  （`sha256:a7870dc9…`）。
- `site_plan`（DynamoDB）に okamo 指摘・修正済み・ゲート追加を追記し、次回 Akira が
  認識できるようにした。

## 4. 教訓

- **「はみ出し」や「見た目」の不具合は、既存ゲートが構造しか見ていないと素通りする。**
  共通CSSの読み込みは全ページ必須の契約なので、リンク切れ検査と同じ層で機械検査する。
- テンプレート経由でない手書きページは、テンプレートが持つ必須要素を自分で揃える
  必要がある。規約だけでなくゲートで止める。
