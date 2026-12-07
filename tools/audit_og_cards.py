# -*- coding: utf-8 -*-
"""OGカードの「台帳ズレ」を機械で洗う読み取り専用ツール（2026-12-06 / 12-06 拡張）。

なぜ:
    2026-12-06、`digest` は **spec 文面のハッシュ** だった。`og_specs.json` を書き換えれば
    digest も一緒に変わるので、「spec と画像がズレている」ことは検出できるが
    「**spec 自体がページ本文／焼かれた文字からズレている**」ことは永久に緑のまま通過する。
    実際その日、GLM のカードに「GLM-5.4のAPI単価はでも未掲載」（日付除去の残骸）、
    `/speech-api-pricing/` の kicker に「2026年11月版」「Nov 2026」、
    6ページに切り詰め「…」が焼かれていた。どれも digest は一致していた。

    同日、Gemini の視認（S10）は `en/china-ai` のカードを「GLM-4」と誤読し、
    存在しないモデル名でカードを疑った。**画像から文字を読む判定は使わない。**

2026-12-06 追加（本命）: spec の文面を **ページ本文** と **台帳** の両方向で照合する。
    - spec の title / facts / kicker から金額（$0.15 / ¥155）とモデル名（GPT-6.2 等）を抽出
    - そのページの**公開HTML本文**（ja ページは ja、en ページは en）に実在するか
    - 同じトークンが `facts.json` にも実在するか（台帳を grep するだけでは
      「台帳に無い＝サイトに無い」ではないので、両方向を見る）
    - 日英ペア（`X/index.html` と `en/X/index.html`）で金額・モデル名の集合が一致するか
      ＝**片方だけ直した**を機械で捕まえる

何を見るか（すべて読み取りのみ・LLMコスト0）:
    1. spec の金額 → ページ本文に実在
    2. spec のモデル名 → ページ本文に実在
    3. spec のモデル名 → facts.json に実在
    4. 日英ペアの金額・モデル名の集合一致
    5. SVG原本の `<text>` と台帳の文面が一致（描き直し忘れ・落とした箇条書き）
    6. `burned_sha` / `png_md5`（台帳に記録した実物のハッシュ）
    7. PNG の実寸 1200x630（IHDR を直接読む）
    8. kicker / title / facts / **焼かれた文字** の日付・年月
    9. 切り詰め「…」、日付除去の残骸（"as of" 末尾、"はでも"、"GA 。" 等）
   10. og:image / twitter:image / figure.key-visual の**3点**が `?v=<spec.generated>`
       （2026-12-08 修正。それまでは `?v=<今日>` を要求していた）

2026-12-08 の修正（毎朝 ERROR 150件スタートの廃止）:
    それまでの rule 10 は `?v=` が**その日の日付**であることを要求していた。
    そのため毎朝の自己点検が必ず ERROR 約150件で始まり（前日以前の `?v=` が残るだけ）、
    Akira は「消すためだけに」`make_og_cards --all` を叩いていた。12-08 の実測では
    **52枚の PNG を再描画し、52ページの HTML を書き換え**、そのぶんの金と時間を捨てた。
    さらに `generated` が全ページ当日に揃ったため、`as_of` を持たない28ページで
    page_audit R5（キービジュアルの鮮度）が**永久に緑**になった（静かな緑の再来）。

    正しい意味:
        `?v=` は**キャッシュバスター**であって「今日」ではない。値は `generated`
        （その画像を最後に描いた日）。画像の中身が変わったときだけ動けばよい。
        render_site.py / check_site_pages.py も元から `generated` を見ている
        ＝ここの「今日」だけが他の3本と食い違っていた。

    したがって:
        ・`?v=` != `generated` → ERROR（配線忘れ・手編集。これは本物の不整合）
        ・`generated` がページの dateModified より古い → page_audit R5 の担当
          （カードを描き直すべきかは「本文が変わったか」で決める。日付では決めない）
        ・`as_of` が無い spec は R5 が判定できない → R5 が WARN で名指しする

CLI: python3 audit_og_cards.py [--verbose] [--site DIR] [--workspace DIR] [--allow-stale-v]
     終了コード 0=ERROR 0 / 1=ERROR あり（self_check がこの rc を見る）
     --allow-stale-v は配線ズレを WARN に落とす（従来どおり・緊急時のみ）
"""
import hashlib
import json
import os
import re
import struct
import sys
from datetime import datetime, timedelta, timezone

try:                      # strands があればツールとして登録、無ければ CLI 専用
    from strands import tool
except Exception:         # noqa: BLE001
    tool = lambda f: f

OG_SPECS = os.environ.get('OG_SPECS_PATH', '/workspace/data/og_specs.json')
SITE = os.environ.get('SITE_LOCAL_DIR', '/tmp/site')
SVG_DIR = os.environ.get('OG_SVG_DIR', '/workspace/data/og_svg')
FACTS = os.environ.get('FACTS_PATH', '/workspace/data/facts.json')
JST = timezone(timedelta(hours=9))

DATE_LIKE_RE = re.compile(
    r'20\d{2}\s*(?:年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?|[-/.]\s*\d{1,2}(?:\s*[-/.]\s*\d{1,2})?)'
    r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+20\d{2}'
    r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}'
    r'|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}',
    re.I)
MD_RE = re.compile(r'(?<![\w$-])\d{1,2}-\d{1,2}(?![\w-])')       # 12-01 のような月日（gemini-3-8 は除外）
REMNANT_RE = re.compile(r'(?:as of\s*$|\bas of$|でも未|。\s*。|（\s*）|はでも|\s{2,}。|^\s*[、。・])')

# 金額: $0.15 / $ 0.15 / ¥155（円換算ページ）
MONEY_RE = re.compile(r'[$¥]\s?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:円|ドル)')
# モデル名の候補: **家名（family）をアンカー**にして、版数を含む連なりだけを拾う。
#   こうしないと "LLM Data Hub Gemini 3.8" のように前の語を飲み込む（12-06 の実測）。
#   家名はこのサイトに出るものだけを列挙する（未知の家名は拾えないが、誤検出よりまし）。
FAMILY = (r'GPT|Gemini|Claude|GLM|Qwen|DeepSeek|Kimi|MiniMax|MAI|Muse|Nano Banana'
          r'|Llama|Grok|Mistral|Imagen|Veo|Sora|Flux|FLUX|Seedream|Kling|Whisper|V\d')
MODEL_RE = re.compile(
    r'(?<![\w-])(' + FAMILY + r')'
    r'((?:[ \-\u00b7.]?[A-Za-z0-9][A-Za-z0-9.\-]*){0,4})')
# 家名の**出現位置だけ**を拾う。ここから先を自前で伸ばす。
# （MODEL_RE で一気に飲むと "Qwen3.8-Flash and GLM 5.3" のように次の家名まで
#   消費してしまい、GLM の候補が消える。12-06 の実測）
FAMILY_RE = re.compile(r'(?<![\w-])(' + FAMILY + r')')
CHUNK_RE = re.compile(r'[ \-\u00b7.]?[A-Za-z0-9][A-Za-z0-9.\-]*')
# 版数を含まない固有名（ZDR / ZOA / Batch API 等）は対象にしない（本文と表記が揺れる）。
# 小文字で始まる語（in / per / out / is …）が来たら名前は終わりとみなす。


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


def _png_size(path):
    """PNG の IHDR から (幅, 高さ) を読む（PIL不要・決定論）。"""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(33)
        if head[:8] != b'\x89PNG\r\n\x1a\n':
            return None
        return struct.unpack('>II', head[16:24])
    except OSError:
        return None


def _squash(s):
    """本文照合用の正規化（全角/半角・空白・ダッシュ・中黒の揺れを吸収）。"""
    s = str(s or '').replace('\u00a0', ' ')
    s = re.sub(r'[\u2010-\u2015\u2212]', '-', s)
    s = s.replace('·', '-').replace('•', '-').replace('／', '/').replace('￥', '¥')
    s = s.lower()
    s = re.sub(r'\s*-\s*', '-', s)
    return re.sub(r'\s+', ' ', s).strip()


def _compact(s):
    return _squash(s).replace(' ', '')


def _page_text(path):
    """公開HTMLの本文テキスト（タグ・script/style を落として正規化）。"""
    raw = open(path, encoding='utf-8', errors='ignore').read()
    raw = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', ' ', raw)
    body = re.sub(r'<[^>]+>', ' ', raw)
    body = (body.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
                .replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' '))
    return body


def _ledger_text():
    """facts.json 全体を1本の文字列に（正規化済み＋compact）。無ければ空。"""
    try:
        raw = open(FACTS, encoding='utf-8').read()
    except OSError:
        return '', ''
    try:
        raw = json.dumps(json.loads(raw), ensure_ascii=False)
    except ValueError:
        pass
    return _squash(raw), _compact(raw)


def _core(token):
    """`Gemini 3.8 Flash` → `Gemini 3.8` / `MAI-Voice-2.1-Flash` → `MAI-Voice-2.1`

    版数より後ろ（形容詞・世代名）を落とした「核」。核が本文に在れば、
    spec 側が余分な語を足しているだけ（＝本文と食い違うが名前は実在）と判断する。
    """
    m = re.search(r'\d+(?:\.\d+)*', token)
    return token[:m.end()] if m else token


def _tokens(spec):
    """spec から (金額リスト, モデル名リスト) を抽出する（出現順・重複除去）。

    kicker / title / facts は**別々に**走査する（連結すると文をまたいで
    「MiniMax GLM-5.4」のような合成トークンができる。12-06 の実測）。
    """
    money, names = [], []
    pieces = ([spec.get('kicker') or '', spec.get('title') or '']
              + [str(f) for f in (spec.get('facts') or [])])
    for piece in pieces:
        text = str(piece)
        for m in MONEY_RE.finditer(text):
            num = m.group(1) or m.group(2)
            if num and num not in money:
                money.append(num)
        for m in FAMILY_RE.finditer(text):
            tail = text[m.end():]
            keep, pos, prev_end = [], 0, ''
            for _ in range(4):
                c = CHUNK_RE.match(tail, pos)
                if not c or c.start() != pos:      # 間になにか挟まった → 名前は終わり
                    break
                raw = c.group(0)
                sep = raw[:len(raw) - len(raw.lstrip(' .-\u00b7'))]
                body = raw.lstrip(' .-\u00b7').rstrip('.-')
                # 文末の「.」のあとは別の文（`...-Streaming. Images` を繋がない）
                if prev_end == '.' or not body:
                    break
                # 小文字で始まる語（in / per / out / is …）が来たら名前は終わり
                if not (body[0].isupper() or body[0].isdigit()):
                    break
                keep.append(sep + body)
                prev_end = raw[-1]
                pos = c.end()
            tok = re.sub(r'[ .\u00b7]+$', '', m.group(1) + ''.join(keep)).rstrip('-')
            if len(tok) < 3 or not re.search(r'\d', tok) or not tok[0].isupper():
                continue
            if tok not in names:
                names.append(tok)
    return money, names


def _find_token(token, page_sq, page_cp, ledger_sq, ledger_cp):
    """(本文に実在, 本文に核だけ実在, 台帳に実在, 台帳に核だけ実在) を返す。

    「核」= 版数までで切った名前（`Gemini 3.8 Flash` → `Gemini 3.8`）。
    核すら無い＝その名前はサイトにも台帳にも存在しない（＝ERROR）。
    核はあるがフル文字列が無い＝表記の揺れ・版の追記（＝WARN で足りる）。
    """
    t_sq, t_cp = _squash(token), _compact(token)
    core = _core(token)
    c_sq, c_cp = _squash(core), _compact(core)
    in_page = (t_sq in page_sq) or (t_cp in page_cp)
    core_in_page = in_page or (c_sq in page_sq) or (c_cp in page_cp)
    in_ledger = (t_sq in ledger_sq) or (t_cp in ledger_cp)
    core_in_ledger = in_ledger or (c_sq in ledger_sq) or (c_cp in ledger_cp)
    return in_page, core_in_page, in_ledger, core_in_ledger


def v_wire_errors(key, spec, flat_html):
    """`?v=` 配線の検査（純関数・2026-12-08 に切り出した）。

    期待するのは `?v=<spec.generated>`（その画像を最後に描いた日）。
    **「今日」ではない。** 今日を要求すると、描き直していないページが毎朝 ERROR に
    なり（12-08 の実測で ERROR 約150件）、消すためだけに `make_og_cards --all` で
    全52枚を描き直す羽目になっていた。

    戻り値: (errors, ok_counts, figure_missing)
      errors          … 配線ズレ・タグ欠落（og:image / twitter:image）
      ok_counts       … {'og:image': n, 'twitter:image': n, 'figure.key-visual': n}
      figure_missing  … ヒーローを置かないテンプレート（トップ・更新履歴）→ WARN
    """
    errors, figs = [], []
    ok = {'og:image': 0, 'twitter:image': 0, 'figure.key-visual': 0}
    gen = str(spec.get('generated') or '').strip()
    want_v = '?v=' + gen.replace('-', '') if gen else ''
    if not want_v:
        errors.append('%s: 台帳に generated が無い（?v= を決められない）' % key)
    fname = re.escape(spec.get('image', ''))
    targets = (
        ('og:image', r'og:image"\s+content="[^"]*?/assets/og/%s[^"]*"' % fname),
        ('twitter:image', r'twitter:image"\s+content="[^"]*?/assets/og/%s[^"]*"' % fname),
        ('figure.key-visual', r'<figure class="key-visual".*?</figure>'),
    )
    flat = re.sub(r'\s+', ' ', flat_html or '')
    for label, pat in targets:
        m = re.search(pat, flat)
        if not m:
            # トップ・更新履歴など、ヒーローを置かないテンプレートもある → WARN
            if label == 'figure.key-visual':
                figs.append('%s: %s が無い' % (key, label))
            else:
                errors.append('%s: %s が無い' % (key, label))
            continue
        if not want_v:
            continue                      # generated 不明は上で1件だけ数えた
        seg = m.group(0)
        if label == 'figure.key-visual':
            img = re.search(r'<img[^>]*src="[^"]*"', seg)
            seg = img.group(0) if img else seg
        if want_v not in seg:
            got = re.search(r'\?v=(\d+)?', seg)
            errors.append('%s: %s が %s でない（%s）'
                          % (key, label, want_v, got.group(0) if got else 'なし'))
        else:
            ok[label] += 1
    return errors, ok, figs


def _audit(specs_path=None, site_dir=None, svg_dir=None, facts_path=None,
           today=None, strict_v=True, verbose=False):
    """監査本体。(report_text, error_count) を返す。テストから直接呼ぶ。"""
    global OG_SPECS, SITE, SVG_DIR, FACTS
    OG_SPECS = specs_path or OG_SPECS
    SITE = site_dir or SITE
    SVG_DIR = svg_dir or SVG_DIR
    FACTS = facts_path or FACTS
    today = today or datetime.now(JST).date().isoformat()

    og = _load_og_card()
    data = json.load(open(OG_SPECS, encoding='utf-8'))
    pages = data['pages']
    ledger_sq, ledger_cp = _ledger_text()

    dig_bad, sha_bad, md_bad, size_bad, date_bad, trunc_bad, remn_bad = [], [], [], [], [], [], []
    money_html_bad, money_ledger_bad = [], []
    name_html_bad, name_ledger_bad, name_soft = [], [], []
    wire_bad, text_bad, drop_bad, missing_svg, pair_bad = [], [], [], [], []
    fig_missing = []
    dig_ok = sha_ok = md_ok = size_ok = 0
    wire_ok = {'og:image': 0, 'twitter:image': 0, 'figure.key-visual': 0}
    money_pages_ok = name_pages_ok = 0
    money_total = name_total = 0

    for k, s in sorted(pages.items()):
        # ---- 台帳側の自己整合（spec 文面のハッシュ）
        if _digest(s) == s.get('digest'):
            dig_ok += 1
        else:
            dig_bad.append(k)

        # ---- SVG原本 × 焼かれた文字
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

        # ---- PNG: md5 と実寸
        png = os.path.join(SITE, 'assets/og', s.get('image', ''))
        if s.get('png_md5'):
            if os.path.isfile(png) and _md5(png) == s['png_md5']:
                md_ok += 1
            else:
                md_bad.append(k)
        size = _png_size(png) if os.path.isfile(png) else None
        if size == (1200, 630):
            size_ok += 1
        else:
            size_bad.append('%s: %s' % (k, ('%dx%d' % size) if size else 'PNGが無い/壊れている'))

        # ---- 焼かれた文字（spec だけ見ると「描いていない」を見逃す）
        url = s.get('url') or ''
        # SVG の文字だけでなく **spec の文面も**見る。SVG の焼き直しが
        # 遅れているときに「spec には日付があるが画像には無い」状態を
        # 見逃すと、次の描画で日付が焼かれて公開される（12-06 の実測）。
        spec_texts = ([s.get('kicker') or '', s.get('title') or '']
                      + [str(x) for x in (s.get('facts') or [])])
        checked = list(dict.fromkeys([t for t in texts if t != url] + spec_texts))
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

        # ---- ページ本文との照合（ここが本命）
        page = os.path.join(SITE, k)
        if not os.path.isfile(page):
            wire_bad.append('%s: ページが無い' % k)
            continue
        body = _page_text(page)
        # JS が描くページ（計算機）は本文HTMLにモデル名が無い。
        # そのページが fetch している /data/*.json も「本文」として数える
        # （2026-12-06: /calculator/ が「Gemini 4 が本文に無い」と誤検知した）。
        for ref in sorted(set(re.findall(r'["\']/?(data/[\w./-]+\.json)["\']',
                                         open(page, encoding='utf-8').read()))):
            jp = os.path.join(SITE, ref)
            if os.path.isfile(jp):
                body += ' ' + _page_text(jp)
        page_sq, page_cp = _squash(body), _compact(body)

        money, names = _tokens(s)
        money_total += len(money)
        name_total += len(names)
        m_bad = n_bad = 0
        for num in money:
            if not re.search(r'(?<![\d.])' + re.escape(num) + r'(?![\d])', body):
                money_html_bad.append('%s: $%s が本文に無い' % (k, num))
                m_bad += 1
            if not re.search(r'(?<![\d.])' + re.escape(num) + r'(?![\d])', ledger_sq):
                money_ledger_bad.append('%s: $%s が台帳に無い' % (k, num))
        for tok in names:
            in_page, core_in_page, in_ledger, core_in_ledger = _find_token(
                tok, page_sq, page_cp, ledger_sq, ledger_cp)
            if not core_in_page:
                name_html_bad.append('%s: 「%s」が本文に無い' % (k, tok))
                n_bad += 1
            elif not in_page:
                name_soft.append('%s: 「%s」は本文では「%s」まで' % (k, tok, _core(tok)))
            if not core_in_ledger:
                name_ledger_bad.append('%s: 「%s」が台帳に無い' % (k, tok))
                n_bad += 1
            elif not in_ledger:
                name_soft.append('%s: 「%s」は台帳では「%s」まで' % (k, tok, _core(tok)))
        if not m_bad:
            money_pages_ok += 1
        if not n_bad:
            name_pages_ok += 1

        # ---- 3点配線（og:image / twitter:image / figure.key-visual）
        flat = re.sub(r'\s+', ' ', open(page, encoding='utf-8').read())
        errs, oks, figs = v_wire_errors(k, s, flat)
        wire_bad.extend(errs)
        fig_missing.extend(figs)
        for _lbl, _n in oks.items():
            wire_ok[_lbl] += _n

    # ---- 日英ペアの集合一致（片方だけ直したを捕まえる）
    for k in sorted(pages):
        if k.startswith('en/'):
            continue
        ek = 'en/' + k
        if ek not in pages:
            continue
        jm, jn = _tokens(pages[k])
        em, en_ = _tokens(pages[ek])
        if set(jm) != set(em):
            pair_bad.append('%s × %s: 金額が違う ja=%s en=%s'
                            % (k, ek, sorted(set(jm) - set(em)) or '-',
                               sorted(set(em) - set(jm)) or '-'))
        jn_s = {_squash(_core(x)) for x in jn}
        en_s = {_squash(_core(x)) for x in en_}
        if jn_s != en_s:
            pair_bad.append('%s × %s: モデル名が違う ja=%s en=%s'
                            % (k, ek, sorted(jn_s - en_s) or '-', sorted(en_s - jn_s) or '-'))

    errors = {
        'money-html': money_html_bad,
        'money-ledger': money_ledger_bad,
        'name-html': name_html_bad,
        'name-ledger': name_ledger_bad,
        'ja-en-pair': pair_bad,
        'date-burn': date_bad,
        'trunc': trunc_bad,
        'remnant': remn_bad,
        'png-md5': md_bad,
        'png-size': size_bad,
        'v-wire': wire_bad if strict_v else [],
        'spec-vs-svg': text_bad,
        'dropped': drop_bad,
        'svg-missing': missing_svg,
        'burned-sha': sha_bad,
        'digest': dig_bad,
    }
    warns = {'v-wire(stale)': wire_bad if not strict_v else [],
             'name-short': name_soft,
             'figure-missing': fig_missing}
    n_err = sum(len(v) for v in errors.values())
    n_warn = sum(len(v) for v in warns.values())
    total = len(pages)
    n_asof = sum(1 for s in pages.values() if str(s.get('as_of') or '').strip())

    out = [
        'OGカード台帳チェック: %d ページ（今日=%s / ?v= は各ページの generated と比較）'
        % (total, today),
        '1) spec の金額 → そのページ本文に実在: %d/%d ページ'
        % (money_pages_ok, total),
        '2) spec のモデル名 → そのページ本文に実在: %d/%d ページ'
        % (name_pages_ok, total),
        '3) spec のモデル名 → facts.json に実在: 不一致 %d 件' % len(name_ledger_bad),
        '4) 日英ペアの金額・モデル名一致: 不一致 %d 件' % len(pair_bad),
        '5) 日付・年月の焼き込み: %d 件' % len(date_bad),
        '6) 切り詰め「…」: %d 件' % len(trunc_bad),
        '7) 日付除去の残骸: %d 件' % len(remn_bad),
        '8) PNG md5 一致 %d/%d / 実寸 1200x630 %d/%d'
        % (md_ok, total, size_ok, total),
        '9) 3点配線 ?v=<generated>: og:image %d/%d・twitter:image %d/%d・key-visual %d/%d'
        % (wire_ok['og:image'], total, wire_ok['twitter:image'], total,
           wire_ok['figure.key-visual'], total),
        '10) 台帳文面 × SVGの文字: 不一致 %d 件 / burned_sha 一致 %d / off %d'
        % (len(text_bad), sha_ok, len(sha_bad)),
        '11) digest 一致 %d/%d / 落とした箇条書き %d 件'
        % (dig_ok, total, len(drop_bad)),
        '12) 内容日付 as_of を持つページ: %d/%d（無いと page_audit R5 が鮮度を判定できない）'
        % (n_asof, total),
        '（内訳: 金額 %d 個・モデル名 %d 個を本文と突き合わせ）' % (money_total, name_total),
    ]
    for kind, items in list(errors.items()) + list(warns.items()):
        tag = 'WARN' if kind in warns else 'ERROR'
        for i in items:
            out.append('[%s] %s: %s' % (tag, kind, i))
    out.append('ERROR: %d / WARN: %d' % (n_err, n_warn))
    out.append('判定: ' + ('ERROR 0（spec・本文・台帳・画像が一致）' if n_err == 0
                          else '**ERROR %d 件**（`v-wire` は配線だけ、'
                               'それ以外は該当ページを make_og_cards で描き直す）' % n_err))
    if verbose:
        out.append('-- 詳細 --')
        out.extend('   %s: %d 件' % (kk, len(vv))
                   for kk, vv in list(errors.items()) + list(warns.items()) if vv)
    return '\n'.join(out), n_err


@tool
def audit_og_cards(verbose: bool = False) -> str:
    """OGカードが台帳・ページ本文・SVG原本・PNGと一致しているかを機械で検査する（LLM不要）。

    **Gemini に画像を読ませる代わりにこれを呼ぶ。** SVGの `<text>` が正で、PNGはその焼き直し。
    spec の金額・モデル名が対応ページ本文と facts.json の両方に実在するかまで見る。
    """
    text, _n = _audit(verbose=verbose)
    return text


TOOL = audit_og_cards

if __name__ == '__main__':
    argv = sys.argv[1:]
    # 位置引数（self_check からは `audit_og_cards.py <site> <workspace>` で呼ばれる）
    if '--site' not in argv and argv and not argv[0].startswith('-'):
        pos = []
        while argv and not argv[0].startswith('-') and len(pos) < 2:
            pos.append(argv.pop(0))
        argv = ['--site', pos[0]] + (['--workspace', pos[1]] if len(pos) > 1 else []) + argv
    kw = {'verbose': '--verbose' in argv, 'strict_v': '--allow-stale-v' not in argv}
    for flag, key in (('--site', 'site_dir'), ('--workspace', 'ws'),
                      ('--specs', 'specs_path'), ('--svg', 'svg_dir'), ('--facts', 'facts_path')):
        if flag in argv:
            kw[key] = argv[argv.index(flag) + 1]
    if 'ws' in kw:                      # --workspace から specs / facts / svg を導く
        ws = kw.pop('ws')
        kw.setdefault('specs_path', os.path.join(ws, 'data/og_specs.json'))
        kw.setdefault('facts_path', os.path.join(ws, 'data/facts.json'))
        kw.setdefault('svg_dir', os.path.join(ws, 'data/og_svg'))
    text, n = _audit(**kw)
    print(text)
    sys.exit(0 if n == 0 else 1)
