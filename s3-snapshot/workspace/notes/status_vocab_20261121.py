# 状態列の語彙を5値に統一する（2026-11-21）
import json, re, io, os

D = '/workspace/data/facts.json'
SITE = '/tmp/site'

MAP = {
    'cur':     ('現行',     'Current',        'st-cur'),
    'old':     ('旧版',     'Legacy',         'st-old'),
    'retired': ('終了',     'Retired',        'st-ret'),
    'limited': ('限定提供', 'Limited access', 'st-lim'),
    'preview': ('プレビュー', 'Preview',      'st-pre'),
}
FROM_TEXT = {
    '現行': 'cur', '旧版': 'old', '限定提供': 'limited', 'プレビュー': 'preview',
    '提供終了予定': 'old', '終了': 'retired',
    'Current': 'cur', 'Legacy': 'old', 'Limited': 'limited', 'Limited access': 'limited',
    'Preview': 'preview', 'Sunset announced': 'old', 'Retired': 'retired',
}
# 台帳の事実（後継の有無・提供段階）から判定し直す行
OVERRIDES = {
    ('oh', 4): 'old',      # GPT-6 Astra  → GPT-6.2 Astra が後継
    ('oh', 5): 'old',      # GPT-6 Sol    → GPT-6.2 Sol が後継
    ('oh', 6): 'old',      # GPT-6.1 Sol  → GPT-6.2 Sol が後継
    ('ah', 1): 'old',      # Claude Fable 5.1 → 5.2 が後継
    ('gh', 1): 'preview',  # Gemini 4 Hydrogen（台帳 status=preview）
    ('gh', 5): 'old',      # Gemini 3.7 Flash → 3.8 Flash が後継（終了日は備考に明記済み）
    ('gh', 9): 'preview',  # Gemini 3.1 Pro Preview（備考が「Preview価格」）
    ('gh', 10): 'old',     # Gemini 3.1 Flash-Lite → 3.5 Flash-Lite が後継
    ('qwen-h', 2): 'old',  # Qwen3.8-Max → Qwen4-Max が後継
}

ST = re.compile(r'<td class="st-cell[^"]*">(.*?)</td>', re.S)
def txt(x): return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', x)).strip()

facts = json.load(open(D, encoding='utf-8'))
report = []
for t in facts['pricing_tables']:
    a = t['anchor']
    for i, row in enumerate(t['rows']):
        cur_txt = txt(ST.search(row['ja']).group(1)) if ST.search(row['ja']) else None
        if cur_txt is None:
            report.append('NO-ST-CELL %s/%d' % (a, i)); continue
        state = (OVERRIDES.get((a, i)) or FROM_TEXT.get(cur_txt)
                 or FROM_TEXT.get(txt(ST.search(row['en']).group(1)) if ST.search(row['en']) else ''))
        if state is None:
            report.append('UNMAPPED %s/%d %r' % (a, i, cur_txt)); continue
        ja, en, cls = MAP[state]
        new_ja = ST.sub('<td class="st-cell %s">%s</td>' % (cls, ja), row['ja'], count=1)
        new_en = ST.sub('<td class="st-cell %s">%s</td>' % (cls, en), row['en'], count=1)
        if cur_txt != ja:
            report.append('state %s/%d: %s -> %s' % (a, i, cur_txt, ja))
        row['ja'], row['en'], row['state'] = new_ja, new_en, state

# モデル名セルに混ざった状態語を除去（状態は状態列だけが持つ）
dh = [t for t in facts['pricing_tables'] if t['anchor'] == 'dh'][0]
for row in dh['rows']:
    row['ja'] = row['ja'].replace('・提供中</small>', '</small>')
    row['en'] = row['en'].replace(') Live</small>', '</small>').replace(')・live</small>', '</small>')
gh = [t for t in facts['pricing_tables'] if t['anchor'] == 'gh'][0]
for row in gh['rows']:
    row['ja'] = re.sub(r'\s*<span class="badge badge-intro">終了予定</span>', '', row['ja'])
    row['en'] = re.sub(r'\s*<span class="badge badge-intro">Sunset</span>', '', row['en'])

facts['schema_note'] = (
    '事実台帳。1フィールド1値（追記しない）。文章は当分HTML側に残す。'
    'status: announced|preview|ga|trusted-access|retired|unknown。sources は url+fetched_at+quote。'
    '状態列（pricing_tables[].rows[].state）は5値に限定する: '
    'cur=現行（同一系統の最新かつ現在API提供中）／old=旧版（提供は続くが後継が出ている）／'
    'retired=終了（提供終了）／limited=限定提供（承認制・招待制）／preview=プレビュー（プレビュー段階）。'
    '提供中・最新・GA・提供終了予定などの語は状態列に使わない（終了予定日は備考欄に書く）。'
)
json.dump(facts, open(D, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---- CSS（5値すべてに色を持たせる）
css_p = os.path.join(SITE, 'assets/style.css')
css = open(css_p, encoding='utf-8').read()
if '.st-lim' not in css:
    css = css.replace(
        '.st-sun { color:#b91c1c; }',
        '.st-sun { color:#b91c1c; }\n.st-ret { color:#b91c1c; }\n.st-lim { color:#7c3aed; }\n.st-pre { color:#0369a1; }')
    open(css_p, 'w', encoding='utf-8').write(css)
    report.append('css: st-ret/st-lim/st-pre を追加')

# ---- 凡例（ja/en pricing）
leg_ja = ('<p class="section-sub" style="margin:.2rem 0 .6rem;">状態列の見方: '
          '<strong>現行</strong>＝同一系統の最新かつ現在APIで提供中／'
          '<strong>旧版</strong>＝提供は続くが後継モデルが出ている（行は削除しません）／'
          '<strong>終了</strong>＝提供終了／<strong>限定提供</strong>＝承認制・招待制／'
          '<strong>プレビュー</strong>＝プレビュー段階。単価は公表時点のものです。</p>')
leg_en = ('<p class="section-sub" style="margin:.2rem 0 .6rem;">How to read the status column: '
          '<strong>Current</strong> = latest of its line and served via API today / '
          '<strong>Legacy</strong> = still served, but a successor exists (rows are never removed) / '
          '<strong>Retired</strong> = no longer served / <strong>Limited access</strong> = approval or invite only / '
          '<strong>Preview</strong> = preview stage. Prices are as published at the time.</p>')
for rel, new, old_pat in (('pricing/index.html', leg_ja, r'<p class="section-sub" style="margin:\.2rem 0 \.6rem;">状態列の見方.*?</p>'),
                          ('en/pricing/index.html', leg_en, r'<p class="section-sub" style="margin:\.2rem 0 \.6rem;">How to read the status column.*?</p>')):
    p = os.path.join(SITE, rel)
    h = open(p, encoding='utf-8').read()
    h2, n = re.subn(old_pat, new, h, count=1, flags=re.S)
    if n == 0:
        report.append('LEGEND NOT FOUND ' + rel)
    else:
        open(p, 'w', encoding='utf-8').write(h2)
        report.append('legend 更新 ' + rel)

# ---- モデルページの状態列（deepseek-v4-1-flash）
cell_map_ja = {'提供中': '現行', '退役済み': '終了'}
cell_map_en = {'Live': 'Current', 'Retired': 'Retired', 'Discontinued': 'Retired'}
for rel in ('deepseek-v4-1-flash/index.html', 'en/deepseek-v4-1-flash/index.html'):
    p = os.path.join(SITE, rel)
    h = open(p, encoding='utf-8').read()
    h2 = h
    for k, v in (cell_map_ja if rel.startswith('deep') else cell_map_en).items():
        h2 = re.sub(r'(<td[^>]*>)\s*%s\s*(</td>)' % re.escape(k), r'\g<1>%s\g<2>' % v, h2)
    if h2 != h:
        open(p, 'w', encoding='utf-8').write(h2)
        report.append('状態列を5値化 ' + rel)

# ---- 画像/音声API料金の「パブリックプレビュー」「Preview」
for rel in ('image-api-pricing/index.html', 'en/image-api-pricing/index.html', 'speech-api-pricing/index.html', 'en/speech-api-pricing/index.html'):
    p = os.path.join(SITE, rel)
    h = open(p, encoding='utf-8').read()
    h2 = h.replace('>パブリックプレビュー<', '>プレビュー<').replace('>Public preview<', '>Preview<')
    h2 = re.sub(r'(<td[^>]*>)\s*Preview\s*(</td>)', r'\g<1>プレビュー\g<2>' if not rel.startswith('en/') else r'\g<1>Preview\g<2>', h2)
    if h2 != h:
        open(p, 'w', encoding='utf-8').write(h2)
        report.append('プレビュー表記を統一 ' + rel)

print('\n'.join(report))
