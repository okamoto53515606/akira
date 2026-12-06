# -*- coding: utf-8 -*-
"""ページの「日付4点」とページ内更新履歴を、台帳（site_events）に合わせる修復ツール。

なぜ（2026-12-06）:
    `/china-ai/` の料金表に Qwen4-Open-Source の行が入り、`site_events` にも
    「12-06 に china-ai を更新」と記録されたのに、`dateModified` は 11-24、
    ページ内の `#log-h` は 11-21 のままで公開された。
    R1（表示 vs dateModified）は**両方が古いと緑**になるので検出できない。
    page_audit に R16（台帳 vs 日付・履歴）を足したが、検出したあと人手で直すのが重い。

何をするか（決定論的・LLMコスト0）:
    - `dateModified`（JSON-LD）と `.updated-bar` の日付を、そのページの最終イベント日に合わせる
    - `#log-h` の `<ul class="changelog">` に、足りないイベントを新しい順に追記する
    - sitemap.xml の該当URLの `<lastmod>` を同じ日に合わせる
    本文には触らない（事実は既に書かれている前提。日付と履歴だけを合わせる）。

CLI: python3 sync_page_dates.py [--dry] [page ...]
"""
import json
import os
import re
import sys
from datetime import datetime

try:
    from strands import tool
except Exception:                       # noqa: BLE001
    tool = lambda f: f

WORKSPACE = os.environ.get('WORKSPACE_LOCAL_DIR', '/workspace')
SITE = os.environ.get('SITE_LOCAL_DIR', '/tmp/site')
FACTS = os.path.join(WORKSPACE, 'data', 'facts.json')


def _events(facts):
    return facts.get('site_events') or []


def _keys_for(rel):
    slug = rel[:-len('index.html')].strip('/') if rel.endswith('index.html') else rel
    keys = {slug}
    if '/' in slug:
        keys.add(slug.split('/', 1)[1])
    if slug.startswith('en/'):
        keys.add(slug[3:])
    keys.discard('')
    return keys


def _page_date(html):
    m = re.search(r'"dateModified"\s*:\s*"(20\d{2}-\d{2}-\d{2})"', html)
    return m.group(1) if m else None


def _sitemap_update(site, rel, day):
    p = os.path.join(site, 'sitemap.xml')
    if not os.path.isfile(p):
        return False
    s = open(p, encoding='utf-8').read()
    url = 'https://llm.okamomedia.tokyo/' + rel.replace('index.html', '')
    pat = re.compile(r'(<url>\s*<loc>%s</loc>\s*<lastmod>)([^<]*)(</lastmod>)' % re.escape(url))
    new, n = pat.subn(lambda m: m.group(1) + day + m.group(3), s)
    if n and new != s:
        open(p, 'w', encoding='utf-8').write(new)
    return bool(n)


def sync_pages(pages=None, dry=False):
    facts = json.load(open(FACTS, encoding='utf-8'))
    events = _events(facts)
    out = []
    targets = pages or sorted(
        os.path.relpath(os.path.join(dp, 'index.html'), SITE).replace(os.sep, '/')
        for dp, _d, fs in os.walk(SITE) if 'index.html' in fs)
    for rel in targets:
        path = os.path.join(SITE, rel)
        if not os.path.isfile(path):
            out.append('%s: ページが無い' % rel)
            continue
        keys = _keys_for(rel)
        ev = sorted([e for e in events if (e.get('key') or '') in keys],
                    key=lambda e: e.get('date') or '', reverse=True)
        if not ev:
            out.append('%s: 対象イベントなし' % rel)
            continue
        newest = ev[0].get('date') or ''
        html = open(path, encoding='utf-8').read()
        before = html

        # 1) dateModified（JSON-LD）
        cur = _page_date(html)
        if cur and newest > cur:
            html = re.sub(r'("dateModified"\s*:\s*")(20\d{2}-\d{2}-\d{2})(")',
                          lambda m: m.group(1) + newest + m.group(3), html, count=1)

        # 2) .updated-bar の <time datetime> と表示文字
        def _bar(m):
            seg = m.group(0)
            seg = re.sub(r'datetime="20\d{2}-\d{2}-\d{2}"', 'datetime="%s"' % newest, seg)
            seg = re.sub(r'(<time[^>]*>)\s*20\d{2}-\d{2}-\d{2}', r'\g<1>%s' % newest, seg)
            return seg
        html = re.sub(r'<div class="updated-bar"[^>]*>.*?</div>', _bar, html, flags=re.S)

        # 3) #log-h に足りないイベントを追記（新しい順・既存の日付は残す）
        m = re.search(r'(<ul class="changelog">)(.*?)(</ul>)', html, re.S)
        added = 0
        if m:
            have = set(re.findall(r'class="cl-date">(\d{4}-\d{2}-\d{2})', m.group(2)))
            add = [e for e in ev if (e.get('date') or '') not in have]
            if add:
                lis = ''.join(
                    '<li><span class="cl-date">%s</span><span class="cl-text">%s</span></li>'
                    % (e.get('date'),
                       (e.get('en') if rel.startswith('en/') and e.get('en')
                        else e.get('ja') or '').replace('<', '&lt;'))
                    for e in add)
                html = html[:m.start(2)] + lis + m.group(2) + html[m.end(2):]
                added = len(add)

        if html != before:
            if not dry:
                open(path, 'w', encoding='utf-8').write(html)
            sm = _sitemap_update(SITE, rel, newest) if not dry else False
            out.append('%s: %s → %s（履歴+%d%s）' % (rel, cur or '?', newest, added,
                                                    '・sitemap' if sm else ''))
        else:
            out.append('%s: 変更なし（%s）' % (rel, cur or '?'))
    return out


@tool
def sync_page_dates(pages: str = "", dry: bool = False) -> str:
    """ページの dateModified・.updated-bar・#log-h・sitemap lastmod を台帳の最終更新日に揃える。

    本文は変えない（日付と履歴だけ）。R16 が ERROR のときに使う。

    Args:
        pages: カンマ区切りのページ相対パス（例 "china-ai/index.html"）。空なら全ページ。
        dry: True で書き込まずに差分だけ返す。
    """
    ps = [p.strip() for p in pages.split(',') if p.strip()] or None
    return '\n'.join(sync_pages(ps, dry=dry))


TOOL = sync_page_dates

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    print('\n'.join(sync_pages(args or None, dry='--dry' in sys.argv)))
