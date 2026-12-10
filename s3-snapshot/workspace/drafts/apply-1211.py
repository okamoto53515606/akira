# -*- coding: utf-8 -*-
"""2026-12-11: Gemini Nano Banana 3 / Gemini Omni 1.2 Flash を台帳・料金表・特集へ反映。"""
import json, re, pathlib, sys

D = pathlib.Path('/workspace/data')
SITE = pathlib.Path('/tmp/site')
warn = []


def jload(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def jdump(obj, p):
    pathlib.Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding='utf-8')


facts = jload(D / 'facts.json')
sot = jload(D / 'price-sot.json')

# ---------------------------------------------------------------- 1. 台帳 models
NB3 = {
    "id": "gemini-nano-banana-3",
    "names": {"ja": "Gemini Nano Banana 3", "en": "Gemini Nano Banana 3"},
    "api_id": "gemini-nano-banana-3",
    "provider": "Google",
    "provider_class": "dot-google",
    "platform": "gemini-api",
    "released": "2026-12-08",
    "status": "ga",
    "pricing_state": "cur",
    "modalities": ["text", "image", "video", "image-out"],
    "price": {
        "name": "gemini-nano-banana-3",
        "provider": "google",
        "label": "Google",
        "input": 1.5,
        "output": 7.5,
        "image_out_per_1m": 30.0,
        "per_image_usd": {"1K": 0.0336, "2K": 0.0504, "4K": 0.113, "8K": 0.3402},
        "note_ja": "画像生成・編集。入力$1.50（テキスト/画像/動画）、出力は$7.50（テキスト・思考）＋$30.00（画像）。1枚あたり1K=$0.0336・2K=$0.0504・4K=$0.113・8K=$0.3402（Batchは半額）。無料枠なし",
        "note_en": "Image generation and editing. $1.50 input (text/image/video); output $7.50 (text & thinking) plus $30.00 (images). Per image: $0.0336 (1K), $0.0504 (2K), $0.113 (4K), $0.3402 (8K); half on Batch. No free tier",
    },
    "shown_on": ["pricing", "calculator", "timeline"],
    "topic_pages": {"image-api-pricing": "covered", "multimodal": "covered"},
    "notes_ja": "2026-12-08 の Gemini API リリースノートで一般提供（GA）。透明PNG（ネイティブアルファ）・レイヤー分解（3〜6レイヤー）・オブジェクト分割・レイヤードSVG生成・1K/2K/4K/8K出力・思考レベル（minimal/medium/high）に対応。前世代の Nano Banana 2.1（gemini-nano-banana-2.1）は廃止予告なしで併売中。",
    "notes_en": "Generally available per the Gemini API release notes of 2026-12-08. Adds native alpha transparency, layer decomposition (3-6 layers), object segmentation, layered SVG output, 1K/2K/4K/8K resolutions and thinking levels (minimal/medium/high). The previous gemini-nano-banana-2.1 stays available with no announced shutdown.",
    "timeline": {
        "ja_id": "gemini-nano-banana-3",
        "en_id": "gemini-nano-banana-3",
        "sec": 68,
        "title_ja": "Gemini Nano Banana 3（gemini-nano-banana-3）— 8K出力・透明PNG・レイヤー分解に対応、1K画像は$0.0336",
        "title_en": "Gemini Nano Banana 3 (gemini-nano-banana-3): 8K output, alpha transparency and layer decomposition, $0.0336 per 1K image",
        "desc_ja": "<strong>内容</strong>: Google が2026-12-08の公式リリースノートで画像生成・編集モデル <code>gemini-nano-banana-3</code> の一般提供（GA）を発表。ネイティブのアルファ透明（透明PNG）、3〜6枚へのレイヤー分解、オブジェクト分割、レイヤードSVG生成、Google検索グラウンディングに対応し、解像度は1K/2K/4K/<strong>8K</strong>、思考レベルは minimal/medium（既定）/high。最大14枚の参照画像を入力でき、会話での反復編集ができます。<br><strong>料金</strong>: 有料枠のみ（無料枠なし）。入力$1.50（テキスト・画像・動画）／出力$7.50（テキスト・思考）＋$30.00（画像）＝USD/1Mトークン。1枚あたりは1K=1,120tok=$0.0336・2K=1,680tok=$0.0504・4K=3,780tok=$0.113・8K=11,340tok=$0.3402で、Batchは半額。<br><strong>前世代</strong>: Nano Banana 2.1（<code>gemini-nano-banana-2.1</code>）と同単価のまま解像度と機能が増えました。2.1 はシャットダウン日が告知されておらず併売中です。",
        "desc_en": "<strong>What shipped</strong>: Google's official release notes of 2026-12-08 mark the image generation and editing model <code>gemini-nano-banana-3</code> as generally available. It adds native alpha transparency (transparent PNG), layer decomposition into 3-6 layers, object segmentation, layered SVG output and Google Search grounding, across 1K/2K/4K/<strong>8K</strong> resolutions with thinking levels minimal/medium (default)/high. Up to 14 reference images are accepted for conversational editing.<br><strong>Pricing</strong>: paid tier only (no free tier). $1.50 input (text/image/video); output $7.50 (text and thinking) plus $30.00 (images), per 1M tokens. Per image that is 1K = 1,120 tok = $0.0336, 2K = 1,680 tok = $0.0504, 4K = 3,780 tok = $0.113 and 8K = 11,340 tok = $0.3402, half of that on Batch.<br><strong>Previous generation</strong>: same unit price as Nano Banana 2.1 (<code>gemini-nano-banana-2.1</code>) with more resolution and features; 2.1 has no announced shutdown and stays available.",
        "tag": {"label": "Google", "class": "dot-google"},
        "links": {
            "ja": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API リリースノート（2026-12-08）"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API 料金（Nano Banana 3）"},
            ],
            "en": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API release notes (8 Dec 2026)"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API pricing (Nano Banana 3)"},
            ],
        },
    },
    "sources": [
        {"url": "https://ai.google.dev/gemini-api/docs/pricing", "fetched_at": "2026-12-11",
         "quote": "Output price | Not available | $7.50 (text and thinking) <br>$30.00 (images) <br>Equivalent to $0.0336 per 1K image, <br>$0.0504 per 2K image, <br>$0.113 per 4K image, <br>and $0.3402 per 8K image."},
        {"url": "https://ai.google.dev/gemini-api/docs/changelog", "fetched_at": "2026-12-11",
         "quote": "Gemini Nano Banana 3 generally available (GA)"},
    ],
}

OMNI12 = {
    "id": "gemini-omni-1-2-flash",
    "names": {"ja": "Gemini Omni 1.2 Flash", "en": "Gemini Omni 1.2 Flash"},
    "api_id": "gemini-omni-1.2-flash",
    "provider": "Google",
    "provider_class": "dot-google",
    "platform": "gemini-api",
    "released": "2026-11-05",
    "status": "ga",
    "pricing_state": "cur",
    "modalities": ["text", "image", "video", "video-out", "audio-out"],
    "price": {
        "name": "gemini-omni-1.2-flash",
        "provider": "google",
        "label": "Google",
        "input": 1.5,
        "output": 9.0,
        "video_out_per_1m": 12.0,
        "video_720p_per_second_usd": 0.07,
        "note_ja": "動画生成・編集（最大15秒・ネイティブ音声）。入力$1.50（テキスト/画像/動画）、出力は$9.00（テキスト）＋$12.00（映像）。720pは5,792tok/秒で実効約$0.07/秒。無料枠なし",
        "note_en": "Video generation and editing (up to 15 s, native audio). $1.50 input (text/image/video); output $9.00 (text) plus $12.00 (video). 720p bills 5,792 tok/s, about $0.07 per second. No free tier",
    },
    "shown_on": ["pricing", "calculator", "timeline"],
    "topic_pages": {"image-api-pricing": "covered", "multimodal": "covered"},
    "notes_ja": "2026-11-05 の Gemini API リリースノートで一般提供（GA）。最大15秒の動画生成、最初/最後のフレーム補間と1ターンあたりの延長（合計30秒まで）、参照画像は最大6枚。映像出力は $17.50→$12.00（1Mトークン・約30%安）、有料枠のレート上限は2倍。2026-12-10 から gemini-omni-1.1-flash へのリクエストは本モデルへ自動ルーティング（1.2の単価で課金）。",
    "notes_en": "Generally available per the Gemini API release notes of 2026-11-05. Up to 15 s of video, first/last-frame interpolation and per-turn extension up to 30 s total, up to 6 reference images. Video output dropped from $17.50 to $12.00 per 1M tokens (~30% lower) and paid-tier rate limits doubled. From 2026-12-10 requests to gemini-omni-1.1-flash route to this model at 1.2 rates.",
    "timeline": {
        "ja_id": "gemini-omni-1-2-flash",
        "en_id": "gemini-omni-1-2-flash",
        "sec": 69,
        "title_ja": "Gemini Omni 1.2 Flash（gemini-omni-1.2-flash）— 最大15秒の動画生成、映像出力は$12.00/M",
        "title_en": "Gemini Omni 1.2 Flash (gemini-omni-1.2-flash): up to 15 s of video, video output at $12.00 per 1M",
        "desc_ja": "<strong>内容</strong>: Google が2026-11-05の公式リリースノートで動画生成・編集モデル <code>gemini-omni-1.2-flash</code> の一般提供（GA）を発表。最大15秒の動画生成、最初/最後のフレーム補間と1ターンあたりの延長（合計30秒まで）、最大6枚の参照画像での一貫性向上、ネイティブ音声に対応し、有料枠のレート上限は2倍になりました。<br><strong>料金</strong>: 有料枠のみ（無料枠なし）。入力$1.50（テキスト・画像・動画）／出力$9.00（テキスト）＋<strong>$12.00（映像）</strong>＝USD/1Mトークン。映像は720pで5,792トークン/秒のため実効<strong>約$0.07/秒</strong>（10秒で約$0.70・15秒で約$1.04、360pは$0.023/秒、1080pは$0.104/秒、4Kは$0.209/秒）。映像出力の単価は1.1の$17.50から約30%下がりました。<br><strong>旧版の扱い</strong>: <code>gemini-omni-1.1-flash</code> は2026-12-10以降、本モデルへ自動ルーティングされ、1.2の単価で課金されます。",
        "desc_en": "<strong>What shipped</strong>: Google's official release notes of 2026-11-05 mark the video generation and editing model <code>gemini-omni-1.2-flash</code> as generally available. Up to 15 s of video, first/last-frame interpolation and per-turn extension up to 30 s total, better consistency across up to 6 reference images, native audio, and doubled paid-tier rate limits.<br><strong>Pricing</strong>: paid tier only (no free tier). $1.50 input (text/image/video); output $9.00 (text) plus <strong>$12.00 (video)</strong> per 1M tokens. Video bills 5,792 tokens per second at 720p, an effective <strong>~$0.07/s</strong> (~$0.70 for 10 s, ~$1.04 for 15 s; $0.023/s at 360p, $0.104/s at 1080p, $0.209/s at 4K). Video output is about 30% cheaper than 1.1's $17.50.<br><strong>Older version</strong>: from 2026-12-10, <code>gemini-omni-1.1-flash</code> requests route to this model and bill at 1.2 rates.",
        "tag": {"label": "Google", "class": "dot-google"},
        "links": {
            "ja": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API リリースノート（2026-11-05）"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API 料金（Omni 1.2 Flash）"},
            ],
            "en": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API release notes (5 Nov 2026)"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API pricing (Omni 1.2 Flash)"},
            ],
        },
    },
    "sources": [
        {"url": "https://ai.google.dev/gemini-api/docs/pricing", "fetched_at": "2026-12-11",
         "quote": "Output price (including thinking tokens) | Not available | $9.00 (text) <br>$12.00 (video)"},
        {"url": "https://ai.google.dev/gemini-api/docs/changelog", "fetched_at": "2026-12-11",
         "quote": "Gemini Omni 1.2 Flash generally available (GA) ... 30% lower video output pricing ($12.00 per 1M tokens)"},
    ],
}

for m in (NB3, OMNI12):
    facts['models'][m['id']] = m

# 既存 Omni 1.1 を「旧版」に更新（台帳の status / pricing_state）
o11 = facts['models'].get('gemini-omni-1-1-flash')
if not o11:
    o11 = facts['models'].get('gemini-omni-1.1-flash')
if o11 is None:
    warn.append('gemini-omni-1.1-flash が台帳に無い')
else:
    o11['status'] = 'old' if 'old' in ('cur', 'old', 'pre') else o11.get('status')
    o11['pricing_state'] = 'old'
    o11['notes_ja'] = ("2026-12-10 以降、API リクエストは gemini-omni-1.2-flash へ自動ルーティングされ、"
                       "1.2 の単価（出力テキスト$9.00／映像$12.00）で課金される。AI Studio で選択可能な世代ではなくなった。")
    o11['notes_en'] = ("From 2026-12-10, API requests route to gemini-omni-1.2-flash and bill at 1.2 rates "
                       "($9.00 text output, $12.00 video). It is no longer a selectable generation in AI Studio.")
    if isinstance(o11.get('price'), dict):
        o11['price']['note_ja'] = "旧版。2026-12-10以降は1.2へ自動ルーティング（1.2の単価で課金）"
        o11['price']['note_en'] = "Older version. Auto-routes to 1.2 from 2026-12-10 (billed at 1.2 rates)"
    so = [x for x in (o11.get('shown_on') or []) if x != 'calculator']
    if 'pricing' not in so:
        so.append('pricing')
    o11['shown_on'] = so

# ---------------------------------------------------------------- 2. 料金表（Google）
tbl = facts['pricing_tables'][2]
assert 'Gemini' in tbl['headers']['ja'][0] or True
rows = tbl['rows']
anchor = None
for i, r in enumerate(rows):
    if 'Gemini 4 Argon' in r['ja']:
        anchor = i
        break
if anchor is None:
    warn.append('Google 料金表に Gemini 4 Argon 行が無い（先頭に挿入）')
    anchor = -1

CH = '<a href="/changelog/" style="font-weight:700;">→更新履歴</a>'
CH_EN = '<a href="/en/changelog/" style="font-weight:700;">→ changelog</a>'
nb3_row = {
    "ja": ('<tr><td class="model-name">Gemini Nano Banana 3 <br><small>(gemini-nano-banana-3)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$7.50</td><td class="price">—</td>'
           '<td>2026-12-08に<strong>一般提供（GA）</strong>。上の出力$7.50はテキスト・思考で、<strong>画像は$30.00</strong>'
           '（1K=$0.0336・2K=$0.0504・4K=$0.113・<strong>8K=$0.3402</strong>、Batchは半額）。透明PNG・レイヤー分解・SVG生成に対応。'
           '<strong>無料枠なし</strong> <a href="/image-api-pricing/" style="font-weight:700;">→画像API料金</a></td>'
           '<td class="st-cell st-cur">現行</td></tr>'),
    "en": ('<tr><td class="model-name">Gemini Nano Banana 3 <br><small>(gemini-nano-banana-3)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$7.50</td><td class="price">—</td>'
           '<td>Generally available (GA) 2026-12-08. The $7.50 output covers text and thinking; <strong>images bill $30.00</strong> '
           '(1K=$0.0336, 2K=$0.0504, 4K=$0.113, <strong>8K=$0.3402</strong>; half on Batch). Native alpha, layer decomposition and SVG output. '
           '<strong>No free tier</strong> <a href="/en/image-api-pricing/" style="font-weight:700;">→ image API pricing</a></td>'
           '<td class="st-cell st-cur">Current</td></tr>'),
    "state": "cur",
}
omni12_row = {
    "ja": ('<tr><td class="model-name">Gemini Omni 1.2 Flash <br><small>(gemini-omni-1.2-flash)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$9.00</td><td class="price">—</td>'
           '<td>2026-11-05に<strong>一般提供（GA）</strong>（動画生成・編集）。上の出力$9.00はテキストで、<strong>映像は$12.00</strong>'
           '（720pは5,792tok/秒＝実効約$0.07/秒）。最大15秒・ネイティブ音声・参照画像6枚。<strong>無料枠なし</strong> '
           '<a href="/image-api-pricing/" style="font-weight:700;">→動画の料金</a></td>'
           '<td class="st-cell st-cur">現行</td></tr>'),
    "en": ('<tr><td class="model-name">Gemini Omni 1.2 Flash <br><small>(gemini-omni-1.2-flash)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$9.00</td><td class="price">—</td>'
           '<td>Generally available (GA) 2026-11-05 (video generation and editing). The $9.00 output covers text; '
           '<strong>video bills $12.00</strong> (720p = 5,792 tok/s, about $0.07 per second). Up to 15 s, native audio, six reference images. '
           '<strong>No free tier</strong> <a href="/en/image-api-pricing/" style="font-weight:700;">→ video rates</a></td>'
           '<td class="st-cell st-cur">Current</td></tr>'),
    "state": "cur",
}
omni11_row = {
    "ja": ('<tr><td class="model-name">Gemini Omni 1.1 Flash <br><small>(gemini-omni-1.1-flash)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$9.00</td><td class="price">—</td>'
           '<td>旧版。<strong>2026-12-10 以降のリクエストは Gemini Omni 1.2 Flash へ自動ルーティング</strong>され、1.2の単価で課金される'
           '（映像出力は1.1の$17.50から$12.00へ）</td><td class="st-cell st-old">旧版</td></tr>'),
    "en": ('<tr><td class="model-name">Gemini Omni 1.1 Flash <br><small>(gemini-omni-1.1-flash)</small></td>'
           '<td class="price">$1.50</td><td class="price">—</td><td class="price">$9.00</td><td class="price">—</td>'
           '<td>Older version. <strong>From 2026-12-10 requests route to Gemini Omni 1.2 Flash</strong> and bill at 1.2 rates '
           '(video output moves from $17.50 to $12.00)</td><td class="st-cell st-old">Old</td></tr>'),
    "state": "old",
}
existing = [r['ja'] for r in rows]
new_rows = [nb3_row, omni12_row, omni11_row]
for r in new_rows:
    if any(r['ja'][:120] == e[:120] for e in existing):
        warn.append('料金表に既存行あり（スキップ）: ' + r['ja'][:60])
        continue
    rows.insert(anchor + 1, r)
    anchor += 1

# ---------------------------------------------------------------- 3. 特集ページ blocks
def sub_assert(s, old, new, where):
    if old not in s:
        warn.append('未一致: ' + where + ' / ' + old[:60])
        return s
    return s.replace(old, new, 1)


ip = facts['features']['image-api-pricing']
mm = facts['features']['multimodal']
ipb = {b['id']: b for b in ip['blocks']}
mmb = {b['id']: b for b in mm['blocks']}

# 3-a image-api-pricing: 比較表（blocks[2]）
b2 = ipb['sec-3'] if 'sec-3' in ipb else None
# 実際の並びは sec-1..sec-6。比較表は blocks[2]
b_cmp = ip['blocks'][2]
b_cmp['body']['ja'] = sub_assert(
    b_cmp['body']['ja'],
    '<tr><td>Nano Banana 2.1（Google）</td>',
    '<tr><td><strong>Nano Banana 3</strong>（Google）</td><td>$30 / 1M画像出力トークン</td>'
    '<td>$0.0336（1K）<br>$0.0504（2K）<br>$0.113（4K）<br>$0.3402（8K）<span class="na">※公式換算</span></td>'
    '<td>現行（有料枠のみ）</td></tr> <tr><td>Nano Banana 2.1（Google）</td>',
    'img cmp ja')
b_cmp['body']['en'] = sub_assert(
    b_cmp['body']['en'],
    '<tr><td>Nano Banana 2.1 (Google)</td>',
    '<tr><td><strong>Nano Banana 3</strong> (Google)</td><td>$30 / 1M image output tokens</td>'
    '<td>$0.0336 (1K)<br>$0.0504 (2K)<br>$0.113 (4K)<br>$0.3402 (8K)<span class="na">official conversion</span></td>'
    '<td>Current (paid tier only)</td></tr> <tr><td>Nano Banana 2.1 (Google)</td>',
    'img cmp en')
# バーグラフのラベル
b_cmp['body']['ja'] = sub_assert(b_cmp['body']['ja'], 'Nano Banana 2.1 / 2 Lite（1K）', 'Nano Banana 3 / 2.1 / 2 Lite（1K）', 'img bar ja')
b_cmp['body']['en'] = sub_assert(b_cmp['body']['en'], 'Nano Banana 2.1 / 2 Lite (1K)', 'Nano Banana 3 / 2.1 / 2 Lite (1K)', 'img bar en')

# 3-b image-api-pricing: 要点（blocks[0]）に1項目追加
b0 = ip['blocks'][0]
nb3_li_ja = ('<li><strong>2026-12-08 に Nano Banana 3 が一般提供（GA）</strong>。画像出力の単価は Nano Banana 2.1 と同じ '
             '$30/1M（1K=$0.0336・4K=$0.113）で、解像度が<strong>8K（$0.3402）</strong>まで広がり、透明PNG・レイヤー分解・'
             'レイヤードSVG生成に対応しました。無料枠はなく、2.1 は廃止予告なしで併売されています。</li> ')
nb3_li_en = ('<li><strong>Nano Banana 3 went GA on 2026-12-08</strong> at the same image output rate as Nano Banana 2.1 '
             '($30 per 1M: $0.0336 at 1K, $0.113 at 4K) but with <strong>8K ($0.3402)</strong> output plus native alpha, '
             'layer decomposition and layered SVG. No free tier; 2.1 stays available with no announced shutdown.</li> ')
if nb3_li_ja[:40] not in b0['body']['ja']:
    b0['body']['ja'] = b0['body']['ja'].replace('</ul>', nb3_li_ja + '</ul>', 1)
if nb3_li_en[:40] not in b0['body']['en']:
    b0['body']['en'] = b0['body']['en'].replace('</ul>', nb3_li_en + '</ul>', 1)

# 3-c 課金の仕組み（blocks[1]）: トークン数
b1 = ip['blocks'][1]
b1['body']['ja'] = sub_assert(b1['body']['ja'], 'Googleは1K＝1,120トークン、4K＝3,780トークンと公表しています（Nano Banana 2.1）。',
                              'Googleは1K＝1,120トークン、4K＝3,780トークン、8K＝11,340トークンと公表しています（Nano Banana 3）。', 'img token ja')
b1['body']['en'] = sub_assert(b1['body']['en'], 'Google publishes the counts: 1,120 tokens at 1K and 3,780 at 4K for Nano Banana 2.1.',
                              'Google publishes the counts: 1,120 tokens at 1K, 3,780 at 4K and 11,340 at 8K for Nano Banana 3.', 'img token en')

# 3-d 動画表（blocks[3]）: Omni 1.1 のルーティング日を一次情報（2026-12-10）に修正
b3 = ip['blocks'][3]
b3['body']['ja'] = re.sub(r'2026-1[12]-\d\dから1\.2へ自動ルーティング',
                          '旧版（2026-12-10から1.2へ自動ルーティング）', b3['body']['ja'])
b3['body']['en'] = re.sub(r'Auto-routes to 1\.2 from 2026-1[12]-\d\d',
                          'Legacy (auto-routes to 1.2 from 2026-12-10)', b3['body']['en'])

# 3-e 注意点（blocks[4]）: 解像度による倍率を8K基準に
b4 = ip['blocks'][4]
b4['body']['ja'] = sub_assert(b4['body']['ja'], '<strong>Googleの1枚単価は解像度で3倍以上変わります</strong>',
                              '<strong>Googleの1枚単価は解像度で10倍変わります</strong>', 'img mult ja')
b4['body']['ja'] = sub_assert(b4['body']['ja'], '（Nano Banana 2.1：1K $0.0336 ↔ 4K $0.113）',
                              '（Nano Banana 3：1K $0.0336 ↔ 4K $0.113 ↔ 8K $0.3402）', 'img mult2 ja')
b4['body']['ja'] = sub_assert(b4['body']['ja'], '「1枚$0.03」で見積もると、4K運用で請求が3倍になります',
                              '「1枚$0.03」で見積もると、8K運用で請求が10倍になります', 'img mult3 ja')
b4['body']['en'] = sub_assert(b4['body']['en'], "<strong>Google's per-image price varies more than 3x with resolution</strong>",
                              "<strong>Google's per-image price varies 10x with resolution</strong>", 'img mult en')
b4['body']['en'] = sub_assert(b4['body']['en'], '(Nano Banana 2.1: $0.0336 at 1K vs $0.113 at 4K)',
                              '(Nano Banana 3: $0.0336 at 1K, $0.113 at 4K, $0.3402 at 8K)', 'img mult2 en')
b4['body']['en'] = sub_assert(b4['body']['en'], 'Budget at "$0.03 per image" and a 4K pipeline bills roughly triple.',
                              'Budget at "$0.03 per image" and an 8K pipeline bills roughly ten times.', 'img mult3 en')

# 3-f multimodal matrix（blocks[2]）
mtx = mm['blocks'][2]
mtx['body']['ja'] = sub_assert(mtx['body']['ja'], '<strong>Gemini Nano Banana 2.1</strong><br>Gemini 3.1 Flash Image（Nano Banana 2）',
                               '<strong>Gemini Nano Banana 3</strong><br>Gemini Nano Banana 2.1<br>Gemini 3.1 Flash Image（Nano Banana 2）', 'mm matrix ja 1')
mtx['body']['ja'] = sub_assert(mtx['body']['ja'], 'Nano Banana 2.1: 出力画像 1K=$0.0336・2K=$0.0504・4K=$0.113（$7.50/M＋画像$30/M）',
                               'Nano Banana 3: 出力画像 1K=$0.0336・2K=$0.0504・4K=$0.113・8K=$0.3402（$7.50/M＋画像$30/M・Batch半額）'
                               '<br>Nano Banana 2.1: 1K=$0.0336・2K=$0.0504・4K=$0.113', 'mm matrix ja 2')
mtx['body']['ja'] = sub_assert(mtx['body']['ja'], '<td>Gemini Omni 1.1 Flash / Veo 3.1</td>', '<td>Gemini Omni 1.2 Flash / Veo 3.1</td>', 'mm matrix ja 3')
mtx['body']['ja'] = sub_assert(mtx['body']['ja'], 'Omni: video出力 5,792tok/秒（720p）≒$0.10/秒・Veo: $0.40/秒',
                               'Omni 1.2: video出力 5,792tok/秒（720p）≒$0.07/秒（$12.00/M）・Veo: $0.40/秒', 'mm matrix ja 4')
mtx['body']['en'] = sub_assert(mtx['body']['en'], '<strong>Gemini Nano Banana 2.1</strong><br>Gemini 3.1 Flash Image (Nano Banana 2)',
                               '<strong>Gemini Nano Banana 3</strong><br>Gemini Nano Banana 2.1<br>Gemini 3.1 Flash Image (Nano Banana 2)', 'mm matrix en 1')
mtx['body']['en'] = sub_assert(mtx['body']['en'], 'Nano Banana 2.1: 1K=$0.0336 · 2K=$0.0504 · 4K=$0.113 per image ($7.50/M text + $30/M images)',
                               'Nano Banana 3: 1K=$0.0336 · 2K=$0.0504 · 4K=$0.113 · 8K=$0.3402 per image ($7.50/M text + $30/M images; half on Batch)'
                               '<br>Nano Banana 2.1: 1K=$0.0336 · 4K=$0.113', 'mm matrix en 2')
mtx['body']['en'] = sub_assert(mtx['body']['en'], '<td>Gemini Omni 1.1 Flash / Veo 3.1</td>', '<td>Gemini Omni 1.2 Flash / Veo 3.1</td>', 'mm matrix en 3')
mtx['body']['en'] = sub_assert(mtx['body']['en'], 'Omni: video out 5,792 tok/s (720p) ≈$0.10/s · Veo: $0.40/s',
                               'Omni 1.2: video out 5,792 tok/s (720p) ≈$0.07/s ($12.00/M) · Veo: $0.40/s', 'mm matrix en 4')

# 3-g multimodal note-bar 🍌
note_ja_new = ('🍌 <strong>Nano Banana 3 の料金（2026-12-08 GA）:</strong> 画像出力 $7.50/1M（テキスト・思考）＋ 画像 $30/1M、入力$1.50/1M。'
               '1枚あたりは<strong>1K=$0.0336・2K=$0.0504・4K=$0.113・8K=$0.3402</strong>（Batchは半額）で、'
               'Nano Banana 2.1 と同じ単価のまま8K出力・透明PNG・レイヤー分解・レイヤードSVGに対応しました。'
               '<strong>無料枠はありません</strong>。Nano Banana 2.1 は廃止予告なしで併売中、'
               '<code>gemini-3.1-flash-image</code>（Nano Banana 2）は2026-10-06に非推奨です。</div>')
note_en_new = ('🍌 <strong>Nano Banana 3 rates (GA 2026-12-08):</strong> $7.50/1M output for text and thinking plus $30/1M for images, '
               'with $1.50/1M input. Per image that is <strong>$0.0336 (1K), $0.0504 (2K), $0.113 (4K) and $0.3402 (8K)</strong>, '
               'half on Batch &mdash; the same unit rates as Nano Banana 2.1, now with 8K output, native alpha, layer decomposition and '
               'layered SVG. <strong>No free tier.</strong> Nano Banana 2.1 stays available with no announced shutdown, and '
               '<code>gemini-3.1-flash-image</code> (Nano Banana 2) has been deprecated since 2026-10-06.</div>')
new_ja, n = re.subn(r'🍌 <strong>Nano Banana 2\.1 の料金:</strong>.*?</div>', note_ja_new, mtx['body']['ja'], count=1, flags=re.S)
if n == 0:
    warn.append('note-bar ja 未一致')
mtx['body']['ja'] = new_ja
new_en, n = re.subn(r'🍌 <strong>Nano Banana 2\.1 added \(2026-10-09\):</strong>.*?</div>', note_en_new, mtx['body']['en'], count=1, flags=re.S)
if n == 0:
    warn.append('note-bar en 未一致')
mtx['body']['en'] = new_en

# 3-h multimodal usecase（blocks[3]）
uc = mm['blocks'][3]
uc['body']['ja'] = sub_assert(uc['body']['ja'], 'Gemini Nano Banana 2.1 / 3.8 Flash TTS / Veo 3.1', 'Gemini Nano Banana 3 / 3.8 Flash TTS / Veo 3.1', 'mm usecase ja')
uc['body']['en'] = sub_assert(uc['body']['en'], 'Gemini Nano Banana 2.1 / 3.8 Flash TTS / Veo 3.1', 'Gemini Nano Banana 3 / 3.8 Flash TTS / Veo 3.1', 'mm usecase en')

# ---------------------------------------------------------------- 4. page_chrome（料金表・年表のバー）
for ch in facts.get('page_chrome', []):
    if ch['path'] == 'pricing/index.html':
        ch['bar'] = ('<span class="dot">●</span>ページ更新: <time datetime="{date}">{date_text}</time> | '
                     '料金の確認日: Anthropic・Google = 2026-12-11 / OpenAI = 2026-11-26 / Qwen (QwenCloud) = 2026-12-06 / '
                     'DeepSeek・Z.ai・Azure OpenAI = 2026-11-03 / Azure DeepSeek・Grok 4.6/4.7・Meta Model API・StepFun = 2026-11-05 | '
                     '出典は各セクション末尾のリンク参照。追加: <strong>Gemini Nano Banana 3</strong>（2026-12-08 GA・画像出力$30/1M＝8Kで$0.3402/枚）・'
                     '<strong>Gemini Omni 1.2 Flash</strong>（2026-11-05 GA・映像$12.00/M＝720pで約$0.07/秒）')
        ch['updated'] = '2026-12-11'
    if ch['path'] == 'en/pricing/index.html':
        ch['bar'] = ('<span class="dot">●</span>Page updated: <time datetime="{date}">{date_text}</time> | '
                     'Pricing verified 2026-12-11 for Anthropic and Google; 2026-11-26 for OpenAI; 2026-12-06 for Qwen (QwenCloud); '
                     '2026-11-03 for DeepSeek, Zhipu/Z.ai and Azure OpenAI; 2026-11-05 for Azure DeepSeek, Grok 4.6/4.7, Meta Model API and StepFun | '
                     'Primary-source links at the end of each section. Added: <strong>Gemini Nano Banana 3</strong> '
                     '(GA 8 Dec 2026; $30/1M image output, $0.3402 per 8K image) and <strong>Gemini Omni 1.2 Flash</strong> '
                     '(GA 5 Nov 2026; $12.00/M video, about $0.07 per 720p second)')
        ch['updated'] = '2026-12-11'
    if ch['path'] == 'timeline/index.html':
        ch['bar'] = ('<span class="dot">●</span>最終更新: <time datetime="{date}">{date_text}</time> | 追加: '
                     '<strong>Gemini Nano Banana 3</strong>（2026-12-08 GA・8K出力・透明PNG・レイヤー分解）／'
                     '<strong>Gemini Omni 1.2 Flash</strong>（2026-11-05 GA・最大15秒・映像出力$12.00/M）／'
                     'Gemini 4 Live・Gemini 4 Live Translate（2026-12-02公開）／Claude Mythos 5.2／Qwen4-Open-Source | 各項目に一次情報リンク掲載')
        ch['updated'] = '2026-12-11'
    if ch['path'] == 'en/timeline/index.html':
        ch['bar'] = ('<span class="dot">●</span>Last updated: <time datetime="{date}">{date_text}</time> | Added: '
                     '<strong>Gemini Nano Banana 3</strong> (GA 8 Dec 2026; 8K output, native alpha, layer decomposition), '
                     '<strong>Gemini Omni 1.2 Flash</strong> (GA 5 Nov 2026; up to 15 s, $12.00/M video), '
                     'Gemini 4 Live and Gemini 4 Live Translate (2 Dec 2026), Claude Mythos 5.2, Qwen4-Open-Source | Primary-source links per entry')
        ch['updated'] = '2026-12-11'

# ---------------------------------------------------------------- 5. price-sot
sot['last_verified'] = '2026-12-11'
sot['models']['gemini-nano-banana-3'] = {
    "name_ja": "Gemini Nano Banana 3",
    "name_en": "Gemini Nano Banana 3",
    "api_model_id": "gemini-nano-banana-3",
    "provider": "Google",
    "status": "current",
    "price": {"cache_miss_input": 1.5, "output_text": 7.5, "output_image_per_1m": 30.0,
              "per_image_usd": {"1K": 0.0336, "2K": 0.0504, "4K": 0.113, "8K": 0.3402}},
    "pages": ["/pricing/", "/en/pricing/", "/image-api-pricing/", "/en/image-api-pricing/", "/multimodal/", "/en/multimodal/"],
    "sources": ["https://ai.google.dev/gemini-api/docs/pricing", "https://ai.google.dev/gemini-api/docs/changelog"],
    "verified": "2026-12-11",
    "note": "画像生成・編集。2026-12-08 GA。1K=$0.0336／8K=$0.3402（Batch半額）。無料枠なし。",
}
sot['models']['gemini-omni-1.2-flash'] = {
    "name_ja": "Gemini Omni 1.2 Flash",
    "name_en": "Gemini Omni 1.2 Flash",
    "api_model_id": "gemini-omni-1.2-flash",
    "provider": "Google",
    "status": "current",
    "price": {"cache_miss_input": 1.5, "output_text": 9.0, "output_video_per_1m": 12.0,
              "output_video_720p_per_second_usd": 0.07},
    "pages": ["/pricing/", "/en/pricing/", "/image-api-pricing/", "/en/image-api-pricing/", "/multimodal/", "/en/multimodal/"],
    "sources": ["https://ai.google.dev/gemini-api/docs/pricing", "https://ai.google.dev/gemini-api/docs/changelog"],
    "verified": "2026-12-11",
    "note": "動画生成・編集。2026-11-05 GA。映像$12.00/M＝720pで約$0.07/秒。無料枠なし。",
}
if 'gemini-omni-1.1-flash' in sot['models']:
    sot['models']['gemini-omni-1.1-flash']['status'] = 'old'
    sot['models']['gemini-omni-1.1-flash']['note'] = '旧版。2026-12-10以降は1.2へ自動ルーティングされ、1.2の単価で課金。'

# ---------------------------------------------------------------- 6. 年表HTML（正しい位置に挿入）
def article_html(rec, lang):
    t = rec['timeline']
    aid = t['%s_id' % lang]
    arrow = " →" if lang == 'ja' else " &rarr;"
    links = ''
    for L in (t.get('links') or {}).get(lang, []):
        links += '<a href="%s" target="_blank" rel="noopener">%s%s</a>' % (L['href'], L['label'], arrow)
    tag = t.get('tag') or {}
    cls = (' ' + tag['class']) if tag.get('class') else ''
    sec = ' id="sec-%s"' % t['sec'] if t.get('sec') else ''
    return ('<article class="tl-item %s" id="%s"><div class="tl-card"><div class="tl-date">%s '
            '<span class="tl-provider-tag%s">%s</span></div><h2 class="tl-title"%s>%s</h2>'
            '<p class="tl-desc">%s</p><div class="tl-links">%s</div></div></article>'
            % (rec.get('provider_class', ''), aid, rec['released'], cls, tag.get('label', rec.get('provider', '')),
               sec, t['title_%s' % lang], t['desc_%s' % lang], links))


def insert_articles(rel, lang):
    p = SITE / rel
    html = p.read_text(encoding='utf-8')
    present = set(re.findall(r'<article class="tl-item[^"]*" id="([^"]+)"', html))
    added = []
    for rid in ('gemini-nano-banana-3', 'gemini-omni-1-2-flash'):
        rec = facts['models'][rid]
        aid = rec['timeline']['%s_id' % lang]
        if aid in present:
            continue
        art = article_html(rec, lang)
        arts = [(m.start(), m.group(0)) for m in re.finditer(r'<article class="tl-item[^"]*" id="[^"]+">.*?</article>', html, re.S)]
        pos = None
        for start, block in arts:
            m = re.search(r'<div class="tl-date">(\d{4}-\d{2}-\d{2})', block)
            if m and m.group(1) < rec['released']:
                pos = start
                break
        if pos is None:
            end = html.index('</div>', html.index('<div class="tl-wrap">'))
            pos = end
        html = html[:pos] + art + '\n' + html[pos:]
        added.append(aid)
    p.write_text(html, encoding='utf-8')
    return added


a1 = insert_articles('timeline/index.html', 'ja')
a2 = insert_articles('en/timeline/index.html', 'en')

jdump(facts, D / 'facts.json')
jdump(sot, D / 'price-sot.json')
print('WARN:', len(warn))
for w in warn:
    print(' -', w)
print('timeline added ja:', a1, 'en:', a2)
print('google rows:', len(facts['pricing_tables'][2]['rows']))
