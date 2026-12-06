# -*- coding: utf-8 -*-
"""OGカードの「台帳ズレ」を機械で洗う読み取り専用ツール（2026-12-06）。

なぜ:
    2026-12-06、`digest` は **spec 文面のハッシュ** だった。`og_specs.json` を書き換えれば
    digest も一緒に変わるので、「spec と画像がズレている」ことは検出できるが
    「**spec 自体がページ本文／焼かれた文字からズレている**」ことは永久に緑のまま通過する。
    実際その日、GLM のカードに「GLM-5.4のAPI単価はでも未掲載」（日付除去の残骸）、
    `/speech-api-pricing/` の kicker に「2026年11月版」「Nov 2026」、
    6ページに切り詰め「…」が焼かれていた。どれも digest は一致していた。

    同日、Gemini の視認（S10）は `en/china-ai` のカードを「GLM-4」と誤読し、
    存在しないモデル名でカードを疑った。**画像から文字を読む判定は使わない。**

何を見るか（すべて読み取りのみ・LLMコスト0）:
    1. **SVG原本の `<text>` と台帳の文面が一致しているか**（描き直し忘れ・落とした箇条書き）
    2. `burned_sha` / `png_md5`（台帳に記録した実物のハッシュ）との一致
    3. kicker / title / facts / **焼かれた文字** の日付・年月
    4. 切り詰め「…」、日付除去の残骸（"as of" 末尾、"はでも"、"GA 。" 等）
    5. ページ HTML の `?v=` が spec の generated と一致するか
    6. カードに出している $ 金額が、そのページ本文に存在するか

CLI: python3 audit_og_cards.py [--verbose]
"""
import hashlib
import json
import os
import re
import sys

try:                      # strands があればツールとして登録、無ければ CLI 専用
    from strands import tool
except Exception:         # noqa: BLE001
    tool = lambda f: f

OG_SPECS = os.environ.get('OG_SPECS_PATH', '/workspace/data/og_specs.json')
SITE = os.environ.get('SITE_LOCAL_DIR', '/tmp/site')
SVG_DIR = os.environ.get('OG_SVG_DIR', '/workspace/data/og_svg')

DATE_LIKE_RE = re.compile(
    r'20\d{2}\s*(?:年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?|[-/.]\s*\d{1,2}(?:\s*[-/.]\s*\d{1,2})?)'
    r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+20\d{2}'
    r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}'
    r'|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}',
    re.I)
MD_RE = re.compile(r'(?<![\w$-])\d{1,2}-\d{1,2}(?![\w-])')       # 12-01 のような月日（gemini-3-8 は除外）
REMNANT_RE = re.compile(r'(?:as of\s*$|\bas of$|でも未|。\s*。|（\s*）|はでも|\s{2,}。|^\s*[、。・])')


def _load_og_card():
    try:
        import og_card
        return og_card
    except ImportError:
        pass
    for cand in ('/app/og_card.py', os.path.join(os.path.dirname(__file__), '..', 'og_card.py')):
        cand = os.path.abspath(cand)
        if os.path.exists(cand):
            import importlib.util
            spec = importlib.util.spec_from_file_location('og_card', cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def _digest(spec):
    body = "\n".join([spec.get('kicker', ''), spec.get('title', '')] + list(spec.get('facts') or []))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()[:12]


def _md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


@tool
def audit_og_cards(verbose: bool = False) -> str:
    """OGカードが台帳・SVG原本・ページ本文と一致しているかを機械で検査する（LLM不要）。

    **Gemini に画像を読ませる代わりにこれを呼ぶ。** SVGの `<text>` が正で、PNGはその焼き直し。
    """
    og = _load_og_card()
    data = json.load(open(OG_SPECS, encoding='utf-8'))
    pages = data['pages']
    dig_bad, sha_bad, md_bad, date_bad, trunc_bad, remn_bad, wire_bad, num_bad = [], [], [], [], [], [], [], []
    text_bad, drop_bad, missing_svg = [], [], []
    dig_ok = sha_ok = md_ok = 0

    for k, s in sorted(pages.items()):
        if _digest(s) == s.get('digest'):
            dig_ok += 1
        else:
            dig_bad.append(k)

        svg = os.path.join(SVG_DIR, os.path.splitext(s.get('image', ''))[0] + '.svg')
        texts = []
        if og is None:
            problems = []
        elif not os.path.isfile(svg):
            missing_svg.append(k)
            problems = ['SVG原本が無い']
        else:
            texts = og.read_svg_texts(svg)
            problems = og.spec_vs_svg(s, svg)
            sha = hashlib.sha256("\n".join(texts).encode('utf-8')).hexdigest()[:12]
            if s.get('burned_sha'):
                if sha == s['burned_sha']:
                    sha_ok += 1
                else:
                    sha_bad.append('%s: SVGが台帳の記録と違う（差し替え／手編集）' % k)
        if problems:
            text_bad.append('%s: %s' % (k, ' / '.join(problems[:2])))
        if s.get('dropped_facts'):
            drop_bad.append('%s: %s' % (k, ' / '.join(str(x)[:40] for x in s['dropped_facts'])))

        png = os.path.join(SITE, 'assets/og', s.get('image', ''))
        if s.get('png_md5'):
            if os.path.isfile(png) and _md5(png) == s['png_md5']:
                md_ok += 1
            else:
                md_bad.append(k)

        # 焼かれた文字を主対象にする（spec だけ見ると「描いていない」を見逃す）
        # フッターのURLは日付判定の対象外（モデル名の `gemini-3-8` などを月日と誤認する）
        url = s.get('url') or ''
        checked = [t for t in texts if t != url] or [
            s.get('kicker') or '', s.get('title') or ''] + list(s.get('facts') or [])
        for t in checked:
            t = str(t)
            if DATE_LIKE_RE.search(t):
                date_bad.append('%s: %s' % (k, t[:60]))
            elif MD_RE.search(t):
                date_bad.append('%s: %s（月日）' % (k, t[:60]))
            if '…' in t:
                trunc_bad.append('%s: %s' % (k, t[:60]))
            if REMNANT_RE.search(t):
                remn_bad.append('%s: %s' % (k, t[:60]))

        page = os.path.join(SITE, k)
        if not os.path.isfile(page):
            wire_bad.append('%s: ページが無い' % k)
            continue
        html = open(page, encoding='utf-8').read()
        html = re.sub(r'\s+', ' ', html)      # 属性が行折り返しされていても拾う
        ver = str(s.get('generated', '')).replace('-', '')
        if ver:
            for pat, label in ((r'og:image"\s+content="[^"]*?/assets/og/[^"]*"', 'og:image'),
                               (r'<figure class="key-visual".*?</figure>', 'figure.key-visual')):
                m = re.search(pat, html)
                if m and ('?v=%s' % ver) not in m.group(0):
                    wire_bad.append('%s: %s が ?v=%s でない（%s）' % (k, label, ver, m.group(0)[:70]))
        body = re.sub(r'<[^>]+>', ' ', html)
        for n in sorted({x for x in re.findall(r'\$(\d+(?:\.\d+)?)',
                                               ' '.join(str(t) for t in checked))}):
            if not re.search(r'(?<![\d.])' + re.escape(n) + r'(?![\d])', body):
                num_bad.append('%s: $%s が本文に無い' % (k, n))

    total = len(pages)
    out = [
        'OGカード台帳チェック: %d ページ' % total,
        '1) 台帳文面 × SVGの文字: 不一致 %d 件 %s'
        % (len(text_bad), ('→ ' + ', '.join(text_bad[:5])) if text_bad else ''),
        '2) SVG原本なし: %d 件 %s' % (len(missing_svg), ', '.join(missing_svg[:5])),
        '3) burned_sha 一致 %d / 不一致 %d %s'
        % (sha_ok, len(sha_bad), ('→ ' + ', '.join(sha_bad[:3])) if sha_bad else ''),
        '4) png_md5 一致 %d / 不一致 %d %s'
        % (md_ok, len(md_bad), ('→ ' + ', '.join(md_bad[:3])) if md_bad else ''),
        '5) digest 一致 %d / 不一致 %d' % (dig_ok, len(dig_bad)),
        '6) 焼いた日付・年月: %d 件' % len(date_bad),
        '7) 切り詰め「…」: %d 件' % len(trunc_bad),
        '8) 日付除去の残骸: %d 件' % len(remn_bad),
        '9) 入り切らず落とした箇条書き: %d 件 %s'
        % (len(drop_bad), ('→ ' + ', '.join(drop_bad[:3])) if drop_bad else ''),
        '10) ?v= 配線ズレ: %d 件' % len(wire_bad),
        '11) カードの金額が本文に無い: %d 件' % len(num_bad),
    ]
    for label, items in (('台帳×SVG', text_bad), ('日付', date_bad), ('切り詰め', trunc_bad),
                         ('残骸', remn_bad), ('落とした箇条書き', drop_bad),
                         ('配線', wire_bad), ('金額', num_bad)):
        if items and verbose:
            out.append('  [%s]' % label)
            out.extend('   - ' + i for i in items)
    bad = sum(len(x) for x in (dig_bad, sha_bad, md_bad, date_bad, trunc_bad,
                               remn_bad, wire_bad, num_bad, text_bad, drop_bad, missing_svg))
    out.append('ERROR %d 件' % bad if bad else 'ERROR 0（SVG・台帳・本文が一致）')
    return '\n'.join(out)


TOOL = audit_og_cards

if __name__ == '__main__':
    print(audit_og_cards(verbose='--verbose' in sys.argv))
