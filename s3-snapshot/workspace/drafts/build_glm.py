# -*- coding: utf-8 -*-
"""GLM 5.3 Flash ページ（ja/en）を「いまどうなっているか」だけの形に書き直す。
構造（h2本数・表本数・key-visual）は ja/en で完全に同一にする（check_page_shape P2）。
"""
import json, os, re
from pathlib import Path

SITE = Path("/tmp/site")
TODAY_ISO = "2026-11-24"
TODAY_JA = "2026年11月24日"
TODAY_EN = "November 24, 2026"
OG_JA = "ja-glm-5-3-flash.png"
OG_EN = "en-glm-5-3-flash.png"

NAV_JA = ('<nav aria-label="メインナビゲーション">'
  '<a href="/" class="nav-link">ホーム</a><a href="/pricing/" class="nav-link">料金比較</a>'
  '<a href="/calculator/" class="nav-link">トークン計算機</a><a href="/timeline/" class="nav-link">リリース年表</a>'
  '<a href="/china-ai/" class="nav-link">中国AI</a><a href="/multimodal/" class="nav-link">マルチモーダル</a>'
  '<a href="/mai/" class="nav-link">MS AI (MAI)</a><a href="/glossary/" class="nav-link">用語説明</a></nav>')
NAV_EN = ('<nav aria-label="Main navigation">'
  '<a href="/en/" class="nav-link">Home</a><a href="/en/pricing/" class="nav-link">Pricing</a>'
  '<a href="/en/calculator/" class="nav-link">Token calculator</a><a href="/en/timeline/" class="nav-link">Timeline</a>'
  '<a href="/en/china-ai/" class="nav-link">China AI</a><a href="/en/multimodal/" class="nav-link">Multimodal</a>'
  '<a href="/en/mai/" class="nav-link">MS AI (MAI)</a><a href="/en/glossary/" class="nav-link">Glossary</a></nav>')

GA4 = ('  <script async src="https://www.googletagmanager.com/gtag/js?id=G-MTH8T0ECG2"></script>\n'
  "  <script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
  "gtag('js',new Date());gtag('config','G-MTH8T0ECG2');</script>")

STYLE = """  <style>
    .glm-hero h1{font-size:clamp(1.55rem,4.2vw,2.3rem);font-weight:800;line-height:1.25;margin:0 0 .6rem}
    .glm-hero h1 span{color:var(--c-accent2)}
    .glm-hero .lead{font-size:1.02rem;color:var(--c-muted);margin:0 0 1rem}
    .quick-stats{display:flex;gap:.8rem;flex-wrap:wrap;margin:1rem 0 0}
    .quick-stats .stat{flex:1 1 150px;background:var(--c-surface);border:1px solid var(--c-border);border-radius:var(--r-md);padding:.7rem .9rem}
    .quick-stats .val{font-family:var(--font-mono);font-size:1.15rem;font-weight:700;color:var(--c-accent2)}
    .quick-stats .lbl{font-size:.75rem;color:var(--c-muted);margin-top:.15rem}
    .spec-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:.8rem;margin-bottom:1rem}
    .spec-item{background:var(--c-surface);border:1px solid var(--c-border);border-radius:var(--r-md);padding:.9rem 1rem}
    .spec-item .spec-label{font-size:.75rem;color:var(--c-muted);font-weight:600;margin-bottom:.25rem}
    .spec-item .spec-value{font-family:var(--font-mono);font-size:.98rem;font-weight:700}
    .table-wrap td.num,.table-wrap th.num{font-family:var(--font-mono);text-align:right;white-space:nowrap}
    .st-cur{color:var(--c-green);font-weight:700}
    .st-old{color:#b45309;font-weight:700}
    .new-tag{display:inline-block;background:rgba(167,139,250,.16);border:1px solid rgba(167,139,250,.4);color:var(--c-accent2);font-size:.7rem;font-weight:700;padding:.05rem .45rem;border-radius:100px;margin-left:.4rem;vertical-align:middle}
  </style>"""


def head(lang, title_tail, desc, og_title, og_desc):
    base = "https://llm.okamomedia.tokyo"
    slug = "/glm-5-3-flash/" if lang == "ja" else "/en/glm-5-3-flash/"
    og = OG_JA if lang == "ja" else OG_EN
    html_lang = "ja" if lang == "ja" else "en"
    article = {"@context": "https://schema.org", "@type": "Article",
               "headline": title_tail, "datePublished": "2026-08-31",
               "dateModified": TODAY_ISO,
               "author": {"@type": "Organization", "name": "LLM Data Hub"},
               "publisher": {"@type": "Organization", "name": "okamoちゃんねる"},
               "url": base + slug, "inLanguage": html_lang}
    if lang == "ja":
        crumb = [{"@type": "ListItem", "position": 1, "name": "ホーム", "item": base + "/"},
                 {"@type": "ListItem", "position": 2, "name": "GLM 5.3 Flash", "item": base + slug}]
    else:
        crumb = [{"@type": "ListItem", "position": 1, "name": "Home", "item": base + "/en/"},
                 {"@type": "ListItem", "position": 2, "name": "GLM 5.3 Flash", "item": base + slug}]
    breadcrumb = {"@context": "https://schema.org", "@type": "BreadcrumbList",
                  "itemListElement": crumb}
    nav = NAV_JA if lang == "ja" else NAV_EN
    home = "/" if lang == "ja" else "/en/"
    return f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title_tail} — LLM Data Hub</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="{base}{slug}">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <meta property="og:image" content="{base}/assets/og/{og}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{og_title}">
  <meta name="twitter:image" content="{base}/assets/og/{og}">
  <meta name="twitter:image:alt" content="{og_title}">
  <link rel="alternate" hreflang="ja" href="{base}/glm-5-3-flash/">
  <link rel="alternate" hreflang="en" href="{base}/en/glm-5-3-flash/">
  <link rel="alternate" hreflang="x-default" href="{base}/glm-5-3-flash/">
  <meta property="og:type" content="article">
  <meta property="og:url" content="{base}{slug}">
  <meta property="og:title" content="{og_title}">
  <meta property="og:description" content="{og_desc}">
  <meta property="og:site_name" content="LLM Data Hub">
  <meta name="twitter:card" content="summary_large_image">
  <script type="application/ld+json">{json.dumps(article, ensure_ascii=False)}</script>
  <script type="application/ld+json">{json.dumps(breadcrumb, ensure_ascii=False)}</script>
{GA4}
  <link rel="stylesheet" href="/assets/style.css">
{STYLE}
</head>
<body>
<header class="site-header"><div class="header-inner"><a href="{home}" class="site-logo"><img src="/logo.svg" class="logo-icon" alt="" width="22" height="22" aria-hidden="true">LLM Data Hub</a>{nav}</div></header>
<main><div class="container">
<figure class="key-visual" style="margin:1.25rem 0 .5rem;"><img src="/assets/og/{og}" alt="{og_title}" width="1200" height="630" loading="eager" decoding="async" style="width:100%;max-width:900px;height:auto;display:block;margin:0 auto;border:1px solid var(--c-border);border-radius:var(--r-md);"></figure>
"""


def footer(lang):
    img = '<img src="/logo.svg" class="footer-logo" alt="" width="16" height="16" aria-hidden="true">'
    if lang == "ja":
        brand = (f'<strong>{img} LLM Data Hub</strong><p>運営: okamoちゃんねる</p>'
                 '<p><a href="/">ホーム</a> · <a href="/pricing/">料金比較</a> · <a href="/calculator/">計算機</a> · '
                 '<a href="/timeline/">年表</a> · <a href="/china-ai/">中国AI</a> · <a href="/glossary/">用語説明</a></p>')
        disc = "⚠️ 料金・仕様は予告なく変動します。契約前に必ず各社公式ページでご確認ください。本サイトは各社と提携していません。"
    else:
        brand = (f'<strong>{img} LLM Data Hub</strong><p>Operated by okamo channel</p>'
                 '<p><a href="/en/">Home</a> · <a href="/en/pricing/">Pricing</a> · <a href="/en/calculator/">Calculator</a> · '
                 '<a href="/en/timeline/">Timeline</a> · <a href="/en/china-ai/">China AI</a> · <a href="/en/glossary/">Glossary</a></p>')
        disc = ("⚠️ Prices and specs change without notice. Always confirm on the provider's official page "
                "before you commit. This site is not affiliated with any provider.")
    return ('</div></main>\n<footer class="site-footer"><div class="footer-inner">'
            f'<div class="footer-brand">{brand}</div>'
            f'<p class="footer-disclaimer">{disc}</p></div></footer>\n</body>\n</html>\n')


def build_ja():
    t = []
    t.append(head("ja",
        "GLM 5.3 Flash 料金・性能・仕様【Z.ai】",
        "Z.ai（智譜）GLM 5.3 Flashの料金（入力$0.15・出力$0.50／100万トークン）・仕様（1Mコンテキスト・128K出力・320B MoE・オープンウェイト）・公式ベンチマークと、2026-11-23公開のGLM-5.4までを一次情報で整理。",
        "GLM 5.3 Flash — Z.aiの低コスト・マルチモーダルモデル",
        "GLM 5.3 Flashの料金・性能・仕様と、シリーズ最新のGLM-5.4までの位置づけを一次情報で整理。"))
    t.append(f'''<div class="section" style="padding-bottom:0;">
<div class="glm-hero">
<h1>GLM 5.3 <span>Flash</span> 料金・性能・仕様</h1>
<p class="lead">Z.ai（智譜）の低コスト・ネイティブマルチモーダルモデル。320B MoE（18B active）で1Mコンテキスト、オープンウェイト。2026-11-23には後継のフラッグシップ <strong>GLM-5.4</strong> が公開された。</p>
<div class="quick-stats">
  <div class="stat"><div class="val">$0.15</div><div class="lbl">入力 / 1Mトークン</div></div>
  <div class="stat"><div class="val">$0.50</div><div class="lbl">出力 / 1Mトークン</div></div>
  <div class="stat"><div class="val">1M</div><div class="lbl">コンテキスト</div></div>
  <div class="stat"><div class="val">2026-08-26</div><div class="lbl">公開日</div></div>
</div>
</div>
<p class="updated-bar" style="margin-top:1.25rem;"><span class="dot">●</span>最終更新: <time datetime="{TODAY_ISO}">{TODAY_JA}</time> ｜ 料金・仕様の確認日: {TODAY_JA} ｜ 出典: <a href="https://docs.z.ai/guides/overview/pricing" target="_blank" rel="noopener">Z.ai公式料金</a> · <a href="https://z.ai/blog/glm-5.4" target="_blank" rel="noopener">GLM-5.4 公式ブログ</a> · <a href="https://z.ai/blog/glm-5.3-flash" target="_blank" rel="noopener">GLM-5.3-Flash 公式ブログ</a></p>
<nav class="toc" aria-label="目次">
<p class="toc-title">目次</p>
<ol>
  <li><a href="#pricing-h">料金（USD / 100万トークン）</a></li>
  <li><a href="#glm54-h">GLM-5.4（2026-11-23公開の最新モデル）</a></li>
  <li><a href="#spec-h">GLM-5.3-Flash の仕様</a></li>
  <li><a href="#perf-h">性能（Z.ai公式の自己公表値）</a></li>
  <li><a href="#compare-h">競合モデルとの料金比較</a></li>
  <li><a href="#choice-h">GLMシリーズの位置づけ（現行／旧版）</a></li>
</ol>
</nav>
</div>

<section class="section" style="padding-top:0;" aria-labelledby="pricing-h">
<h2 class="section-title" id="pricing-h">料金（USD / 100万トークン）</h2>
<p class="section-sub">Z.ai公式料金ページ（docs.z.ai）で{TODAY_JA}に確認。キャッシュ保存は「期間限定で無料」。</p>
<div class="table-wrap"><table>
<thead><tr><th>モデル</th><th class="num">入力</th><th class="num">キャッシュ入力</th><th class="num">出力</th><th>備考</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.3-Flash</td><td class="price num">$0.15</td><td class="price num">$0.03</td><td class="price num">$0.50</td><td>本ページの対象。低コスト主力</td></tr>
<tr><td class="model-name">GLM-5.3-FlashX</td><td class="price num">$0.37</td><td class="price num">$0.075</td><td class="price num">$1.25</td><td>高速版。Coding Plan対象外</td></tr>
<tr><td class="model-name">GLM-5.3</td><td class="price num">$1.40</td><td class="price num">$0.26</td><td class="price num">$4.40</td><td>上位推論（旧版）</td></tr>
<tr><td class="model-name">GLM-5.2</td><td class="price num">$1.40</td><td class="price num">$0.26</td><td class="price num">$4.40</td><td>前世代（旧版）</td></tr>
</tbody></table></div>
<div class="thinking-note"><strong>価格の履歴:</strong> 導入時の50%オフ（入力$0.075・出力$0.25）は2026-09-09 24:00（UTC+8）で終了し、現在はlist価格（$0.15／$0.50）が適用される。</div>
<div class="thinking-note"><strong>thinkingは常時有効:</strong> <code>thinking.type</code> は <code>enabled</code> のみで無効化できない。推論トークンも出力として課金されるため、単純なタスクでもコストが膨らむ点に注意（推奨は <code>reasoning_effort: max</code> / <code>temperature: 1</code>）。</div>
<p class="source-note">一次情報: <a href="https://docs.z.ai/guides/overview/pricing" target="_blank" rel="noopener">docs.z.ai/guides/overview/pricing</a>（{TODAY_JA}確認）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="glm54-h">
<h2 class="section-title" id="glm54-h">GLM-5.4（2026-11-23公開の最新モデル）<span class="new-tag">New</span></h2>
<p>Z.aiは2026-11-23、GLMシリーズの最新フラッグシップ <strong>GLM-5.4</strong> を公開した。Transformerの層ブロックを複数回ループさせる <strong>Loop Transformer</strong> を採用した最初のモデルで、パラメータ数を増やさずに推論を深くする。GLM-5ベースの28層を2回ループさせる構成で、750B規模のベースながら2T〜3Tパラメータ級の知能に相当するとしている。コンテキストは1Mトークン。</p>
<p>Z.aiはこれを「Generalized Coding」の起点と位置づけ、コーディングを土台に幅広いタスクへ広げる方向を示した。一方で「長時間の“マラソン思考”ループに陥ることがある」とも明記しており、精度と引き換えにレイテンシと出力トークンが増えやすい。</p>
<p><strong>料金の扱い:</strong> docs.z.aiの料金表には{TODAY_JA}時点でGLM-5.4の単価が掲載されていない。現時点の利用経路は <strong>GLM Coding Plan</strong> と chat.z.ai で、APIは公式ブログで「Coming Soon」と案内されている（単価は未掲載）。公開され次第、この表と<a href="/pricing/">料金比較ページ</a>に反映する。</p>
<div class="table-wrap"><table>
<thead><tr><th>項目</th><th>内容</th></tr></thead>
<tbody>
<tr><td class="model-name">公開日</td><td>2026-11-23</td></tr>
<tr><td class="model-name">アーキテクチャ</td><td>Loop Transformer（GLM-5の28層を2回ループ）</td></tr>
<tr><td class="model-name">規模</td><td>750Bベース（2T〜3T相当とZ.aiが主張）</td></tr>
<tr><td class="model-name">コンテキスト</td><td>1Mトークン</td></tr>
<tr><td class="model-name">API単価</td><td>未掲載（{TODAY_JA}時点・APIは「Coming Soon」案内）</td></tr>
<tr><td class="model-name">利用経路</td><td>GLM Coding Plan・chat.z.ai（APIはComing Soon）</td></tr>
</tbody></table></div>
<p class="source-note">出典: <a href="https://z.ai/blog/glm-5.4" target="_blank" rel="noopener">Z.ai公式ブログ「GLM-5.4」</a> · <a href="https://docs.z.ai/guides/llm/glm-5.4" target="_blank" rel="noopener">GLM-5.4 モデルドキュメント</a>（{TODAY_JA}確認）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="spec-h">
<h2 class="section-title" id="spec-h">GLM-5.3-Flash の仕様</h2>
<div class="spec-grid">
  <div class="spec-item"><div class="spec-label">公開日</div><div class="spec-value">2026-08-26</div></div>
  <div class="spec-item"><div class="spec-label">モデルID</div><div class="spec-value">glm-5.3-flash</div></div>
  <div class="spec-item"><div class="spec-label">コンテキスト</div><div class="spec-value">1M tokens</div></div>
  <div class="spec-item"><div class="spec-label">最大出力</div><div class="spec-value">128K tokens</div></div>
  <div class="spec-item"><div class="spec-label">パラメータ</div><div class="spec-value">320B total / 18B active</div></div>
  <div class="spec-item"><div class="spec-label">入力</div><div class="spec-value">テキスト・画像・動画・ファイル</div></div>
  <div class="spec-item"><div class="spec-label">アーキテクチャ</div><div class="spec-value">スパース＋線形Attention</div></div>
  <div class="spec-item"><div class="spec-label">配布</div><div class="spec-value">オープンウェイト（HuggingFace）</div></div>
</div>
<p class="source-note">出典: <a href="https://docs.z.ai/guides/vlm/glm-5.3-flash" target="_blank" rel="noopener">Z.ai: GLM-5.3-Flash</a> · <a href="https://huggingface.co/zai-org/GLM-5.3-Flash" target="_blank" rel="noopener">HuggingFace: zai-org/GLM-5.3-Flash</a></p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="perf-h">
<h2 class="section-title" id="perf-h">性能（Z.ai公式の自己公表値）</h2>
<p class="section-sub">2026-08-26の公式ブログの自己公表値。独立評価とは差が出る場合がある。</p>
<div class="table-wrap"><table>
<thead><tr><th>指標</th><th class="num">GLM-5.3-Flash</th><th class="num">GLM-5.2</th><th class="num">参考: Claude Opus 4.8</th></tr></thead>
<tbody>
<tr><td class="model-name">DeepSWE v1.1</td><td class="num">63.4</td><td class="num">46.2</td><td class="num">58.0</td></tr>
<tr><td class="model-name">Terminal-Bench 2.1</td><td class="num">84.3</td><td class="num">—</td><td class="num">85.0</td></tr>
<tr><td class="model-name">AutomationBench v1.0.6</td><td class="num">48.8</td><td class="num">26.2</td><td class="num">41.0</td></tr>
<tr><td class="model-name">Z.ai Code Bench v1.0（max effort）</td><td class="num">29.0</td><td class="num">—</td><td class="num">29.5</td></tr>
<tr><td class="model-name">Artificial Analysis Intelligence Index v4.1.1</td><td class="num">57</td><td class="num">—</td><td class="num">—</td></tr>
</tbody></table></div>
<p>主要ベンチマークでGLM-5.2を上回り、GLM-5.3／5.2の約10分の1の価格で提供される。スパース＋線形Attentionのハイブリッドにより、GLM-5.3比でAttention計算を約3.0倍、KVキャッシュを約4.4倍削減し、長文コンテキストの推論コストを下げている。</p>
<p class="source-note">出典: <a href="https://z.ai/blog/glm-5.3-flash" target="_blank" rel="noopener">Z.ai公式ブログ「GLM-5.3-Flash」</a>（{TODAY_JA}確認）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="compare-h">
<h2 class="section-title" id="compare-h">競合モデルとの料金比較</h2>
<p class="section-sub">各社公式の標準テキスト料金（キャッシュなし・USD / 100万トークン）。GLM-5.3-Flashはlist価格。</p>
<div class="table-wrap"><table>
<thead><tr><th>モデル</th><th>提供元</th><th class="num">入力</th><th class="num">出力</th><th>メモ</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.3-Flash</td><td>Zhipu（Z.ai）</td><td class="price num">$0.15</td><td class="price num">$0.50</td><td>基準。マルチモーダル対応</td></tr>
<tr><td class="model-name"><a href="/gpt-5-6-luna/">GPT-5.6 Luna</a></td><td>OpenAI</td><td class="price num">$0.20</td><td class="price num">$1.20</td><td>Flashのほうが入力25%安・出力58%安</td></tr>
<tr><td class="model-name">Gemini 3.1 Flash-Lite</td><td>Google</td><td class="price num">$0.25</td><td class="price num">$1.50</td><td>Flashのほうが入力40%安・出力67%安</td></tr>
<tr><td class="model-name"><a href="/deepseek-v4-1-flash/">DeepSeek V4.1 Flash</a></td><td>DeepSeek</td><td class="price num">$0.15–$0.30</td><td class="price num">$0.60–$1.20</td><td>ピーク／オフピーク制。オフピーク入力は同額</td></tr>
<tr><td class="model-name">MiniMax M3</td><td>MiniMax</td><td class="price num">$0.30</td><td class="price num">$1.20</td><td>Flashのほうが安い</td></tr>
</tbody></table></div>
<p class="source-note">出典: 各社公式料金ページ（{TODAY_JA}確認）。全モデルの一覧は<a href="/pricing/">料金比較ページ</a>、実コストは<a href="/calculator/">トークン計算機</a>で試算できる。</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="choice-h">
<h2 class="section-title" id="choice-h">GLMシリーズの位置づけ（現行／旧版）</h2>
<p class="section-sub">2026-11-24時点。公開日が「—」のモデルは一次情報で日付を確認できていない。</p>
<div class="table-wrap"><table>
<thead><tr><th>モデル</th><th>公開日</th><th>位置づけ</th><th>状態</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.4</td><td>2026-11-23</td><td>フラッグシップ（Loop Transformer・750B）</td><td><span class="st-cur">現行</span></td></tr>
<tr><td class="model-name">GLM-5.3-FlashX</td><td>—</td><td>高速・高スループット</td><td><span class="st-cur">現行</span></td></tr>
<tr><td class="model-name">GLM-5.3-Flash</td><td>2026-08-26</td><td>低コスト主力・マルチモーダル</td><td><span class="st-cur">現行</span></td></tr>
<tr><td class="model-name">GLM-5.3</td><td>—</td><td>上位推論</td><td><span class="st-old">旧版</span></td></tr>
<tr><td class="model-name">GLM-5.2</td><td>—</td><td>前世代・自己ホスト向け</td><td><span class="st-old">旧版</span></td></tr>
</tbody></table></div>
<p>使い分けの基本は、日常のコーディング・エージェント・文書処理をFlash系で回し、最難関の推論だけGLM-5.4／GLM-5.3へエスカレーションする形。GLM-5.4はAPIが「Coming Soon」で単価が未公表のため、コスト試算ではCoding Planの月額を基準にする。</p>
</section>

<section class="section" style="padding-top:0;">
<div class="conclusion">
<h2>まとめ</h2>
<ul>
  <li><strong>料金:</strong> GLM-5.3-Flashは入力$0.15・出力$0.50（100万トークン）。キャッシュ入力は$0.03。</li>
  <li><strong>最新:</strong> 2026-11-23公開のGLM-5.4がシリーズのフラッグシップ。APIはComing Soon（単価未掲載）。</li>
  <li><strong>仕様:</strong> 1Mコンテキスト・128K出力・320B MoE（18B active）・オープンウェイト。</li>
  <li><strong>注意:</strong> thinkingは無効化できず、推論トークンも出力として課金される。</li>
</ul>
</div>
</section>

<div class="tip-box" style="border-left-color:var(--c-red);margin-bottom:2rem;">
<h3>⚠️ 免責事項</h3>
<ul>
  <li>料金はZ.ai公式ページ（docs.z.ai）を{TODAY_JA}に確認したものです。予告なく変動します。契約前に必ず公式ページをご確認ください。</li>
  <li>性能数値はZ.ai公式ブログの自己公表値であり、独立評価と差が出る場合があります。</li>
  <li>本サイトは情報提供目的であり、特定プロバイダーの推薦・代理ではありません。GLM・Z.aiはZhipu AIの商標です。</li>
</ul>
</div>
''')
    t.append(footer("ja"))
    return "".join(t)


def build_en():
    t = []
    t.append(head("en",
        "GLM 5.3 Flash Pricing, Benchmarks and Specs (Z.ai)",
        "Z.ai GLM 5.3 Flash pricing (input $0.15, output $0.50 per 1M tokens), specs (1M context, 128K output, 320B MoE, open weights), official benchmarks, and where GLM-5.4 (released Nov 23, 2026) sits in the lineup.",
        "GLM 5.3 Flash — Z.ai's Low-Cost Multimodal Model",
        "GLM 5.3 Flash pricing, benchmarks and specs, plus how the newest GLM-5.4 fits in the lineup."))
    t.append(f'''<div class="section" style="padding-bottom:0;">
<div class="glm-hero">
<h1>GLM 5.3 <span>Flash</span>: Pricing, Benchmarks, Specs</h1>
<p class="lead">Z.ai's low-cost, natively multimodal model. 320B MoE (18B active), 1M-token context, open weights. On Nov 23, 2026 Z.ai released its successor flagship, <strong>GLM-5.4</strong>.</p>
<div class="quick-stats">
  <div class="stat"><div class="val">$0.15</div><div class="lbl">input / 1M tokens</div></div>
  <div class="stat"><div class="val">$0.50</div><div class="lbl">output / 1M tokens</div></div>
  <div class="stat"><div class="val">1M</div><div class="lbl">context window</div></div>
  <div class="stat"><div class="val">2026-08-26</div><div class="lbl">release date</div></div>
</div>
</div>
<p class="updated-bar" style="margin-top:1.25rem;"><span class="dot">●</span>Last updated: <time datetime="{TODAY_ISO}">{TODAY_EN}</time> | Prices and specs verified {TODAY_EN} | Sources: <a href="https://docs.z.ai/guides/overview/pricing" target="_blank" rel="noopener">Z.ai pricing</a> · <a href="https://z.ai/blog/glm-5.4" target="_blank" rel="noopener">GLM-5.4 announcement</a> · <a href="https://z.ai/blog/glm-5.3-flash" target="_blank" rel="noopener">GLM-5.3-Flash announcement</a></p>
<nav class="toc" aria-label="Contents">
<p class="toc-title">Contents</p>
<ol>
  <li><a href="#pricing-h">Pricing (USD per 1M tokens)</a></li>
  <li><a href="#glm54-h">GLM-5.4 (released Nov 23, 2026)</a></li>
  <li><a href="#spec-h">GLM-5.3-Flash specs</a></li>
  <li><a href="#perf-h">Benchmarks (Z.ai self-reported)</a></li>
  <li><a href="#compare-h">Price comparison</a></li>
  <li><a href="#choice-h">Where each GLM model sits (current / legacy)</a></li>
</ol>
</nav>
</div>

<section class="section" style="padding-top:0;" aria-labelledby="pricing-h">
<h2 class="section-title" id="pricing-h">Pricing (USD per 1M tokens)</h2>
<p class="section-sub">Verified on Z.ai's official pricing page (docs.z.ai) on {TODAY_EN}. Cached-input storage is free for a limited time.</p>
<div class="table-wrap"><table>
<thead><tr><th>Model</th><th class="num">Input</th><th class="num">Cached input</th><th class="num">Output</th><th>Notes</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.3-Flash</td><td class="price num">$0.15</td><td class="price num">$0.03</td><td class="price num">$0.50</td><td>The model on this page. Low-cost workhorse</td></tr>
<tr><td class="model-name">GLM-5.3-FlashX</td><td class="price num">$0.37</td><td class="price num">$0.075</td><td class="price num">$1.25</td><td>Faster variant; not on Coding Plan</td></tr>
<tr><td class="model-name">GLM-5.3</td><td class="price num">$1.40</td><td class="price num">$0.26</td><td class="price num">$4.40</td><td>Higher-end reasoning (legacy)</td></tr>
<tr><td class="model-name">GLM-5.2</td><td class="price num">$1.40</td><td class="price num">$0.26</td><td class="price num">$4.40</td><td>Previous generation (legacy)</td></tr>
</tbody></table></div>
<div class="thinking-note"><strong>Price history:</strong> the 50% launch discount (input $0.075 / output $0.25) ended on 2026-09-09 24:00 (UTC+8). The list price ($0.15 / $0.50) applies now.</div>
<div class="thinking-note"><strong>Thinking is always on:</strong> <code>thinking.type</code> can only be <code>enabled</code> and cannot be disabled. Reasoning tokens are billed as output, so even simple tasks cost more than the headline price suggests (recommended: <code>reasoning_effort: max</code>, <code>temperature: 1</code>).</div>
<p class="source-note">Primary source: <a href="https://docs.z.ai/guides/overview/pricing" target="_blank" rel="noopener">docs.z.ai/guides/overview/pricing</a> (verified {TODAY_EN})</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="glm54-h">
<h2 class="section-title" id="glm54-h">GLM-5.4 (released Nov 23, 2026)<span class="new-tag">New</span></h2>
<p>On Nov 23, 2026 Z.ai released <strong>GLM-5.4</strong>, the newest flagship of the GLM family. It is the first model built on a <strong>Loop Transformer</strong>: a shared block of layers runs for multiple iterations, adding reasoning depth without adding parameters. GLM-5.4 loops 28 layers of the GLM-5 base twice and, at 750B scale, reaches what Z.ai describes as intelligence comparable to 2T–3T parameter models. Context length is 1M tokens.</p>
<p>Z.ai frames it as the start of "Generalized Coding", where code becomes the foundation for a wider range of tasks. The company also notes a limitation: the model "tends to get caught in overly long marathon thinking loops", which trades latency and output tokens for accuracy.</p>
<p><strong>Pricing status:</strong> as of {TODAY_EN} the docs.z.ai pricing table lists no per-token price for GLM-5.4. It is available through the <strong>GLM Coding Plan</strong> and chat.z.ai, and Z.ai's blog lists the API as "Coming Soon". We will add API pricing to this table and to the <a href="/en/pricing/">pricing comparison</a> as soon as Z.ai publishes it.</p>
<div class="table-wrap"><table>
<thead><tr><th>Item</th><th>Detail</th></tr></thead>
<tbody>
<tr><td class="model-name">Release date</td><td>2026-11-23</td></tr>
<tr><td class="model-name">Architecture</td><td>Loop Transformer (28 layers of GLM-5, two iterations)</td></tr>
<tr><td class="model-name">Scale</td><td>750B base (Z.ai claims 2T–3T-class performance)</td></tr>
<tr><td class="model-name">Context</td><td>1M tokens</td></tr>
<tr><td class="model-name">API price</td><td>Not listed in the pricing table (as of {TODAY_EN})</td></tr>
<tr><td class="model-name">Availability</td><td>GLM Coding Plan, chat.z.ai (API: Coming Soon)</td></tr>
</tbody></table></div>
<p class="source-note">Sources: <a href="https://z.ai/blog/glm-5.4" target="_blank" rel="noopener">Z.ai blog: GLM-5.4</a> · <a href="https://docs.z.ai/guides/llm/glm-5.4" target="_blank" rel="noopener">GLM-5.4 model docs</a> (verified {TODAY_EN})</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="spec-h">
<h2 class="section-title" id="spec-h">GLM-5.3-Flash specs</h2>
<div class="spec-grid">
  <div class="spec-item"><div class="spec-label">Release date</div><div class="spec-value">2026-08-26</div></div>
  <div class="spec-item"><div class="spec-label">Model ID</div><div class="spec-value">glm-5.3-flash</div></div>
  <div class="spec-item"><div class="spec-label">Context</div><div class="spec-value">1M tokens</div></div>
  <div class="spec-item"><div class="spec-label">Max output</div><div class="spec-value">128K tokens</div></div>
  <div class="spec-item"><div class="spec-label">Parameters</div><div class="spec-value">320B total / 18B active</div></div>
  <div class="spec-item"><div class="spec-label">Inputs</div><div class="spec-value">Text, image, video, files</div></div>
  <div class="spec-item"><div class="spec-label">Architecture</div><div class="spec-value">Sparse + linear attention</div></div>
  <div class="spec-item"><div class="spec-label">Distribution</div><div class="spec-value">Open weights (HuggingFace)</div></div>
</div>
<p class="source-note">Sources: <a href="https://docs.z.ai/guides/vlm/glm-5.3-flash" target="_blank" rel="noopener">Z.ai: GLM-5.3-Flash</a> · <a href="https://huggingface.co/zai-org/GLM-5.3-Flash" target="_blank" rel="noopener">HuggingFace: zai-org/GLM-5.3-Flash</a></p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="perf-h">
<h2 class="section-title" id="perf-h">Benchmarks (Z.ai self-reported)</h2>
<p class="section-sub">Self-reported in the official blog on 2026-08-26; independent evaluations may differ.</p>
<div class="table-wrap"><table>
<thead><tr><th>Benchmark</th><th class="num">GLM-5.3-Flash</th><th class="num">GLM-5.2</th><th class="num">Reference: Claude Opus 4.8</th></tr></thead>
<tbody>
<tr><td class="model-name">DeepSWE v1.1</td><td class="num">63.4</td><td class="num">46.2</td><td class="num">58.0</td></tr>
<tr><td class="model-name">Terminal-Bench 2.1</td><td class="num">84.3</td><td class="num">—</td><td class="num">85.0</td></tr>
<tr><td class="model-name">AutomationBench v1.0.6</td><td class="num">48.8</td><td class="num">26.2</td><td class="num">41.0</td></tr>
<tr><td class="model-name">Z.ai Code Bench v1.0 (max effort)</td><td class="num">29.0</td><td class="num">—</td><td class="num">29.5</td></tr>
<tr><td class="model-name">Artificial Analysis Intelligence Index v4.1.1</td><td class="num">57</td><td class="num">—</td><td class="num">—</td></tr>
</tbody></table></div>
<p>It beats GLM-5.2 on the main benchmarks while costing about one tenth of GLM-5.3 or GLM-5.2. The sparse + linear attention hybrid cuts attention compute by roughly 3.0x and KV-cache size by roughly 4.4x versus GLM-5.3, which lowers the cost of long-context inference.</p>
<p class="source-note">Source: <a href="https://z.ai/blog/glm-5.3-flash" target="_blank" rel="noopener">Z.ai blog: GLM-5.3-Flash</a> (verified {TODAY_EN})</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="compare-h">
<h2 class="section-title" id="compare-h">Price comparison</h2>
<p class="section-sub">Standard text pricing from each provider's official page (no caching, USD per 1M tokens). GLM-5.3-Flash is at list price.</p>
<div class="table-wrap"><table>
<thead><tr><th>Model</th><th>Provider</th><th class="num">Input</th><th class="num">Output</th><th>Notes</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.3-Flash</td><td>Zhipu (Z.ai)</td><td class="price num">$0.15</td><td class="price num">$0.50</td><td>Baseline. Multimodal</td></tr>
<tr><td class="model-name"><a href="/en/gpt-5-6-luna/">GPT-5.6 Luna</a></td><td>OpenAI</td><td class="price num">$0.20</td><td class="price num">$1.20</td><td>Flash is 25% cheaper on input, 58% on output</td></tr>
<tr><td class="model-name">Gemini 3.1 Flash-Lite</td><td>Google</td><td class="price num">$0.25</td><td class="price num">$1.50</td><td>Flash is 40% cheaper on input, 67% on output</td></tr>
<tr><td class="model-name"><a href="/en/deepseek-v4-1-flash/">DeepSeek V4.1 Flash</a></td><td>DeepSeek</td><td class="price num">$0.15–$0.30</td><td class="price num">$0.60–$1.20</td><td>Peak / off-peak pricing. Off-peak input matches</td></tr>
<tr><td class="model-name">MiniMax M3</td><td>MiniMax</td><td class="price num">$0.30</td><td class="price num">$1.20</td><td>Flash is cheaper</td></tr>
</tbody></table></div>
<p class="source-note">Sources: each provider's official pricing page (verified {TODAY_EN}). See the <a href="/en/pricing/">full pricing comparison</a> and estimate real spend with the <a href="/en/calculator/">token calculator</a>.</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="choice-h">
<h2 class="section-title" id="choice-h">Where each GLM model sits (current / legacy)</h2>
<p class="section-sub">As of 2026-11-24. Models with "—" do not yet have a release date we could confirm in a primary source.</p>
<div class="table-wrap"><table>
<thead><tr><th>Model</th><th>Released</th><th>Position</th><th>Status</th></tr></thead>
<tbody>
<tr><td class="model-name">GLM-5.4</td><td>2026-11-23</td><td>Flagship (Loop Transformer, 750B)</td><td><span class="st-cur">Current</span></td></tr>
<tr><td class="model-name">GLM-5.3-FlashX</td><td>—</td><td>Fast, high throughput</td><td><span class="st-cur">Current</span></td></tr>
<tr><td class="model-name">GLM-5.3-Flash</td><td>2026-08-26</td><td>Low-cost workhorse, multimodal</td><td><span class="st-cur">Current</span></td></tr>
<tr><td class="model-name">GLM-5.3</td><td>—</td><td>Higher-end reasoning</td><td><span class="st-old">Legacy</span></td></tr>
<tr><td class="model-name">GLM-5.2</td><td>—</td><td>Previous generation, self-hosting</td><td><span class="st-old">Legacy</span></td></tr>
</tbody></table></div>
<p>The usual split: run everyday coding, agent and document work on the Flash models and escalate only the hardest reasoning to GLM-5.4 or GLM-5.3. Because GLM-5.4 has no published per-token price yet, base cost estimates on the Coding Plan subscription.</p>
</section>

<section class="section" style="padding-top:0;">
<div class="conclusion">
<h2>Summary</h2>
<ul>
  <li><strong>Price:</strong> GLM-5.3-Flash is $0.15 input / $0.50 output per 1M tokens; cached input is $0.03.</li>
  <li><strong>Newest:</strong> GLM-5.4, released 2026-11-23, is the family flagship; its API price is not published yet.</li>
  <li><strong>Specs:</strong> 1M context, 128K output, 320B MoE (18B active), open weights.</li>
  <li><strong>Watch out:</strong> thinking cannot be disabled, and reasoning tokens are billed as output.</li>
</ul>
</div>
</section>

<div class="tip-box" style="border-left-color:var(--c-red);margin-bottom:2rem;">
<h3>⚠️ Disclaimer</h3>
<ul>
  <li>Prices were verified on Z.ai's official page (docs.z.ai) on {TODAY_EN} and may change without notice. Always check the official page before you commit.</li>
  <li>Benchmark figures are Z.ai's own self-reported numbers and may differ from independent evaluations.</li>
  <li>This site is for information only and is not affiliated with any provider. GLM and Z.ai are trademarks of Zhipu AI.</li>
</ul>
</div>
''')
    t.append(footer("en"))
    return "".join(t)


def main():
    (SITE / "glm-5-3-flash").mkdir(parents=True, exist_ok=True)
    (SITE / "en" / "glm-5-3-flash").mkdir(parents=True, exist_ok=True)
    (SITE / "glm-5-3-flash" / "index.html").write_text(build_ja(), encoding="utf-8")
    (SITE / "en" / "glm-5-3-flash" / "index.html").write_text(build_en(), encoding="utf-8")
    # og_specs に登録（キービジュアルの唯一の真実）
    p = Path("/workspace/data/og_specs.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    d.setdefault("pages", {})
    d["pages"]["glm-5-3-flash/index.html"] = {
        "image": OG_JA, "lang": "ja",
        "kicker": "GLM 5.3 Flash / GLM-5.4",
        "title": "入力 $0.15 / 出力 $0.50",
        "facts": ["100万トークンあたり・USD・キャッシュ入力 $0.03",
                  "1Mコンテキスト・128K出力・320B MoE（18B active）・オープンウェイト",
                  "GLM-5.4（2026-11-23公開）のAPI単価は未掲載"],
        "url": "llm.okamomedia.tokyo/glm-5-3-flash/",
        "generated": TODAY_ISO, "digest": ""}
    d["pages"]["en/glm-5-3-flash/index.html"] = {
        "image": OG_EN, "lang": "en",
        "kicker": "GLM 5.3 Flash / GLM-5.4",
        "title": "$0.15 input / $0.50 output",
        "facts": ["Per 1M tokens, USD; cached input $0.03",
                  "1M context, 128K output, 320B MoE (18B active), open weights",
                  "GLM-5.4 (released Nov 23, 2026): API price not listed"],
        "url": "llm.okamomedia.tokyo/en/glm-5-3-flash/",
        "generated": TODAY_ISO, "digest": ""}
    d["updated"] = TODAY_ISO
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote pages + og_specs")


if __name__ == "__main__":
    main()
