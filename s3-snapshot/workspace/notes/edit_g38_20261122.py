# -*- coding: utf-8 -*-
"""Gemini 3.8 Flash ページ 2026-11-22 更新（料金再検証・状態列・日付・OG）"""
import io, json, os, re, sys

SITE = '/tmp/site'
JA = os.path.join(SITE, 'gemini-3-8-flash', 'index.html')
EN = os.path.join(SITE, 'en', 'gemini-3-8-flash', 'index.html')
TODAY = '2026-11-22'
report = []


def rep(s, old, new, name, count=1):
    if old not in s:
        report.append('MISS %s' % name)
        return s
    n = s.count(old)
    s = s.replace(old, new)
    report.append('OK   %s (%d)' % (name, n))
    return s


# ---------- 共通: head / 日付 ----------
def common(s, lang):
    og = 'ja-gemini-3-8-flash' if lang == 'ja' else 'en-gemini-3-8-flash'
    s = rep(s, 'https://llm.okamomedia.tokyo/assets/og-image.png',
            'https://llm.okamomedia.tokyo/assets/og/%s.png?v=20261122' % og, 'og-image ' + lang)
    s = rep(s, '"dateModified":"2026-09-04"', '"dateModified":"%s"' % TODAY, 'jsonld dateModified ' + lang)
    s = rep(s, '<time datetime="2026-09-04">', '<time datetime="2026-11-22">', 'time tag ' + lang)
    s = s.replace('2026年9月4日</time>', '2026年11月22日</time>')
    s = s.replace('September 4, 2026</time>', 'November 22, 2026</time>')
    s = s.replace('（2026-09-04確認）', '（2026-11-22確認）')
    s = s.replace('（2026-09-04に確認）', '（2026-11-22に確認）')
    s = s.replace('(verified 2026-09-04)', '(verified 2026-11-22)')
    s = s.replace('on 2026-09-04', 'on 2026-11-22')
    s = s.replace('2026-09-04確認', '2026-11-22確認')
    return s


ja = io.open(JA, encoding='utf-8').read()
en = io.open(EN, encoding='utf-8').read()
ja = common(ja, 'ja')
en = common(en, 'en')

# ---------- JA ----------
ja = rep(ja, '【初回$0.75/$3.75】', '【2026年11月版・初回$0.75/$3.75】', 'title ja')
ja = rep(ja,
         'content="Google Gemini 3.8 Flash / 3.8 Flash Cyberの料金（初回$0.75/$3.75 〜12/31 → 標準$1.50/$7.50）',
         'content="Google Gemini 3.8 Flash / 3.8 Flash Cyberの料金（2026年11月22日検証・初回$0.75/$3.75 〜12/31 → 標準$1.50/$7.50）',
         'description ja')
ja = rep(ja, '<li><a href="#pricing-h">料金（初回価格と標準価格の期間表示）</a></li>',
         '<li><a href="#pricing-h">料金（2026年11月版 — 初回価格と標準価格）</a></li>', 'toc ja')
ja = rep(ja, '<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">料金（初回価格と標準価格の期間表示）</h2>',
         '<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">料金（2026年11月版 — 初回価格と標準価格）</h2>',
         'h2 ja')
ja = rep(ja,
         '<p class="section-sub">Google AI公式料金ページ（ai.google.dev）で確認。全額USD/1Mトークン。出力価格にはthinking tokensを含む。</p>',
         '<p class="section-sub">Google AI公式料金ページ（ai.google.dev）を2026年11月22日に再確認。全額USD/1Mトークン。出力価格にはthinking tokensを含む。提供段階は<strong>現行（Current）</strong> — 公式ページは3.8 Flashを「Our most intelligent Flash model」と説明し、3.6 Flashを「previous generation Flash model」と明記。Gemini 4系に&#8220;Flash&#8221;を冠するモデルはなく、Flash系の最新世代は3.8 Flash。</p>',
         'section-sub ja')

OLD_JA_TABLE = '''<div class="table-wrap"><table><thead><tr><th>ティア</th><th>入力</th><th>出力</th><th>キャッシュ入力</th><th>備考</th></tr></thead><tbody>
<tr><td class="model-name">Standard（初回 〜12/31）</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>2026年12月31日まで</td></tr>
<tr><td class="model-name">Standard（標準 1/1〜）</td><td class="price">$1.50</td><td class="price">$7.50</td><td class="price">$0.15</td><td>2027年1月1日以降</td></tr>
<tr><td class="model-name">Batch / Flex（初回 〜12/31）</td><td class="price">$0.375</td><td class="price">$1.875</td><td class="price">$0.0375</td><td>Standardの半額</td></tr>
<tr><td class="model-name">Batch / Flex（標準 1/1〜）</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>2027年1月1日以降。Standardの半額</td></tr>
<tr><td class="model-name">Priority（初回 〜12/31）</td><td class="price">$1.35</td><td class="price">$6.75</td><td class="price">$0.135</td><td>高優先度。Standardの1.8倍</td></tr>
<tr><td class="model-name">Priority（標準 1/1〜）</td><td class="price">$2.70</td><td class="price">$13.50</td><td class="price">$0.27</td><td>2027年1月1日以降。Standardの1.8倍</td></tr>
</tbody></table></div>'''

NEW_JA_TABLE = '''<div class="table-wrap"><table><thead><tr><th>ティア</th><th>状態</th><th>入力</th><th>出力</th><th>キャッシュ入力</th><th>適用期間・備考</th></tr></thead><tbody>
<tr><td class="model-name">Standard</td><td class="st-cell st-cur">現行</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>〜2026年12月31日</td></tr>
<tr><td class="model-name">Standard</td><td class="st-cell st-cur">現行</td><td class="price">$1.50</td><td class="price">$7.50</td><td class="price">$0.15</td><td>2027年1月1日〜</td></tr>
<tr><td class="model-name">Batch（Standardの50%）</td><td class="st-cell st-cur">現行</td><td class="price">$0.375</td><td class="price">$1.875</td><td class="price">$0.0375</td><td>〜2026年12月31日</td></tr>
<tr><td class="model-name">Batch（Standardの50%）</td><td class="st-cell st-cur">現行</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>2027年1月1日〜</td></tr>
<tr><td class="model-name">Priority（Standardの1.8倍）</td><td class="st-cell st-cur">現行</td><td class="price">$1.35</td><td class="price">$6.75</td><td class="price">$0.135</td><td>〜2026年12月31日</td></tr>
<tr><td class="model-name">Priority（Standardの1.8倍）</td><td class="st-cell st-cur">現行</td><td class="price">$2.70</td><td class="price">$13.50</td><td class="price">$0.27</td><td>2027年1月1日〜</td></tr>
<tr><td class="model-name">キャッシュ保存（storage）</td><td class="st-cell st-cur">現行</td><td>—</td><td>—</td><td class="price">$0.50 / 1Mトークン・1時間</td><td>〜2026年12月31日</td></tr>
<tr><td class="model-name">キャッシュ保存（storage）</td><td class="st-cell st-cur">現行</td><td>—</td><td>—</td><td class="price">$1.00 / 1Mトークン・1時間</td><td>2027年1月1日〜</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">※ Batch API は公式ページに「50% cost reduction」と記載。キャッシュ入力単価は入力単価の10%。storage は「1Mトークンあたり1時間ごと」の保存料で、入力単価とは別枠。</p>'''

ja = rep(ja, OLD_JA_TABLE, NEW_JA_TABLE, 'pricing table ja')

ja = rep(ja,
         '🗄️ <strong>キャッシュ保存料金（context caching storage）:</strong> キャッシュしたコンテキストの保存は<strong>2026年12月31日まで $0.50 / 1M tokens / 時間</strong>、<strong>2027年1月1日以降 $1.00 / 1M tokens / 時間</strong>。',
         '🗄️ <strong>キャッシュ保存料金（context caching storage）:</strong> キャッシュしたコンテキストの<strong>保存は「1Mトークンあたり1時間ごと」</strong>に課金される（入力単価とは別枠）。<strong>2026年12月31日まで $0.50 / 1,000,000トークン / 1時間</strong>、<strong>2027年1月1日以降 $1.00 / 1,000,000トークン / 1時間</strong>。<br><span style="font-size:.8rem;">公式原文: &ldquo;$0.50 / 1,000,000 tokens per hour (storage price) through December 31, 2026. $1.00 / 1,000,000 tokens per hour (storage price) starting January 1, 2027.&rdquo;</span>',
         'storage note ja')

ja = rep(ja,
         '<p class="source-note">一次情報: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a> · <a href="https://blog.google/innovation-and-ai/models-and-research/gemini-models/3-8-flash-and-3-8-flash-cyber/" target="_blank" rel="noopener">Googleブログ</a>（2026-11-22確認）</p>',
         '<p class="source-note">一次情報: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a>（Gemini 3.8 Flash 節・2026-11-22取得） · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash" target="_blank" rel="noopener">モデルドキュメント</a> · <a href="https://blog.google/innovation-and-ai/models-and-research/gemini-models/3-8-flash-and-3-8-flash-cyber/" target="_blank" rel="noopener">Googleブログ</a></p>',
         'source-note ja')

ja = rep(ja,
         '<div class="spec-item"><div class="spec-label">モデルID</div><div class="spec-value" style="font-size:.85rem;">gemini-3.8-flash</div></div>',
         '<div class="spec-item"><div class="spec-label">モデルID</div><div class="spec-value" style="font-size:.85rem;">gemini-3.8-flash</div></div>\n  <div class="spec-item"><div class="spec-label">提供段階</div><div class="spec-value">現行（Current）</div></div>',
         'spec status ja')

# ---------- EN ----------
en = rep(en, '[Intro $0.75/$3.75]', '[November 2026 · Intro $0.75/$3.75]', 'title en')
en = rep(en,
         'content="Google Gemini 3.8 Flash / 3.8 Flash Cyber: pricing ($0.75/$3.75 intro thru Dec 31',
         'content="Google Gemini 3.8 Flash / 3.8 Flash Cyber: pricing (verified Nov 22, 2026; $0.75/$3.75 intro thru Dec 31',
         'description en')
en = rep(en, '<li><a href="#pricing-h">Pricing (intro vs. standard)</a></li>',
         '<li><a href="#pricing-h">Pricing (November 2026 — intro vs. standard)</a></li>', 'toc en')
en = rep(en, '<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">Pricing (intro vs. standard)</h2>',
         '<h2 class="section-title" id="pricing-h" style="font-size:1.2rem;">Pricing (November 2026 — intro vs. standard)</h2>',
         'h2 en')
en = rep(en,
         '<p class="section-sub">Verified against Google\'s official pricing page (ai.google.dev). All prices in USD per 1M tokens. Output pricing includes thinking tokens.</p>',
         '<p class="section-sub">Re-verified on the official Google pricing page (ai.google.dev) on November 22, 2026. All prices in USD per 1M tokens; output pricing includes thinking tokens. Availability status: <strong>Current</strong> — the official page calls 3.8 Flash &ldquo;our most intelligent Flash model&rdquo; and labels 3.6 Flash &ldquo;our previous generation Flash model&rdquo;. No Gemini 4 model carries the &ldquo;Flash&rdquo; name, so 3.8 Flash is the latest Flash generation.</p>',
         'section-sub en')

OLD_EN_TABLE = '''<div class="table-wrap"><table><thead><tr><th>Tier</th><th>Input</th><th>Output</th><th>Cached Input</th><th>Notes</th></tr></thead><tbody>
<tr><td class="model-name">Standard (intro, thru 12/31)</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>Through Dec 31, 2026</td></tr>
<tr><td class="model-name">Standard (from 1/1)</td><td class="price">$1.50</td><td class="price">$7.50</td><td class="price">$0.15</td><td>From Jan 1, 2027</td></tr>
<tr><td class="model-name">Batch / Flex (intro, thru 12/31)</td><td class="price">$0.375</td><td class="price">$1.875</td><td class="price">$0.0375</td><td>Half of Standard</td></tr>
<tr><td class="model-name">Batch / Flex (from 1/1)</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>From Jan 1, 2027. Half of Standard</td></tr>
<tr><td class="model-name">Priority (intro, thru 12/31)</td><td class="price">$1.35</td><td class="price">$6.75</td><td class="price">$0.135</td><td>High priority. 1.8× Standard</td></tr>
<tr><td class="model-name">Priority (from 1/1)</td><td class="price">$2.70</td><td class="price">$13.50</td><td class="price">$0.27</td><td>From Jan 1, 2027. 1.8× Standard</td></tr>
</tbody></table></div>'''

NEW_EN_TABLE = '''<div class="table-wrap"><table><thead><tr><th>Tier</th><th>Status</th><th>Input</th><th>Output</th><th>Cached input</th><th>Period / notes</th></tr></thead><tbody>
<tr><td class="model-name">Standard</td><td class="st-cell st-cur">Current</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>Through Dec 31, 2026</td></tr>
<tr><td class="model-name">Standard</td><td class="st-cell st-cur">Current</td><td class="price">$1.50</td><td class="price">$7.50</td><td class="price">$0.15</td><td>From Jan 1, 2027</td></tr>
<tr><td class="model-name">Batch (50% of Standard)</td><td class="st-cell st-cur">Current</td><td class="price">$0.375</td><td class="price">$1.875</td><td class="price">$0.0375</td><td>Through Dec 31, 2026</td></tr>
<tr><td class="model-name">Batch (50% of Standard)</td><td class="st-cell st-cur">Current</td><td class="price">$0.75</td><td class="price">$3.75</td><td class="price">$0.075</td><td>From Jan 1, 2027</td></tr>
<tr><td class="model-name">Priority (1.8× Standard)</td><td class="st-cell st-cur">Current</td><td class="price">$1.35</td><td class="price">$6.75</td><td class="price">$0.135</td><td>Through Dec 31, 2026</td></tr>
<tr><td class="model-name">Priority (1.8× Standard)</td><td class="st-cell st-cur">Current</td><td class="price">$2.70</td><td class="price">$13.50</td><td class="price">$0.27</td><td>From Jan 1, 2027</td></tr>
<tr><td class="model-name">Cache storage</td><td class="st-cell st-cur">Current</td><td>—</td><td>—</td><td class="price">$0.50 / 1M tokens / hour</td><td>Through Dec 31, 2026</td></tr>
<tr><td class="model-name">Cache storage</td><td class="st-cell st-cur">Current</td><td>—</td><td>—</td><td class="price">$1.00 / 1M tokens / hour</td><td>From Jan 1, 2027</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">Batch API is documented as a &ldquo;50% cost reduction&rdquo;. The cached-input rate is 10% of the input rate. Storage is billed <em>per 1M tokens per hour</em>, separately from input tokens.</p>'''

en = rep(en, OLD_EN_TABLE, NEW_EN_TABLE, 'pricing table en')

en = rep(en,
         '🗄️ <strong>Context caching storage:</strong> cached context is stored at <strong>$0.50 / 1M tokens / hour through Dec 31, 2026</strong>, rising to <strong>$1.00 / 1M tokens / hour from Jan 1, 2027</strong>.',
         '🗄️ <strong>Context caching storage:</strong> storing cached context is billed <strong>per 1M tokens per hour</strong>, separately from input tokens: <strong>$0.50 / 1,000,000 tokens per hour through Dec 31, 2026</strong>, rising to <strong>$1.00 / 1,000,000 tokens per hour from Jan 1, 2027</strong>.<br><span style="font-size:.8rem;">Official wording: &ldquo;$0.50 / 1,000,000 tokens per hour (storage price) through December 31, 2026. $1.00 / 1,000,000 tokens per hour (storage price) starting January 1, 2027.&rdquo;</span>',
         'storage note en')

en = rep(en,
         '<p class="source-note">Primary sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a> · <a href="https://blog.google/innovation-and-ai/models-and-research/gemini-models/3-8-flash-and-3-8-flash-cyber/" target="_blank" rel="noopener">Google Blog</a> (verified 2026-11-22)</p>',
         '<p class="source-note">Primary sources: <a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">ai.google.dev/gemini-api/docs/pricing</a> (Gemini 3.8 Flash section, fetched 2026-11-22) · <a href="https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash" target="_blank" rel="noopener">Model docs</a> · <a href="https://blog.google/innovation-and-ai/models-and-research/gemini-models/3-8-flash-and-3-8-flash-cyber/" target="_blank" rel="noopener">Google Blog</a></p>',
         'source-note en')

en = rep(en,
         '<div class="spec-item"><div class="spec-label">Model ID</div><div class="spec-value" style="font-size:.85rem;">gemini-3.8-flash</div></div>',
         '<div class="spec-item"><div class="spec-label">Model ID</div><div class="spec-value" style="font-size:.85rem;">gemini-3.8-flash</div></div>\n  <div class="spec-item"><div class="spec-label">Availability</div><div class="spec-value">Current</div></div>',
         'spec status en')

io.open(JA, 'w', encoding='utf-8').write(ja)
io.open(EN, 'w', encoding='utf-8').write(en)

# ---------- sitemap ----------
sm = io.open(os.path.join(SITE, 'sitemap.xml'), encoding='utf-8').read()
for loc in ('%s/gemini-3-8-flash/' % 'https://llm.okamomedia.tokyo',
            'https://llm.okamomedia.tokyo/en/gemini-3-8-flash/'):
    old = '<loc>%s</loc> <lastmod>2026-09-04</lastmod>' % loc
    report.append('OK   sitemap %s' % loc if old in sm else 'MISS sitemap %s' % loc)
    sm = sm.replace(old, '<loc>%s</loc> <lastmod>%s</lastmod>' % (loc, TODAY))
io.open(os.path.join(SITE, 'sitemap.xml'), 'w', encoding='utf-8').write(sm)

# ---------- facts.json ----------
fav = '/workspace/data/facts.json'
fa = json.load(io.open(fav, encoding='utf-8'))
m = fa['models']['gemini-3-8-flash']
m['status'] = 'current'
QUOTE = ('Input price: $0.75 through December 31, 2026. $1.50 starting January 1, 2027. | '
         'Output price (including thinking tokens): $3.75 through December 31, 2026. $7.50 starting January 1, 2027. | '
         'Context caching price: $0.075 through December 31, 2026. $0.15 starting January 1, 2027. '
         '$0.50 / 1,000,000 tokens per hour (storage price) through December 31, 2026. '
         '$1.00 / 1,000,000 tokens per hour (storage price) starting January 1, 2027.')
srcs = [x for x in m.get('sources', []) if x.get('url') != 'https://ai.google.dev/gemini-api/docs/pricing']
srcs.insert(0, {'url': 'https://ai.google.dev/gemini-api/docs/pricing',
                'fetched_at': TODAY, 'quote': QUOTE})
m['sources'] = srcs
fa['updated'] = TODAY
json.dump(fa, io.open(fav, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
report.append('OK   facts.json gemini-3-8-flash status=current sources=%d' % len(srcs))

# ---------- price-sot.json ----------
psot = '/workspace/data/price-sot.json'
d = json.load(io.open(psot, encoding='utf-8'))
e = d['models']['gemini-3.8-flash']
e['price']['cache_hit_input'] = 0.075
e['price']['cache_hit_input_from_2027_01_01'] = 0.15
e['verified'] = TODAY
if 'https://ai.google.dev/gemini-api/docs/pricing' not in e['sources']:
    e['sources'].insert(0, 'https://ai.google.dev/gemini-api/docs/pricing')
json.dump(d, io.open(psot, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
report.append('OK   price-sot gemini-3.8-flash verified=%s' % TODAY)

# ---------- og_specs.json ----------
OG = '/workspace/data/og_specs.json'
og = json.load(io.open(OG, encoding='utf-8'))
og['pages']['gemini-3-8-flash/index.html'] = {
    "image": "ja-gemini-3-8-flash.png", "lang": "ja", "kicker": "LLM Data Hub",
    "title": "Gemini 3.8 Flash / Cyber",
    "facts": ["入力$0.75／出力$3.75（〜2026-12-31、2027-01-01から$1.50／$7.50）",
              "キャッシュ保存 $0.50／1Mトークン・1時間（1/1から$1.00）",
              "提供段階は現行。3.8 Flash Cyber は Fairwind 限定"],
    "url": "llm.okamomedia.tokyo/gemini-3-8-flash/",
    "generated": TODAY, "digest": ""}
og['pages']['en/gemini-3-8-flash/index.html'] = {
    "image": "en-gemini-3-8-flash.png", "lang": "en", "kicker": "LLM Data Hub",
    "title": "Gemini 3.8 Flash / Cyber",
    "facts": ["$0.75 in / $3.75 out (thru 2026-12-31; $1.50 / $7.50 from 2027-01-01)",
              "Cache storage $0.50 per 1M tokens per hour ($1.00 from Jan 1)",
              "Status: Current. 3.8 Flash Cyber is Fairwind-only"],
    "url": "llm.okamomedia.tokyo/en/gemini-3-8-flash/",
    "generated": TODAY, "digest": ""}
og['updated'] = TODAY
json.dump(og, io.open(OG, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
report.append('OK   og_specs 2 entries added')

print('\n'.join(report))
