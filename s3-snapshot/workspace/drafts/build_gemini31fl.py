# -*- coding: utf-8 -*-
"""Gemini 3.1 Flash-Lite ページ（JA/EN）を 2026-11-28 の一次情報で書き直す。
head（title/description/JSON-LD以外）は温存。bodyのみ再構築。"""
import re, json, pathlib

SITE = pathlib.Path('/tmp/site')
JA = SITE / 'gemini-3-1-flash-lite/index.html'
EN = SITE / 'en/gemini-3-1-flash-lite/index.html'
D = '2026-11-28'

def load(p):
    return p.read_text(encoding='utf-8')

def split_parts(s):
    head, rest = s.split('<body>', 1)
    m = re.search(r'<header class="site-header">.*?</header>', rest, re.S)
    header = m.group(0)
    f = re.search(r'<footer class="site-footer">.*?</footer>', rest, re.S)
    footer = f.group(0)
    return head + '<body>\n', header, footer

def fix_head(head, iso, human_ja=True):
    head = re.sub(r'"dateModified":"[0-9-]+"', '"dateModified":"%s"' % iso, head)
    return head

# ---------------------------------------------------------------- JA body
JA_MAIN = r'''
<section class="hero-flashlite"><div class="container">
  <p class="price-flag">⚡ Gemini 3シリーズ最安 — 入力 $0.25 / 出力 $1.50（USD / 1Mトークン）</p>
  <h1>Gemini 3.1 <span>Flash-Lite</span></h1>
  <p class="lead">Gemini 3シリーズで最も安いテキストモデル（GA / Stable）。ただし世代は<b>旧版</b>で、Flash-Lite系の最新は Gemini 3.5 Flash-Lite（$0.30 / $2.50）。安さを優先するなら3.1、品質を優先するなら3.5以降を選ぶ。</p>
  <p style="margin:.7rem 0 0;"><span style="display:inline-block;background:rgba(250,204,21,.12);border:1px solid rgba(250,204,21,.35);color:var(--c-yellow);font-size:.78rem;font-weight:700;padding:.2rem .7rem;border-radius:100px;">状態: 現行（GA・Stable）／世代は旧版（後継: Gemini 3.5 Flash-Lite）</span></p>
  <div class="quick-stats">
    <div class="stat"><div class="val">$0.25</div><div class="lbl">入力 / 1M tokens</div></div>
    <div class="stat"><div class="val">$1.50</div><div class="lbl">出力 / 1M tokens</div></div>
    <div class="stat"><div class="val">1,048,576</div><div class="lbl">コンテキストウィンドウ</div></div>
    <div class="stat"><div class="val">65,536</div><div class="lbl">最大出力トークン</div></div>
  </div>
</div></section>

<main><div class="container">
<div class="updated-bar" style="margin-top:2rem;"><span class="dot">●</span>最終更新: <time datetime="2026-11-28">2026年11月28日</time> | 出典: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI 料金ページ</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">Gemini 3.1 Flash-Lite モデルページ</a> · <a href="https://ai.google.dev/gemini-api/docs/rate-limits" target="_blank" rel="noopener">レート制限</a> | <a href="/pricing/">料金比較</a> · <a href="/calculator/">計算機</a></div>

<figure class="key-visual" style="margin:1.5rem 0 .5rem;"><img src="/assets/og/ja-gemini-3-1-flash-lite.png?v=20261128" alt="Gemini 3.1 Flash-Lite の料金・仕様・位置づけを1枚にまとめた図" width="1200" height="630" loading="eager" decoding="async" style="width:100%;max-width:900px;height:auto;display:block;margin:0 auto;border:1px solid var(--c-border);border-radius:var(--r-md);"><figcaption style="font-size:.8rem;color:var(--c-muted);text-align:center;margin-top:.6rem;">Gemini 3.1 Flash-Lite の要点（単価・世代・後継モデル）。</figcaption></figure>

<div class="section" style="padding-top:1.25rem;padding-bottom:0;">
  <nav class="toc" aria-label="目次">
    <p class="toc-title">目次</p>
    <ol>
      <li><a href="#pricing-h">料金（公式ページ・2026-11-28確認）</a></li>
      <li><a href="#spec-h">モデル仕様</a></li>
      <li><a href="#perf-h">位置づけ — 旧世代だが単価はFlash-Lite最安</a></li>
      <li><a href="#compare-h">競合・上位モデルとの料金比較</a></li>
      <li><a href="#usecase-h">こんな用途に最適</a></li>
      <li><a href="#choice-h">Gemini シリーズの選び方（2026年11月）</a></li>
    </ol>
  </nav>
</div>

<section class="section" style="padding-top:0;" aria-labelledby="pricing-h">
<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">料金（公式ページ・2026-11-28確認）</h2>
<p class="section-sub">Google AI公式料金ページ（ai.google.dev）の記載をそのまま確認。USD / 1Mトークン。Flash-Liteはコンテキスト長に関わらず一律料金。</p>

<div class="table-wrap"><table><thead><tr><th>ティア</th><th>入力（text/image/video）</th><th>入力（audio）</th><th>キャッシュ読出</th><th>出力（thinking含む）</th><th>根拠</th></tr></thead><tbody>
<tr><td class="model-name">Standard</td><td class="price">$0.25</td><td class="price">$0.50</td><td class="price">$0.025 / $0.05（audio）</td><td class="price">$1.50</td><td>公式ページに明記</td></tr>
<tr><td class="model-name">Batch</td><td class="price">$0.125</td><td class="price">$0.25</td><td class="price">$0.0125 / $0.025</td><td class="price">$0.75</td><td>公式の「Batch API (50% cost reduction)」に基づく計算値</td></tr>
<tr><td class="model-name">Flex</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>公式モデルページに「Flex inference: Supported」とあるが単価は未取得</td></tr>
<tr><td class="model-name">Priority</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>当サイトでは未確認</td><td>公式モデルページに「Priority inference: Supported」とあるが単価は未取得</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">Flex・Priority は公式ページ上でタブ切替になっており、取得した本文にはStandardタブの数値のみが含まれるため金額は掲載しない（推測で埋めない）。</p>

<div class="thinking-note">
  💡 <strong>コンテキストキャッシュの保存料:</strong> キャッシュの読み出しは上表のとおりだが、別途 <strong>$1.00 / 1,000,000 tokens per hour</strong> の保存料がかかる（公式ページ明記）。長いシステムプロンプトを常時使い回す場合は、読み出し単価だけでなく保存時間も試算に入れる。
</div>
<div class="thinking-note" style="border-left-color:var(--c-yellow);">
  ⚠️ <strong>音声入力は2倍:</strong> 音声（audio）入力は $0.50 でテキスト・画像・動画の2倍。文字起こし用途はコスト試算に注意（<a href="/multimodal/">マルチモーダル料金</a>参照）。
</div>
<div class="thinking-note" style="border-left-color:var(--c-green);">
  🧮 <strong>円換算（1ドル=155円で試算）:</strong> 入力 約38.8円 / 出力 約232.5円（いずれも1Mトークンあたり）。為替は目安であり、実際の請求はUSD建て。
</div>

<p style="font-size:.84rem;color:var(--c-muted);"><strong>その他の課金（公式ページ明記）:</strong> Google検索グラウンディングは月5,000リクエストまで無料（Gemini 3以降の全モデルで共有）、以降 $14 / 1,000リクエスト。Googleマップも同様に月5,000リクエスト無料、以降 $14 / 1,000クエリ。無料枠は1日1,500リクエストの上限あり。</p>
<p class="source-note">一次情報: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">モデルページ（Pricing節）</a>（2026-11-28取得）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="spec-h">
<h2 class="section-title" id="spec-h" style="font-size:1.2rem;">モデル仕様</h2>
<div class="spec-grid">
  <div class="spec-item"><div class="spec-label">提供段階</div><div class="spec-value">GA（Stable）</div></div>
  <div class="spec-item"><div class="spec-label">公式の最新更新</div><div class="spec-value">2026年5月</div></div>
  <div class="spec-item"><div class="spec-label">コンテキスト</div><div class="spec-value">1,048,576 tokens</div></div>
  <div class="spec-item"><div class="spec-label">最大出力</div><div class="spec-value">65,536 tokens</div></div>
  <div class="spec-item"><div class="spec-label">入力データ型</div><div class="spec-value">テキスト・画像・動画・音声・PDF</div></div>
  <div class="spec-item"><div class="spec-label">出力</div><div class="spec-value">テキスト</div></div>
  <div class="spec-item"><div class="spec-label">モデルコード</div><div class="spec-value" style="font-size:.85rem;">gemini-3.1-flash-lite</div></div>
  <div class="spec-item"><div class="spec-label">レート上限（TPM）</div><div class="spec-value">10,000,000</div></div>
  <div class="spec-item"><div class="spec-label">対応</div><div class="spec-value" style="font-size:.85rem;">Function calling / Structured outputs / Code execution / File search / URL context / Thinking / Context caching</div></div>
  <div class="spec-item"><div class="spec-label">非対応</div><div class="spec-value" style="font-size:.85rem;">画像生成 / 音声生成 / Live API / Computer use</div></div>
</div>
<p class="source-note">出典: <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">Gemini 3.1 Flash-Lite モデルページ</a> · <a href="https://ai.google.dev/gemini-api/docs/rate-limits" target="_blank" rel="noopener">レート制限（TPM）</a>（2026-11-28取得）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="perf-h">
<h2 class="section-title" id="perf-h" style="font-size:1.2rem;">位置づけ — 旧世代だが単価はFlash-Lite最安</h2>
<p class="section-sub">Googleは本モデルを「翻訳・簡単なデータ処理・高頻度のエージェント処理に最適化した低コストモデル」と説明している。Flash-Lite系の最新は Gemini 3.5 Flash-Lite だが、単価は3.1のほうが安い。</p>
<div class="tip-box">
  <ul>
    <li><strong>公式の位置づけ:</strong> 「a cost-efficient model, optimized for high-volume agentic tasks, translation, and simple data processing」</li>
    <li><strong>世代:</strong> Flash-Lite系の最新は Gemini 3.5 Flash-Lite。3.1は1世代前（Stable提供は継続）</li>
    <li><strong>対 Gemini 3.5 Flash-Lite:</strong> 入力17%安（$0.25 vs $0.30）、出力40%安（$1.50 vs $2.50）</li>
    <li><strong>対 Gemini 3 Flash Preview:</strong> 入力半額（$0.25 vs $0.50）、出力半額（$1.50 vs $3.00）</li>
    <li><strong>強み:</strong> テキスト・画像・動画・音声・PDFの全入力を1モデルで処理でき、コンテキストは約100万トークン</li>
    <li><strong>弱み:</strong> 画像生成・音声生成・Live API・Computer useには非対応。上位Flash（3.6 / 3.8）との推論力差は用途次第で大きい</li>
  </ul>
</div>
<p style="font-size:.84rem;color:var(--c-muted);">※ ベンチマークスコアは本ページでは掲載しない。Googleのモデルカードが公表する数値は世代ごとに更新されるため、比較的新しい世代（<a href="/gemini-3-8-flash/">Gemini 3.8 Flash</a>）のページで扱う。</p>
<p class="source-note">出典: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI 料金ページ（モデル説明・単価）</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">モデルページ</a>（2026-11-28取得）</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="compare-h">
<h2 class="section-title" id="compare-h" style="font-size:1.2rem;">競合・上位モデルとの料金比較</h2>
<p class="section-sub">すべてUSD / 1Mトークン、Standard（通常）料金・テキスト入力。Google各モデルと OpenAI / Anthropic は2026-11-28に各社公式ページで確認した値。</p>
<div class="table-wrap compare-table"><table><thead><tr><th>モデル</th><th>提供元</th><th>入力</th><th>出力</th><th>状態</th><th>備考</th></tr></thead><tbody>
<tr><td class="model-name">Gemini 3.1 Flash-Lite</td><td>Google</td><td class="price">$0.25</td><td class="price">$1.50</td><td>現行（世代は旧版）</td><td>基準。音声入力は$0.50</td></tr>
<tr><td class="model-name">Gemini 3.5 Flash-Lite</td><td>Google</td><td class="price">$0.30</td><td class="price">$2.50</td><td>現行（Flash-Lite系の最新）</td><td>音声入力も$0.30で同単価</td></tr>
<tr><td class="model-name"><a href="/gemini-3-8-flash/">Gemini 3.8 Flash</a></td><td>Google</td><td class="price">$0.75</td><td class="price">$3.75</td><td>現行（上位・最新Flash）</td><td>2026-12-31まで。2027-01-01から$1.50 / $7.50</td></tr>
<tr><td class="model-name">Gemini 3.1 Pro Preview</td><td>Google</td><td class="price">$2.00</td><td class="price">$12.00</td><td>現行（上位）</td><td>200kトークン超は$4.00 / $18.00</td></tr>
<tr><td class="model-name">GPT-6 Luna</td><td>OpenAI</td><td class="price">$0.10</td><td class="price">$0.50</td><td>現行</td><td>Flexは$0.05 / $0.25。3.1 Flash-Liteより安い</td></tr>
<tr><td class="model-name">Claude Haiku 5.5</td><td>Anthropic</td><td class="price">$0.10</td><td class="price">$0.50</td><td>現行</td><td>100kトークン以下の料金。3.1 Flash-Liteより安い</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">※ 単価だけで見ると GPT-6 Luna と Claude Haiku 5.5 が3.1 Flash-Liteより安い。「安いテキストモデル」を選ぶ際は、①音声・PDF・動画入力の有無 ②コンテキスト長 ③出力の質 を並べて判断する。DeepSeek V4.1 Flash（オフピーク $0.15 / $0.60、ピーク $0.30 / $1.20）は<a href="/deepseek-v4-1-flash/">専用ページ</a>を参照。</p>
<p class="source-note">出典: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI 料金ページ</a> · <a href="https://platform.openai.com/docs/pricing" target="_blank" rel="noopener">OpenAI API Pricing</a> · <a href="https://docs.claude.com/en/docs/about-claude/pricing" target="_blank" rel="noopener">Anthropic Pricing</a>（いずれも2026-11-28取得）。全モデルの一覧は<a href="/pricing/">料金比較ページ</a>。</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="usecase-h">
<h2 class="section-title" id="usecase-h" style="font-size:1.2rem;">こんな用途に最適</h2>
<p class="section-sub">高頻度・低コスト・マルチモーダル入力が必要なワークロード。</p>
<div class="use-case-grid">
  <div class="use-case-card"><div class="icon">🌐</div><h4>翻訳・多言語処理</h4><p>チャットやレビュー、サポートチケットの大量翻訳。公式も第一のユースケースとして挙げている。</p></div>
  <div class="use-case-card"><div class="icon">📊</div><h4>データ抽出・分類</h4><p>文書からの構造化データ抽出、分類、ルーティング。Structured outputs対応。</p></div>
  <div class="use-case-card"><div class="icon">🎤</div><h4>文字起こし（ASR）</h4><p>音声を直接入力できるため、別途STTパイプラインを用意せずに済む。音声入力は$0.50。</p></div>
  <div class="use-case-card"><div class="icon">📄</div><h4>PDF・帳票の読み取り</h4><p>PDF入力をネイティブに受け付ける。請求書・申請書の項目抽出など。</p></div>
  <div class="use-case-card"><div class="icon">💻</div><h4>コード補完・簡易レビュー</h4><p>IDE/CIスケールのインライン補完やlint的レビュー。Code executionにも対応。</p></div>
  <div class="use-case-card"><div class="icon">🔄</div><h4>バッチ・夜間処理</h4><p>Batch APIでStandardの50%。大規模データの非同期処理に向く。</p></div>
</div>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="choice-h">
<h2 class="section-title" id="choice-h" style="font-size:1.2rem;">Gemini シリーズの選び方（2026年11月）</h2>
<p class="section-sub">2026-11-28時点の公式料金ページの並びに基づく。USD / 1Mトークン、Standard料金。</p>
<div class="table-wrap"><table><thead><tr><th>モデル</th><th>入力</th><th>出力</th><th>状態</th><th>選ぶべき場面</th></tr></thead><tbody>
<tr><td class="model-name"><a href="/gemini-4-argon/">Gemini 4 Argon / 4 Carbon</a></td><td class="price">$2.00</td><td class="price">$10.00</td><td>現行（最上位・最新世代）</td><td>最難関の推論・長時間のエージェント作業。2026-11-30まで。12-01から$4.00 / $20.00</td></tr>
<tr><td class="model-name"><a href="/gemini-3-8-flash/">Gemini 3.8 Flash</a></td><td class="price">$0.75</td><td class="price">$3.75</td><td>現行（最新Flash）</td><td>速度と品質のバランス。2026-12-31まで、2027-01-01から$1.50 / $7.50</td></tr>
<tr><td class="model-name">Gemini 3.6 Flash</td><td class="price">$0.75</td><td class="price">$3.75</td><td>現行（前世代Flash）</td><td>3.8と同じ単価。乗り換え済みなら3.8でよい</td></tr>
<tr><td class="model-name">Gemini 3.5 Flash-Lite</td><td class="price">$0.30</td><td class="price">$2.50</td><td>現行（Flash-Lite系の最新）</td><td>2026-12-01以降、Gemini 2.5 Flashのリクエストはここへ自動ルーティングされる</td></tr>
<tr><td class="model-name" style="border-left:3px solid var(--c-blue);padding-left:.7rem;">Gemini 3.1 Flash-Lite ⬅</td><td class="price">$0.25</td><td class="price">$1.50</td><td>旧版（後継: 3.5 Flash-Lite）</td><td>単価最優先・大量処理・音声/PDF入力。品質要件が緩いバッチ系</td></tr>
<tr><td class="model-name">Gemini 3.1 Pro Preview</td><td class="price">$2.00</td><td class="price">$12.00</td><td>現行（旧世代Pro）</td><td>200kトークン超の長文処理。新規ならGemini 4系を検討</td></tr>
</tbody></table></div>
<p style="font-size:.84rem;color:var(--c-muted);margin-top:.5rem;">💡 基本戦略: 単価最優先の大量処理は3.1 Flash-Lite、品質が要る本番は3.8 Flash、最難関はGemini 4系へエスカレーション。3.1 Flash-Liteは「安いが旧世代」であることを前提に、出力品質の受け入れ基準を先に決めてから採用する。</p>
</section>

<section class="section" style="padding-top:0;">
<div style="background:var(--c-surface);border:1px solid var(--c-border);border-left:3px solid var(--c-accent);border-radius:var(--r-lg);padding:1.5rem;text-align:center;">
  <h3 style="font-size:1.1rem;margin-bottom:.75rem;">実際のコストを試算する</h3>
  <p style="color:var(--c-muted);font-size:.9rem;margin-bottom:1rem;">Gemini 3.1 Flash-Liteを含む全モデルのトークンコストを一括計算。入力・出力トークン数を入れるだけ。</p>
  <a href="/calculator/" style="display:inline-block;background:var(--c-accent);color:#fff;font-weight:600;padding:.65rem 1.5rem;border-radius:var(--r-md);">🧮 トークン計算機で試算する →</a>
  <p style="margin-top:.8rem;font-size:.82rem;color:var(--c-muted);"><a href="/pricing/">📊 全モデル料金比較</a> · <a href="/gemini-3-8-flash/">⚡ Gemini 3.8 Flash</a> · <a href="/multimodal/">🖼️ マルチモーダル料金</a> · <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">🔗 Google公式料金ページ</a></p>
</div>
</section>

<div class="tip-box" style="border-left-color:var(--c-red);margin-bottom:2rem;">
  <h3>⚠️ 免責事項</h3>
  <ul>
    <li>料金・仕様はGoogle AI公式ページ（ai.google.dev）を2026-11-28に確認したものです。予告なく変動します。契約前に必ず公式ページをご確認ください。</li>
    <li>Flex・Priorityの単価は本日時点で取得できていないため掲載していません。</li>
    <li>本サイトは情報提供目的であり、特定プロバイダーの推薦・代理ではありません。</li>
  </ul>
</div>

</div></main>
'''

# ---------------------------------------------------------------- EN body
EN_MAIN = r'''
<section class="hero-flashlite"><div class="container">
  <p class="price-flag">⚡ Cheapest model in the Gemini 3 series — $0.25 in / $1.50 out (USD per 1M tokens)</p>
  <h1>Gemini 3.1 <span>Flash-Lite</span></h1>
  <p class="lead">The cheapest text model in the Gemini 3 series (GA / Stable). It is now a <b>previous-generation</b> model: the newest Flash-Lite is Gemini 3.5 Flash-Lite ($0.30 / $2.50). Pick 3.1 when unit price comes first, 3.5 or later when quality comes first.</p>
  <p style="margin:.7rem 0 0;"><span style="display:inline-block;background:rgba(250,204,21,.12);border:1px solid rgba(250,204,21,.35);color:var(--c-yellow);font-size:.78rem;font-weight:700;padding:.2rem .7rem;border-radius:100px;">Status: current (GA · Stable) / previous generation (successor: Gemini 3.5 Flash-Lite)</span></p>
  <div class="quick-stats">
    <div class="stat"><div class="val">$0.25</div><div class="lbl">Input / 1M tokens</div></div>
    <div class="stat"><div class="val">$1.50</div><div class="lbl">Output / 1M tokens</div></div>
    <div class="stat"><div class="val">1,048,576</div><div class="lbl">Context window</div></div>
    <div class="stat"><div class="val">65,536</div><div class="lbl">Max output tokens</div></div>
  </div>
</div></section>

<main><div class="container">
<div class="updated-bar" style="margin-top:2rem;"><span class="dot">●</span>Last updated: <time datetime="2026-11-28">November 28, 2026</time> | Sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI Pricing</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">Gemini 3.1 Flash-Lite model page</a> · <a href="https://ai.google.dev/gemini-api/docs/rate-limits" target="_blank" rel="noopener">Rate limits</a> | <a href="/en/pricing/">All Pricing</a> · <a href="/en/calculator/">Calculator</a></div>

<figure class="key-visual" style="margin:1.5rem 0 .5rem;"><img src="/assets/og/en-gemini-3-1-flash-lite.png?v=20261128" alt="Gemini 3.1 Flash-Lite pricing, specs and positioning at a glance" width="1200" height="630" loading="eager" decoding="async" style="width:100%;max-width:900px;height:auto;display:block;margin:0 auto;border:1px solid var(--c-border);border-radius:var(--r-md);"><figcaption style="font-size:.8rem;color:var(--c-muted);text-align:center;margin-top:.6rem;">Gemini 3.1 Flash-Lite at a glance: price, generation, successor.</figcaption></figure>

<div class="section" style="padding-top:1.25rem;padding-bottom:0;">
  <nav class="toc" aria-label="Contents">
    <p class="toc-title">Contents</p>
    <ol>
      <li><a href="#pricing-h">Pricing (official page, checked 2026-11-28)</a></li>
      <li><a href="#spec-h">Model Specifications</a></li>
      <li><a href="#perf-h">Positioning — previous generation, still the cheapest Flash-Lite</a></li>
      <li><a href="#compare-h">Price Comparison with Competitors and Upgrades</a></li>
      <li><a href="#usecase-h">Ideal Use Cases</a></li>
      <li><a href="#choice-h">Which Gemini to Pick (November 2026)</a></li>
    </ol>
  </nav>
</div>

<section class="section" style="padding-top:0;" aria-labelledby="pricing-h">
<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">Pricing (official page, checked 2026-11-28)</h2>
<p class="section-sub">Taken directly from Google's official Gemini Developer API pricing page (ai.google.dev). USD per 1M tokens. Flash-Lite is flat-priced regardless of context length.</p>

<div class="table-wrap"><table><thead><tr><th>Tier</th><th>Input (text/image/video)</th><th>Input (audio)</th><th>Cache read</th><th>Output (incl. thinking)</th><th>Basis</th></tr></thead><tbody>
<tr><td class="model-name">Standard</td><td class="price">$0.25</td><td class="price">$0.50</td><td class="price">$0.025 / $0.05 (audio)</td><td class="price">$1.50</td><td>Stated on the official page</td></tr>
<tr><td class="model-name">Batch</td><td class="price">$0.125</td><td class="price">$0.25</td><td class="price">$0.0125 / $0.025</td><td class="price">$0.75</td><td>Calculated from Google's "Batch API (50% cost reduction)"</td></tr>
<tr><td class="model-name">Flex</td><td>Not verified by us</td><td>Not verified by us</td><td>Not verified by us</td><td>Not verified by us</td><td>Model page says "Flex inference: Supported"; unit price not obtained</td></tr>
<tr><td class="model-name">Priority</td><td>Not verified by us</td><td>Not verified by us</td><td>Not verified by us</td><td>Not verified by us</td><td>Model page says "Priority inference: Supported"; unit price not obtained</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">Flex and Priority are behind tabs on Google's page; the fetched text only contains the Standard tab, so those amounts are omitted rather than guessed.</p>

<div class="thinking-note">
  💡 <strong>Context cache storage:</strong> on top of the read price above, cached context costs <strong>$1.00 per 1,000,000 tokens per hour</strong> to store (stated on the official page). If you keep a large system prompt cached, budget for storage time as well.
</div>
<div class="thinking-note" style="border-left-color:var(--c-yellow);">
  ⚠️ <strong>Audio input costs 2x:</strong> audio input is $0.50, double the text/image/video rate. Watch this for transcription pipelines (see <a href="/en/multimodal/">multimodal pricing</a>).
</div>
<div class="thinking-note" style="border-left-color:var(--c-green);">
  🧮 <strong>Yen reference (at 155 JPY per USD):</strong> about ¥38.8 for input and ¥232.5 for output per 1M tokens. The exchange rate is indicative; billing is in USD.
</div>

<p style="font-size:.84rem;color:var(--c-muted);"><strong>Other charges (stated on the official page):</strong> Grounding with Google Search is free for 5,000 requests per month (shared across all Gemini 3 and newer models), then $14 per 1,000 requests. Google Maps grounding is likewise 5,000 free requests per month, then $14 per 1,000 queries. There is a default daily cap of 1,500 requests per day.</p>
<p class="source-note">Primary sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">model page (Pricing section)</a> — retrieved 2026-11-28.</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="spec-h">
<h2 class="section-title" id="spec-h" style="font-size:1.2rem;">Model Specifications</h2>
<div class="spec-grid">
  <div class="spec-item"><div class="spec-label">Availability</div><div class="spec-value">GA (Stable)</div></div>
  <div class="spec-item"><div class="spec-label">Latest official update</div><div class="spec-value">May 2026</div></div>
  <div class="spec-item"><div class="spec-label">Context window</div><div class="spec-value">1,048,576 tokens</div></div>
  <div class="spec-item"><div class="spec-label">Max output</div><div class="spec-value">65,536 tokens</div></div>
  <div class="spec-item"><div class="spec-label">Input types</div><div class="spec-value">Text, image, video, audio, PDF</div></div>
  <div class="spec-item"><div class="spec-label">Output</div><div class="spec-value">Text</div></div>
  <div class="spec-item"><div class="spec-label">Model code</div><div class="spec-value" style="font-size:.85rem;">gemini-3.1-flash-lite</div></div>
  <div class="spec-item"><div class="spec-label">Rate limit (TPM)</div><div class="spec-value">10,000,000</div></div>
  <div class="spec-item"><div class="spec-label">Supported</div><div class="spec-value" style="font-size:.85rem;">Function calling / Structured outputs / Code execution / File search / URL context / Thinking / Context caching</div></div>
  <div class="spec-item"><div class="spec-label">Not supported</div><div class="spec-value" style="font-size:.85rem;">Image generation / Audio generation / Live API / Computer use</div></div>
</div>
<p class="source-note">Sources: <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">Gemini 3.1 Flash-Lite model page</a> · <a href="https://ai.google.dev/gemini-api/docs/rate-limits" target="_blank" rel="noopener">Rate limits (TPM)</a> — retrieved 2026-11-28.</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="perf-h">
<h2 class="section-title" id="perf-h" style="font-size:1.2rem;">Positioning — previous generation, still the cheapest Flash-Lite</h2>
<p class="section-sub">Google describes the model as "a cost-efficient model, optimized for high-volume agentic tasks, translation, and simple data processing." The newest Flash-Lite is Gemini 3.5 Flash-Lite, but 3.1 is the cheaper of the two.</p>
<div class="tip-box">
  <ul>
    <li><strong>Official positioning:</strong> cost-efficient model for high-volume agentic tasks, translation and simple data processing</li>
    <li><strong>Generation:</strong> one generation behind Gemini 3.5 Flash-Lite; still served as Stable</li>
    <li><strong>vs Gemini 3.5 Flash-Lite:</strong> 17% cheaper input ($0.25 vs $0.30), 40% cheaper output ($1.50 vs $2.50)</li>
    <li><strong>vs Gemini 3 Flash Preview:</strong> half the input price ($0.25 vs $0.50) and half the output price ($1.50 vs $3.00)</li>
    <li><strong>Strength:</strong> text, image, video, audio and PDF inputs in one model, with a ~1M-token context window</li>
    <li><strong>Weakness:</strong> no image generation, audio generation, Live API or computer use; reasoning gap versus 3.6 / 3.8 Flash depends on the task</li>
  </ul>
</div>
<p style="font-size:.84rem;color:var(--c-muted);">Benchmark scores are intentionally not reproduced here. Google republishes model-card numbers per generation, so current figures are covered on the newer page: <a href="/en/gemini-3-8-flash/">Gemini 3.8 Flash</a>.</p>
<p class="source-note">Sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI pricing page (model description and rates)</a> · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite" target="_blank" rel="noopener">model page</a> — retrieved 2026-11-28.</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="compare-h">
<h2 class="section-title" id="compare-h" style="font-size:1.2rem;">Price Comparison with Competitors and Upgrades</h2>
<p class="section-sub">All figures USD per 1M tokens at standard rates with text input. Google, OpenAI and Anthropic rates were checked on each vendor's official page on 2026-11-28.</p>
<div class="table-wrap compare-table"><table><thead><tr><th>Model</th><th>Vendor</th><th>Input</th><th>Output</th><th>Status</th><th>Notes</th></tr></thead><tbody>
<tr><td class="model-name">Gemini 3.1 Flash-Lite</td><td>Google</td><td class="price">$0.25</td><td class="price">$1.50</td><td>Current (previous generation)</td><td>Baseline. Audio input $0.50</td></tr>
<tr><td class="model-name">Gemini 3.5 Flash-Lite</td><td>Google</td><td class="price">$0.30</td><td class="price">$2.50</td><td>Current (newest Flash-Lite)</td><td>Audio input also $0.30</td></tr>
<tr><td class="model-name"><a href="/en/gemini-3-8-flash/">Gemini 3.8 Flash</a></td><td>Google</td><td class="price">$0.75</td><td class="price">$3.75</td><td>Current (higher tier, newest Flash)</td><td>Through 2026-12-31; $1.50 / $7.50 from 2027-01-01</td></tr>
<tr><td class="model-name">Gemini 3.1 Pro Preview</td><td>Google</td><td class="price">$2.00</td><td class="price">$12.00</td><td>Current (higher tier)</td><td>$4.00 / $18.00 above 200k tokens</td></tr>
<tr><td class="model-name">GPT-6 Luna</td><td>OpenAI</td><td class="price">$0.10</td><td class="price">$0.50</td><td>Current</td><td>Flex is $0.05 / $0.25. Cheaper than 3.1 Flash-Lite</td></tr>
<tr><td class="model-name">Claude Haiku 5.5</td><td>Anthropic</td><td class="price">$0.10</td><td class="price">$0.50</td><td>Current</td><td>Rate for prompts up to 100k tokens. Cheaper than 3.1 Flash-Lite</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">On unit price alone, GPT-6 Luna and Claude Haiku 5.5 undercut 3.1 Flash-Lite. When choosing a cheap text model, compare (1) audio / PDF / video input support, (2) context window, and (3) output quality. For DeepSeek V4.1 Flash (off-peak $0.15 / $0.60, peak $0.30 / $1.20) see <a href="/en/deepseek-v4-1-flash/">its page</a>.</p>
<p class="source-note">Sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Google AI pricing</a> · <a href="https://platform.openai.com/docs/pricing" target="_blank" rel="noopener">OpenAI API pricing</a> · <a href="https://docs.claude.com/en/docs/about-claude/pricing" target="_blank" rel="noopener">Anthropic pricing</a> — all retrieved 2026-11-28. Full list: <a href="/en/pricing/">all-model pricing comparison</a>.</p>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="usecase-h">
<h2 class="section-title" id="usecase-h" style="font-size:1.2rem;">Ideal Use Cases</h2>
<p class="section-sub">Workloads that need high frequency, low cost, and multimodal input.</p>
<div class="use-case-grid">
  <div class="use-case-card"><div class="icon">🌐</div><h4>Translation at scale</h4><p>Chat messages, reviews and support tickets. Google lists translation as the first use case.</p></div>
  <div class="use-case-card"><div class="icon">📊</div><h4>Extraction and classification</h4><p>Structured data extraction from documents, labelling and routing. Structured outputs supported.</p></div>
  <div class="use-case-card"><div class="icon">🎤</div><h4>Transcription (ASR)</h4><p>Audio can be passed in directly, so no separate STT pipeline. Audio input costs $0.50.</p></div>
  <div class="use-case-card"><div class="icon">📄</div><h4>PDF and form reading</h4><p>Native PDF input for extracting fields from invoices and applications.</p></div>
  <div class="use-case-card"><div class="icon">💻</div><h4>Code completion and light review</h4><p>Inline completion at IDE/CI scale and lint-style review. Code execution is supported.</p></div>
  <div class="use-case-card"><div class="icon">🔄</div><h4>Batch and overnight jobs</h4><p>The Batch API is 50% of standard. Suited to large asynchronous jobs.</p></div>
</div>
</section>

<section class="section" style="padding-top:0;" aria-labelledby="choice-h">
<h2 class="section-title" id="choice-h" style="font-size:1.2rem;">Which Gemini to Pick (November 2026)</h2>
<p class="section-sub">Based on the order of Google's pricing page as of 2026-11-28. USD per 1M tokens at standard rates.</p>
<div class="table-wrap"><table><thead><tr><th>Model</th><th>Input</th><th>Output</th><th>Status</th><th>Pick it when</th></tr></thead><tbody>
<tr><td class="model-name"><a href="/en/gemini-4-argon/">Gemini 4 Argon / 4 Carbon</a></td><td class="price">$2.00</td><td class="price">$10.00</td><td>Current (top tier, newest generation)</td><td>Hardest reasoning and long-horizon agents. Through 2026-11-30; $4.00 / $20.00 from 12-01</td></tr>
<tr><td class="model-name"><a href="/en/gemini-3-8-flash/">Gemini 3.8 Flash</a></td><td class="price">$0.75</td><td class="price">$3.75</td><td>Current (newest Flash)</td><td>Best speed/quality balance. Through 2026-12-31; $1.50 / $7.50 from 2027-01-01</td></tr>
<tr><td class="model-name">Gemini 3.6 Flash</td><td class="price">$0.75</td><td class="price">$3.75</td><td>Current (previous-generation Flash)</td><td>Same price as 3.8; prefer 3.8 unless already integrated</td></tr>
<tr><td class="model-name">Gemini 3.5 Flash-Lite</td><td class="price">$0.30</td><td class="price">$2.50</td><td>Current (newest Flash-Lite)</td><td>From 2026-12-01, Gemini 2.5 Flash requests are auto-routed here</td></tr>
<tr><td class="model-name" style="border-left:3px solid var(--c-blue);padding-left:.7rem;">Gemini 3.1 Flash-Lite ⬅</td><td class="price">$0.25</td><td class="price">$1.50</td><td>Previous generation (successor: 3.5 Flash-Lite)</td><td>Lowest unit price, high-volume batch work, audio/PDF input with relaxed quality needs</td></tr>
<tr><td class="model-name">Gemini 3.1 Pro Preview</td><td class="price">$2.00</td><td class="price">$12.00</td><td>Current (older Pro)</td><td>Prompts above 200k tokens; for new work consider the Gemini 4 series</td></tr>
</tbody></table></div>
<p style="font-size:.84rem;color:var(--c-muted);margin-top:.5rem;">💡 Rule of thumb: use 3.1 Flash-Lite for price-sensitive bulk work, 3.8 Flash for production quality, and the Gemini 4 series for the hardest tasks. Treat 3.1 Flash-Lite as a cheap but older model — define your quality acceptance bar before adopting it.</p>
</section>

<section class="section" style="padding-top:0;">
<div style="background:var(--c-surface);border:1px solid var(--c-border);border-left:3px solid var(--c-accent);border-radius:var(--r-lg);padding:1.5rem;text-align:center;">
  <h3 style="font-size:1.1rem;margin-bottom:.75rem;">Estimate Your Actual Costs</h3>
  <p style="color:var(--c-muted);font-size:.9rem;margin-bottom:1rem;">Compare token costs across all models, including Gemini 3.1 Flash-Lite. Just enter your input and output token counts.</p>
  <a href="/en/calculator/" style="display:inline-block;background:var(--c-accent);color:#fff;font-weight:600;padding:.65rem 1.5rem;border-radius:var(--r-md);">🧮 Open the token calculator →</a>
  <p style="margin-top:.8rem;font-size:.82rem;color:var(--c-muted);"><a href="/en/pricing/">📊 All-model pricing</a> · <a href="/en/gemini-3-8-flash/">⚡ Gemini 3.8 Flash</a> · <a href="/en/multimodal/">🖼️ Multimodal pricing</a> · <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">🔗 Official Google pricing</a></p>
</div>
</section>

<div class="tip-box" style="border-left-color:var(--c-red);margin-bottom:2rem;">
  <h3>⚠️ Disclaimer</h3>
  <ul>
    <li>Prices and specifications were checked against Google's official Gemini API documentation on 2026-11-28 and may change without notice. Always confirm on the official page before signing a contract.</li>
    <li>Flex and Priority unit prices could not be obtained today, so they are not listed.</li>
    <li>This site is informational only and is not affiliated with any provider.</li>
  </ul>
</div>

</div></main>
'''

for path, main, iso in ((JA, JA_MAIN, D), (EN, EN_MAIN, D)):
    s = load(path)
    head, header, footer = split_parts(s)
    head = fix_head(head, iso)
    path.write_text(head + header + '\n' + main + footer + '\n</body>\n</html>\n', encoding='utf-8')
    print('wrote', path, path.stat().st_size)

# ---------------------------------------------------------------- og_specs
osp = pathlib.Path('/workspace/data/og_specs.json')
spec = json.loads(osp.read_text(encoding='utf-8'))
spec['updated'] = D
spec['pages']['gemini-3-1-flash-lite/index.html'] = {
    "image": "ja-gemini-3-1-flash-lite.png", "lang": "ja",
    "kicker": "Gemini 3.1 Flash-Lite",
    "title": "入力 $0.25 / 出力 $1.50",
    "facts": ["Gemini 3シリーズ最安・GA（Stable）",
              "世代は旧版。Flash-Lite系の最新は 3.5 Flash-Lite（$0.30 / $2.50）",
              "1Mコンテキスト・65,536出力・音声/PDF入力"],
    "url": "llm.okamomedia.tokyo/gemini-3-1-flash-lite/",
    "generated": D, "as_of": D,
}
spec['pages']['en/gemini-3-1-flash-lite/index.html'] = {
    "image": "en-gemini-3-1-flash-lite.png", "lang": "en",
    "kicker": "Gemini 3.1 Flash-Lite",
    "title": "$0.25 in / $1.50 out",
    "facts": ["Cheapest text model in the Gemini 3 series (GA, Stable)",
              "Previous generation: newest Flash-Lite is 3.5 Flash-Lite ($0.30 / $2.50)",
              "1M context · 65,536 output · audio/PDF input"],
    "url": "llm.okamomedia.tokyo/en/gemini-3-1-flash-lite/",
    "generated": D, "as_of": D,
}
osp.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding='utf-8')
print('og_specs updated')

# ---------------------------------------------------------------- sitemap
sm = SITE / 'sitemap.xml'
t = sm.read_text(encoding='utf-8')
for u in ('https://llm.okamomedia.tokyo/gemini-3-1-flash-lite/',
          'https://llm.okamomedia.tokyo/en/gemini-3-1-flash-lite/'):
    pat = re.compile(r'(<url>\s*<loc>' + re.escape(u) + r'</loc>\s*<lastmod>)[0-9-]+(</lastmod>)')
    t, n = pat.subn(lambda m: m.group(1) + D + m.group(2), t)
    print(u, 'lastmod updated:', n)
sm.write_text(t, encoding='utf-8')
