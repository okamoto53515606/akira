# -*- coding: utf-8 -*-
"""料金表HTML（日英）へ Google 新3行を挿入し、確認日・注記を今日に揃える。"""
import json, pathlib, re

D = pathlib.Path('/workspace/data')
S = pathlib.Path('/tmp/site')
facts = json.loads((D / 'facts.json').read_text(encoding='utf-8'))
rows = facts['pricing_tables'][2]['rows']
pick = [r for r in rows if ('Nano Banana 3' in r['ja'] or 'Gemini Omni 1.' in r['ja'])]
assert len(pick) == 3, len(pick)

warn = []


def patch(path, lang):
    p = S / path
    h = p.read_text(encoding='utf-8')
    if 'gemini-nano-banana-3' in h:
        warn.append(path + ': 既に行あり（スキップ）')
        return
    i = h.find('Gemini 4 Argon <')
    assert i > 0, path
    k = h.index('</tr>', i) + len('</tr>')
    block = ''.join('\n' + r[lang] for r in pick)
    h = h[:k] + block + h[k:]
    if lang == 'ja':
        h = h.replace('をFirecrawlで直接取得して確認（<strong>2026-12-01 JST</strong>）',
                      'をFirecrawlで直接取得して確認（<strong>2026-12-11 JST</strong>）', 1)
        h = h.replace('2027年1月1日以降は$1.50／$7.50。</strong>',
                      '2027年1月1日以降は$1.50／$7.50。</strong> '
                      '<strong>2026-12-11 の再取得で Nano Banana 3（2026-12-08 GA・画像出力$30/1M＝1K $0.0336／8K $0.3402）と '
                      'Omni 1.2 Flash（2026-11-05 GA・映像出力$12.00/M＝720pで約$0.07/秒）を追加し、Omni 1.1 を旧版に変更した。</strong>', 1)
        h = h.replace('Anthropic = 2026-12-03</strong>（platform.claude.com を本日再取得）／Google（Gemini Live）= 2026-12-03',
                      'Anthropic = 2026-12-03</strong>（platform.claude.com）／Google（Gemini Developer API・Gemini Live）= 2026-12-11（本日再取得）', 1)
    else:
        h = h.replace('fetched and verified via Firecrawl (<strong>2026-12-01 JST</strong>)',
                      'fetched and verified via Firecrawl (<strong>2026-12-11 JST</strong>)', 1)
        h = h.replace('the standard price is $1.50 / $7.50 from January 1, 2027.</strong>',
                      'the standard price is $1.50 / $7.50 from January 1, 2027.</strong> '
                      '<strong>The 2026-12-11 refresh adds Nano Banana 3 (GA 2026-12-08; $30/1M image output, $0.0336 per 1K and '
                      '$0.3402 per 8K image) and Omni 1.2 Flash (GA 2026-11-05; $12.00/M video, about $0.07 per 720p second), '
                      'and marks Omni 1.1 as an older version.</strong>', 1)
        h = h.replace('Anthropic = 2026-12-03**（platform.claude.com re-fetched today）', 'Anthropic = 2026-12-03')
    p.write_text(h, encoding='utf-8')


patch('pricing/index.html', 'ja')
patch('en/pricing/index.html', 'en')

for f in ('pricing/index.html', 'en/pricing/index.html'):
    h = (S / f).read_text(encoding='utf-8')
    m = re.search(r'(料金の最終取得日|Pricing last verified).{0,260}', h, re.S)
    print(f, '->', (m.group(0)[:320] if m else 'NOT FOUND'))
print('WARN', warn)
