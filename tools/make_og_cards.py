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

2026-12-05: 描画は `og_card.py` に一本化した（ここにあった背景・折り返し・レイアウトの
   コードは削除）。**SVGが原本**で、PNG はその焼き直し。SVG は `data/og_svg/` に残るので、
    焼かれた文字列を grep / diff で検証できる。

2026-12-08 の修正（「毎朝52枚を描き直す」の廃止）:
  1. `as_of`（本文の最終更新日）を、描画時に**ページの JSON-LD dateModified から**埋める。
     `generated`（描いた日）しか無かったため、12-06 の `--all` で全ページの
     `generated` が当日に揃い、`as_of` を持たない28ページで page_audit R5 が
     永久に緑になっていた（＝キービジュアルが古いままでも誰も止めない）。
  2. 焼いた画像が前回と**バイト一致**なら `generated` を据え置く。中身が変わって
     いないのに `?v=` を動かすと、CDN・ブラウザ・SNSに取り直させるだけ。
     これで `--all` を叩いても「変わったカードだけ」URLが動く。
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

try:
    from strands import tool
except Exception:  # strands 不在でも CLI で使えるように
    tool = lambda f: f

OG_SPECS = os.environ.get('OG_SPECS_PATH', '/workspace/data/og_specs.json')
SITE = os.environ.get('SITE_LOCAL_DIR', '/tmp/site')
OGDIR = os.path.join(SITE, 'assets', 'og')
# SVGの原本。配信しない（SNSはSVGを描かない）が、grep/diffできる形で残す。
SVGDIR = os.environ.get('OG_SVG_DIR', '/workspace/data/og_svg')
JST = timezone(timedelta(hours=9))
OG_URL_BASE = 'https://llm.okamomedia.tokyo/assets/og/'


def _load_og_card():
    """og_card.py（/app にある）を読み込む。無ければ即エラー（黙って別の描画に逃げない）。

    2026-12-05: ここにあった描画コード（背景・折り返し・レイアウト）は削除した。
    同じページをどちらの道具で描いたかで見た目が変わる状態（定数も別だった）を
    やめ、**描画の正は og_card.build_svg / render だけ**にする。
    """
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
    raise RuntimeError('og_card.py が見つからない（/app/og_card.py か ../og_card.py）')


def _render(spec, out_path):
    """SVGを焼いてPNGを出す（原本は `data/og_svg/`）。戻り値は og_card.render のmeta。"""
    og = _load_og_card()
    svg = os.path.join(SVGDIR, os.path.splitext(os.path.basename(out_path))[0] + '.svg')
    return og.render(spec, out_path, svg_path=svg)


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
    """カードに焼こうとしている文面のうち、日付・年月を含むものを返す。

    2026-12-06: `kicker` を見ていなかったので、`/speech-api-pricing/` の
    「2026年11月版」「Nov 2026」が焼かれたまま公開された。描画前に止める。
    """
    out = []
    for t in [spec.get('kicker') or '', spec.get('title') or ''] + list(spec.get('facts') or []):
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


def _page_date(page):
    """そのページの `dateModified`（JSON-LD）。無ければ None。

    2026-12-08 追加。`generated`（描いた日）だけを台帳に置いていたため、
    `make_og_cards --all` を叩くと全ページの `generated` が当日に揃い、
    `as_of` を持たないページでは page_audit R5（キービジュアルの鮮度）が
    **永久に緑**になっていた（12-08 に実際に28ページで起きた）。
    カードが「本文のいつ時点を映しているか」は `as_of` で持つ。
    """
    path = os.path.join(SITE, page)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding='utf-8') as fh:
            html = fh.read()
    except OSError:
        return None
    m = re.search(r'"dateModified"\s*:\s*"(20\d{2}-\d{2}-\d{2})"', html)
    return m.group(1) if m else None


def _md5_of(path):
    try:
        with open(path, 'rb') as fh:
            return __import__('hashlib').md5(fh.read()).hexdigest()
    except OSError:
        return None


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
    s = re.sub(r'https://llm\.okamomedia\.tokyo/assets/og/%s(\?[^"\']*)?' % fname,
               '%s%s?v=%s' % (OG_URL_BASE, spec['image'], ver), s)
    s = re.sub(r'"/assets/og/%s(\?[^"]*)?"' % fname,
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
        before_md5 = _md5_of(out)
        old_digest = spec.get('digest')
        meta = _render(spec, out)
        # 2026-12-08: 出てきた画像が前と**バイト一致**なら `generated` を動かさない。
        #   `?v=` はキャッシュバスターなので、中身が変わっていないのに URL を
        #   変えるのは無駄（CDN・ブラウザ・SNSに取り直させるだけ）。毎朝
        #   `--all` を叩く運用が「静かに全部の ?v= を今日にする」原因だった。
        unchanged = (before_md5 is not None and before_md5 == meta.get('png_md5')
                     and spec.get('burned_sha') == meta.get('burned_sha'))
        if unchanged and spec.get('generated'):
            gen_note = 'generated 据え置き=%s（画素が変わっていない）' % spec['generated']
        else:
            spec['generated'] = today
            gen_note = 'generated=%s' % today
        new_digest = __import__('hashlib').sha256(
            ('\n'.join([spec.get('kicker', ''), spec.get('title', '')] + spec.get('facts', [])))
            .encode('utf-8')).hexdigest()[:12]
        spec['digest'] = new_digest
        # 内容日付（as_of）は「そのカードが本文のいつの時点を映しているか」。
        #   **文面を直したときだけ**ページの dateModified まで進める。文面を変えずに
        #   描き直しただけなら据え置く（据え置けば page_audit R5 が「本文が進んだのに
        #   カードの文面が古い」と言い続ける＝描き直しで緑にしない）。
        page_day = _page_date(k)
        spec_changed = new_digest != old_digest
        if page_day and (spec_changed or not spec.get('as_of')):
            if spec.get('as_of') != page_day:
                gen_note += ' / as_of %s→%s' % (spec.get('as_of') or 'なし', page_day)
                spec['as_of'] = page_day
        elif not spec.get('as_of'):
            gen_note += ' / **as_of 不明**（JSON-LD dateModified が読めない。R5が判定できない）'
        elif not spec_changed and page_day and page_day > str(spec['as_of']):
            gen_note += (' / as_of は %s のまま（本文 %s が進んでいる。'
                         'facts を直してから描き直せ）' % (spec['as_of'], page_day))
        # 2026-12-06: 「実際に焼いた文字」とPNGのmd5を台帳に残す。
        #   digest は spec 文面のハッシュで、「spec と画像が合っているか」は見ていない。
        #   burned_sha / png_md5 があれば、フォント無しで「描き直し忘れ」を検出できる。
        spec['burned'] = meta['burned']
        spec['burned_sha'] = meta['burned_sha']
        spec['png_md5'] = meta['png_md5']
        if meta.get('dropped_facts'):
            spec['dropped_facts'] = meta['dropped_facts']
        else:
            spec.pop('dropped_facts', None)
        wired = _wire_page(k, spec)
        try:
            size = os.path.getsize(out)
        except OSError:              # 描画に失敗しても配線と台帳更新は続ける
            size = -1
        note = (' ｜ 落とした箇条書き %d件（文面を短くしろ）' % len(meta['dropped_facts'])
                if meta.get('dropped_facts') else '')
        lines.append('%s -> %s (%d bytes, title=%d, fact=%d, bottom_y=%d)%s / %s / %s'
                     % (k, spec['image'], size, meta['title_size'], meta['fact_size'],
                        meta['bottom_y'], note, gen_note, wired))
    data['updated'] = today
    json.dump(data, open(OG_SPECS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return '\n'.join(lines) if lines else 'no match'


@tool
def make_og_cards(paths: str = "", all_pages: bool = False) -> str:
    """og_specs.json の仕様からキービジュアルを描き直し、`?v=` まで配線し、generated を今日（JST）に更新する。

    **描き直すのは「本文が変わったページ」だけ**。`--all` を毎朝叩く必要はない
    （2026-12-08 の修正で `audit_og_cards` が `?v=<今日>` を要求しなくなった。
    それまでは毎朝 ERROR 150件を消すために全52枚を描き直していた）。
    画素が前回と一致したページは `generated` を動かさない（`?v=` を無駄に変えない）。

    画像に**日付は焼かない**（SNSのキャッシュに古い日付が残るため。鮮度はHTMLで表明する）。

    Args:
        paths: カンマ区切りの**ページパス**（例 "pricing,en/pricing"）。
               パスセグメントの一致で選ぶ（"pricing" は /pricing/ と /en/pricing/ に当たり、
               /image-api-pricing/ には当たらない）。空なら何もしない。
        all_pages: True で全ページを描き直す（レイアウト変更など全体に効く時だけ）。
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
