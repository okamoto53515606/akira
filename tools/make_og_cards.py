# -*- coding: utf-8 -*-
"""台帳 og_specs.json からキービジュアル（1200x630 OGP）を描き直す。

R5（キービジュアルが本文最終更新より古い）で止まったときの恒久対策。

2026-12-01 の修正（2件・どちらもその日のランで実害が出た）:
  1. `paths` が**部分一致**だった。`paths="pricing"` で `image-api-pricing` や
     `jpy-pricing` まで巻き込んで描き直し、意図しないページの `generated` を
     今日に進めた。→ パス**セグメント**の一致に変えた（`--contains` で従来動作）。
  2. 描くだけで `og:image` の `?v=<生成日>` を配線しなかった。描き直した8ページが
     古い `?v=` のままで `check_site_pages` が **ERROR 8** で公開を止め、
     エージェントが ad-hoc の sed で繋いだ。→ `og_card.py --wire` 相当を内蔵した。
  3. **ページの日付を焼いていなかった**（2026-12-01）。同じ日、`/deepseek-v4-1-flash/` の
     カードを Gemini に見せたら「日付は一切焼き込まれていない」→ S10 不一致と判定された。
     → 焼かないことを**方針**にした（焼くとSNSのキャッシュに古い日付が残り、読者に
     古い日付を見せる）。鮮度はHTML側で表明し、古さの検出は R5 が担う。
     したがって「日付が無い」は不一致ではない（S10 もそう書いてある）。

CLI: python3 make_og_cards.py pricing          # /pricing/ と /en/pricing/（完全一致）
     python3 make_og_cards.py --all
     python3 make_og_cards.py --list
     python3 make_og_cards.py --contains pric  # 旧・部分一致（意図して使うときだけ）
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from strands import tool
except Exception:  # strands 不在でも CLI で使えるように
    tool = lambda f: f

OG_SPECS = '/workspace/data/og_specs.json'
SITE = os.environ.get('SITE_LOCAL_DIR', '/tmp/site')
OGDIR = os.path.join(SITE, 'assets', 'og')
FONTDIR = '/tmp/ogfonts'
JST = timezone(timedelta(hours=9))
OG_URL_BASE = 'https://llm.okamomedia.tokyo/assets/og/'

FONT_URLS = {
    'bold': 'https://raw.githubusercontent.com/googlefonts/noto-cjk/main/Sans/SubsetOTF/JP/NotoSansJP-Bold.otf',
    'reg': 'https://raw.githubusercontent.com/googlefonts/noto-cjk/main/Sans/SubsetOTF/JP/NotoSansJP-Regular.otf',
}
W, H = 1200, 630
BG1, BG2, ACC = (10, 18, 30), (18, 44, 58), (16, 148, 140)
TEXT, MUTED = (235, 244, 246), (176, 200, 206)
TOP, BOTTOM = 126, H - 110


def _font(kind, size):
    from PIL import ImageFont
    os.makedirs(FONTDIR, exist_ok=True)
    p = os.path.join(FONTDIR, 'NotoSansJP-%s.otf' % ('Bold' if kind == 'bold' else 'Regular'))
    if not os.path.exists(p) or os.path.getsize(p) < 500000:
        urllib.request.urlretrieve(FONT_URLS[kind], p)
    return ImageFont.truetype(p, size)


def _bg():
    from PIL import Image, ImageDraw
    img = Image.new('RGB', (W, H), BG1)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(BG1[0] + (BG2[0] - BG1[0]) * t),
                                      int(BG1[1] + (BG2[1] - BG1[1]) * t),
                                      int(BG1[2] + (BG2[2] - BG1[2]) * t)))
    d.rectangle([0, 0, 14, H], fill=ACC)
    d.rectangle([70, H - 96, W - 70, H - 94], fill=(40, 80, 86))
    return img, d


def _wrap(d, text, font, maxw):
    out, cur = [], ''
    for ch in text:
        if d.textlength(cur + ch, font=font) <= maxw:
            cur += ch
        else:
            out.append(cur)
            cur = ch
    if cur:
        out.append(cur)
    return out


def _layout(d, title, facts, tsize, fsize):
    tf, ff = _font('bold', tsize), _font('reg', fsize)
    tl = _wrap(d, title, tf, W - 160)
    fl = [_wrap(d, f, ff, W - 200) for f in facts]
    t_lh, f_lh = int(tsize * 1.22), int(fsize * 1.45)
    h = len(tl) * t_lh + 44 + sum(len(x) * f_lh + 8 for x in fl)
    return tl, fl, t_lh, f_lh, h


def _render(spec, out_path):
    img, d = _bg()
    tsize, fsize = 68, 30
    while True:
        tl, fl, t_lh, f_lh, total = _layout(d, spec['title'], spec['facts'], tsize, fsize)
        if TOP + total <= BOTTOM or fsize <= 20:
            break
        tsize -= 2
        fsize -= 1
    d.text((70, 60), spec.get('kicker', 'LLM Data Hub'), font=_font('bold', 34), fill=(120, 214, 206))
    y = TOP
    for ln in tl:
        d.text((70, y), ln, font=_font('bold', tsize), fill=TEXT)
        y += t_lh
    y += 12
    d.rectangle([70, y, 150, y + 6], fill=ACC)
    y += 32
    for lines in fl:
        for i, ln in enumerate(lines):
            d.text((70 if i == 0 else 100, y), ('•  ' if i == 0 else '') + ln,
                   font=_font('reg', fsize), fill=MUTED)
            y += f_lh
        y += 8
    d.text((70, H - 70), spec.get('url', 'llm.okamomedia.tokyo'), font=_font('reg', 28), fill=(110, 146, 152))
    # 2026-12-01: カードに「いつ時点か」（as_of / generated）は**焼かない**。
    # 理由: 画像は SNS 側のキャッシュにURL単位で数日〜数週間残る。日付を焼くと、
    # 取り直されなかったときに**古い日付が読者に見える**（サイトが古く見える）。
    # 鮮度の表明はHTML側（updated-bar / JSON-LD / sitemap・max-age=300）に一本化する。
    # 「画像が本文より古い」の検出は R5（og_specs の as_of/generated と dateModified）が担う。
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    img.save(out_path, 'PNG', optimize=True)
    return tsize, fsize, y


# OGカードに焼いてはいけない「日付・年月」の検出（2026-12-03 追加）。
# なぜ:
#   2026-12-01 に as_of を焼かないようにしたが、**箇条書きの文面**は素通しだった。
#   12-03 のランは /timeline/ のカードに「2025年1月〜2026年11月。」と
#   「GLM-5.4（2026-11-23）」を焼き、okamo から「OG画像に日付を入れないルール
#   だったはず」と指摘された。描画側で as_of を消すだけでは足りない。
# 対象: 2026-11-23 / 2026/11/23 / 2026.11.23 / 2026年11月(23日) / November 2026
# 対象外: GPT-5.6 Sol・V4.1-Flash-1017・$0.75・1.05M・128K・750B
DATE_LIKE_RE = re.compile(
    r'20\d{2}\s*(?:'
    r'年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?'
    r'|[-/.]\s*\d{1,2}(?:\s*[-/.]\s*\d{1,2})?'
    r')'
    r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}'
    r'|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}',
    re.I,
)


def _date_like(spec):
    """カードに焼こうとしている文面のうち、日付・年月を含むものを返す。"""
    out = []
    for t in [spec.get('title') or ''] + list(spec.get('facts') or []):
        if DATE_LIKE_RE.search(str(t)):
            out.append(str(t))
    return out


def _page_key_parts(key):
    """`pricing/index.html` → ['pricing'] / `en/pricing/index.html` → ['en','pricing']"""
    p = key
    if p.endswith('/index.html'):
        p = p[: -len('/index.html')]
    elif p.endswith('.html'):
        p = p[: -len('.html')]
    return [s for s in p.split('/') if s]


def _match_keys(keys, needles, contains=False):
    """パス**セグメント**の一致で絞る（`pricing` が `image-api-pricing` に当たらない）。

    `contains=True` のときだけ従来の部分一致（意図して広く描きたいとき）。
    """
    if contains:
        return [k for k in keys if any(n in k for n in needles)]
    out = []
    for k in keys:
        segs = _page_key_parts(k)
        for n in needles:
            n = n.strip('/ ')
            if not n:
                continue
            n_segs = [s for s in n.split('/') if s]
            if segs == n_segs or k == n or k == n + '/index.html':
                out.append(k)
                break
            # `pricing` は en/pricing も含める（言語ルートは揃って直す）
            if len(n_segs) == 1 and n_segs[0] in segs:
                out.append(k)
                break
    # 重複を落として定義順を保つ
    seen = set()
    return [k for k in out if not (k in seen or seen.add(k))]


def _version(spec):
    return str(spec.get('generated', '')).replace('-', '')


def _wire_page(page, spec):
    """HTMLの og:image / twitter:image / 本文 key-visual を `?v=<generated>` に合わせる。

    2026-11-17 の事故（差し替えたのに古い画像が見える）以来、URLに生成日を入れて
    CDN とブラウザの取り違えを防いでいる。**描いたら同じ呼び出しで配線まで**やる。
    """
    path = os.path.join(SITE, page)
    if not os.path.isfile(path):
        return 'ページが無い'
    with open(path, encoding='utf-8') as fh:
        s = fh.read()
    before = s
    fname = re.escape(spec['image'])
    ver = _version(spec)
    s = re.sub(r'https://llm\.okamomedia\.tokyo/assets/og/%s(\?v=[0-9A-Za-z._-]+)?' % fname,
               '%s%s?v=%s' % (OG_URL_BASE, spec['image'], ver), s)
    s = re.sub(r'"/assets/og/%s(\?v=[0-9A-Za-z._-]+)?"' % fname,
               '"/assets/og/%s?v=%s"' % (spec['image'], ver), s)
    if s == before:
        return '既に ?v=%s' % ver
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(s)
    return 'wire ?v=%s' % ver


def _make_og_cards_impl(paths: str = "", all_pages: bool = False,
                        contains: bool = False) -> str:
    data = json.load(open(OG_SPECS, encoding='utf-8'))
    pages = data['pages']
    keys = list(pages)
    if not all_pages:
        needles = [p.strip() for p in paths.split(',') if p.strip()]
        if not needles:
            return 'no target: paths か all_pages を指定'
        keys = _match_keys(keys, needles, contains=contains)
        if not keys:
            return ('no match: %s（既知のページ: %s）'
                    % (paths, ', '.join(sorted(_page_key_parts(k)[-1] for k in pages))))
    today = datetime.now(JST).date().isoformat()
    lines = []
    for k in keys:
        spec = pages[k]
        bad = _date_like(spec)
        if bad:
            # 日付を焼かない（2026-12-03）。描かずに理由を返す＝黙って描き直さない。
            lines.append('%s -> **描画しませんでした（日付）**: %s ｜ '
                         'カードの title・facts から日付・年月を外し、鮮度はHTML側'
                         '（updated-bar / JSON-LD / sitemap）で表明しろ'
                         % (k, ' ｜ '.join(bad)))
            continue
        out = os.path.join(OGDIR, spec['image'])
        tsize, fsize, y = _render(spec, out)
        spec['generated'] = today
        spec['digest'] = __import__('hashlib').sha256(
            ('\n'.join([spec.get('kicker', ''), spec.get('title', '')] + spec.get('facts', [])))
            .encode('utf-8')).hexdigest()[:12]
        wired = _wire_page(k, spec)
        try:
            size = os.path.getsize(out)
        except OSError:              # 描画に失敗しても配線と台帳更新は続ける
            size = -1
        lines.append('%s -> %s (%d bytes, title=%d, fact=%d, bottom_y=%d) / %s'
                     % (k, spec['image'], size, tsize, fsize, y, wired))
    data['updated'] = today
    json.dump(data, open(OG_SPECS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return '\n'.join(lines) if lines else 'no match'


@tool
def make_og_cards(paths: str = "", all_pages: bool = False) -> str:
    """og_specs.json の仕様からキービジュアルを描き直し、`?v=` まで配線し、generated を今日（JST）に更新する。

    画像に**日付は焼かない**（SNSのキャッシュに古い日付が残るため。鮮度はHTMLで表明する）。

    Args:
        paths: カンマ区切りの**ページパス**（例 "pricing,en/pricing"）。
               パスセグメントの一致で選ぶ（"pricing" は /pricing/ と /en/pricing/ に当たり、
               /image-api-pricing/ には当たらない）。空なら何もしない。
        all_pages: True で全ページを描き直す。
    """
    return _make_og_cards_impl(paths=paths, all_pages=all_pages)


TOOL = make_og_cards

if __name__ == '__main__':
    argv = sys.argv[1:]
    if '--list' in argv:
        print('\n'.join(json.load(open(OG_SPECS, encoding='utf-8'))['pages']))
    else:
        print(_make_og_cards_impl(
            paths=','.join(a for a in argv if not a.startswith('--')),
            all_pages='--all' in argv,
            contains='--contains' in argv))
