import json
from pathlib import Path

P = Path("/workspace/data/facts.json")
d = json.loads(P.read_text(encoding="utf-8"))
TODAY = "2026-12-03"

# ---------------- 1. models ----------------
d["models"]["claude-mythos-5-2"] = {
    "id": "claude-mythos-5-2",
    "provider": "Anthropic",
    "provider_class": "dot-anthropic",
    "names": {"ja": "Claude Mythos 5.2", "en": "Claude Mythos 5.2"},
    "released": "2026-11-09",
    "released_source": "https://platform.claude.com/docs/en/models/mythos-5-2/overview",
    "status": "limited",
    "pricing_state": "limited",
    "platform": "claude-api",
    "price": {
        "name": "Claude Mythos 5.2",
        "input": 8.0,
        "output": 40.0,
        "note_ja": "審査済み組織のみ（Cyber Verification Program 等）。Fable 5.2 と同一仕様・同一料金で、キャッシュ読込$0.20／書込$10.00、fast modeは$16/$80",
        "note_en": "Verified organizations only (e.g. the Cyber Verification Program). Same specs and rates as Fable 5.2; cache read $0.20, cache write $10.00, fast mode $16/$80",
        "label": "Anthropic",
        "provider": "Anthropic",
    },
    "shown_on": ["timeline", "pricing", "calculator"],
    "events": [],
    "timeline": {
        "ja_id": "claude-mythos-5-2",
        "en_id": "claude-mythos-5-2",
        "sec": 65,
        "title_ja": "Claude Mythos 5.2 — Fable 5.2 と同一仕様・同一料金、審査済み組織のみ利用可",
        "title_en": "Claude Mythos 5.2 — same specs and pricing as Fable 5.2, verified organizations only",
        "desc_ja": "Anthropic のモデルドキュメント（2026-12-03確認）で、Mythos 5.2 は「Anthropic’s verification programs（Cyber Verification Program 等）で検証された組織のみ利用可能」と明記された。仕様と料金は Fable 5.2 と同一で、100万トークンのコンテキスト・最大128K出力・入力$8.00／出力$40.00（USD/1Mトークン）、キャッシュ書込$10.00・読込$0.20、fast modeは$16.00／$80.00。バッチは入力$4.00。2026-11-09 の Fable 5.2 発表時に同時に登場しており、今回わかったのは「誰でも使えるモデルではない」という提供条件。利用するには用途に合うプログラムへ申請する。",
        "desc_en": "Anthropic’s model documentation (checked 2026-12-03) states that Claude Mythos 5.2 is available only to organizations verified through Anthropic’s verification programs, such as the Cyber Verification Program. Specifications and pricing are identical to Claude Fable 5.2: 1M-token context, 128K max output, $8.00 input / $40.00 output per 1M tokens, cache write $10.00 and cache read $0.20, fast mode $16.00 / $80.00, and Batch input $4.00. It appeared alongside Fable 5.2 on 2026-11-09; what the December documentation clarifies is the access condition — you must apply to the verification program that covers your use case.",
        "tag": {"label": "Anthropic", "class": "dot-anthropic"},
        "links": {
            "ja": [
                {"href": "https://platform.claude.com/docs/en/models/mythos-5-2/overview", "label": "Anthropic モデルドキュメント（Mythos 5.2）"},
                {"href": "https://platform.claude.com/docs/en/about-claude/pricing", "label": "Anthropic 料金ページ"},
            ],
            "en": [
                {"href": "https://platform.claude.com/docs/en/models/mythos-5-2/overview", "label": "Anthropic model documentation (Mythos 5.2)"},
                {"href": "https://platform.claude.com/docs/en/about-claude/pricing", "label": "Anthropic pricing"},
            ],
        },
    },
    "sources": [
        {"url": "https://platform.claude.com/docs/en/models/mythos-5-2/overview",
         "fetched_at": TODAY,
         "quote": "Claude Mythos 5.2 is available only to organizations verified through Anthropic’s verification programs, such as the Cyber Verification Program. It has the same specifications and pricing as Claude Fable 5.2."},
        {"url": "https://platform.claude.com/docs/en/about-claude/pricing",
         "fetched_at": TODAY,
         "quote": "Claude Mythos 5.2 | $8/ MTok | $40/ MTok | $10/ MTok | $16/ MTok | $0.20/ MTok"},
    ],
}

d["models"]["gemini-4-live"] = {
    "id": "gemini-4-live",
    "provider": "Google",
    "provider_class": "dot-google",
    "names": {"ja": "Gemini 4 Live", "en": "Gemini 4 Live"},
    "released": "2026-12-02",
    "released_source": "https://ai.google.dev/gemini-api/docs/changelog",
    "status": "ga",
    "pricing_state": "cur",
    "platform": "gemini-api",
    "price": {
        "name": "Gemini 4 Live",
        "input": 0.75,
        "output": 4.5,
        "note_ja": "Live API の音声モデル。テキスト入出力は$0.75/$4.50、音声は入力$3.00／出力$12.00（分単位も入力$0.005／出力$0.018）",
        "note_en": "Live API audio model. Text $0.75/$4.50; audio $3.00 input / $12.00 output (also $0.005 / $0.018 per minute)",
        "label": "Google",
        "provider": "google",
    },
    "shown_on": ["timeline", "pricing", "calculator"],
    "events": [],
    "timeline": {
        "ja_id": "gemini-4-live",
        "en_id": "gemini-4-live",
        "sec": 64,
        "title_ja": "Gemini 4 Live（gemini-4-live）— 音声入出力$3.00/$12.00、thinking_levelで推論を切替",
        "title_en": "Gemini 4 Live (gemini-4-live) — $3.00/$12.00 for audio, reasoning switchable via thinking_level",
        "desc_ja": "Gemini Live API に Gemini 4 Live が登場（2026-12-02）。既定の高速対話と深いバックグラウンド推論を1つのエンドポイントで扱い、thinking_level を省略（または MINIMAL）すると初回音声までの時間が Gemini 3.8 Live の3倍超高速になる。LOW／MEDIUM／HIGH を指定すると多段推論と非同期ツール利用が有効。2,000以上のプリセット音声、Tier 3 向けの声の複製、Proactive Video、send_context_update によるセッション途中の指示・ツール更新、電話向けVADの強化も追加された。料金は Gemini 3.8 Live と同額（公式）で、入力はテキスト$0.75・音声$3.00・画像/動画$1.00、出力はテキスト$4.50・音声$12.00（USD/1Mトークン）。無料枠あり。",
        "desc_en": "Gemini 4 Live arrived on the Gemini Live API on 2026-12-02. It unifies fast default dialogue and deeper background reasoning on a single endpoint: omitting thinking_level (or setting MINIMAL) makes time to first audio more than 3x faster than Gemini 3.8 Live, while LOW, MEDIUM or HIGH enables multi-step reasoning and asynchronous tool use. The release adds an extended library of over 2,000 preset voices, voice replication for Tier 3 projects, Proactive Video, mid-session instruction and tool updates via send_context_update, and upgraded telephony VAD. Google states that token pricing matches Gemini 3.8 Live: input $0.75 text, $3.00 audio and $1.00 image/video; output $4.50 text and $12.00 audio per 1M tokens. A free tier is available.",
        "tag": {"label": "Google", "class": "dot-google"},
        "links": {
            "ja": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API リリースノート（2026-12-02）"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API 料金"},
            ],
            "en": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API release notes (2 Dec 2026)"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API pricing"},
            ],
        },
    },
    "sources": [
        {"url": "https://ai.google.dev/gemini-api/docs/changelog", "fetched_at": TODAY,
         "quote": "Released Gemini 4 Live (gemini-4-live) on the Gemini Live API ... Token pricing matches Gemini 3.8 Live"},
        {"url": "https://ai.google.dev/gemini-api/docs/pricing", "fetched_at": TODAY,
         "quote": "Input price | Free of charge | $0.75 (text) $3.00 or $0.005/min (audio) $1.00 or $0.002/min (image/video) ... Output price (including thinking tokens) | Free of charge | $4.50 (text) $12.00 or $0.018/min (audio)"},
    ],
}

d["models"]["gemini-4-live-translate"] = {
    "id": "gemini-4-live-translate",
    "provider": "Google",
    "provider_class": "dot-google",
    "names": {"ja": "Gemini 4 Live Translate", "en": "Gemini 4 Live Translate"},
    "released": "2026-12-02",
    "released_source": "https://ai.google.dev/gemini-api/docs/changelog",
    "status": "ga",
    "pricing_state": "cur",
    "platform": "gemini-api",
    "price": {
        "name": "Gemini 4 Live Translate",
        "input": 3.5,
        "output": 21.0,
        "note_ja": "音声→音声の同時通訳専用。入力$3.50／出力$21.00（25トークン/秒換算で実効約$0.0368/分）",
        "note_en": "Speech-to-speech translation only. $3.50 input / $21.00 output (25 tokens per second of audio, about $0.0368 per minute)",
        "label": "Google",
        "provider": "google",
    },
    "shown_on": ["timeline", "pricing", "calculator"],
    "events": [],
    "timeline": {
        "ja_id": "gemini-4-live-translate",
        "en_id": "gemini-4-live-translate",
        "sec": 63,
        "title_ja": "Gemini 4 Live Translate（gemini-4-live-translate）— 70言語以上・入力$3.50／出力$21.00",
        "title_en": "Gemini 4 Live Translate (gemini-4-live-translate) — 70+ languages at $3.50/$21.00",
        "desc_ja": "Gemini Live API の音声→音声同時通訳モデル Gemini 4 Live Translate が公開（2026-12-02）。70言語以上・4,900以上の言語ペアに対応し、初回の待ち時間は Gemini 3.5 Live Translate のおよそ半分（2秒未満から開始）。複雑な言語ペアの精度と日常的な言い回し、話者のエコー処理が改善され、speechConfig で2,000以上のプリセット音声を任意に使える（既定は瞬時の声の複製＝話者照合）。Voices API で作成した音声は非対応。料金は Gemini 3.5 Live Translate と同額で、音声入力$3.50／音声出力$21.00（USD/1Mトークン、音声は25トークン/秒換算で実効約$0.0368/分）。無料枠あり、Tier 2／Tier 3 のレート上限は引き上げられた。",
        "desc_en": "Gemini 4 Live Translate, the speech-to-speech translation model on the Gemini Live API, launched on 2026-12-02. It covers more than 70 languages and over 4,900 language pairs, and initial wait time drops roughly in half compared with Gemini 3.5 Live Translate, starting in under two seconds. Accuracy and everyday phrasing improve across complex language pairs, speaker echo handling improves, and speechConfig optionally enables the extended library of over 2,000 preset voices while instant voice replication (speaker voice matching) stays the default; voices created via the Voices API are not supported. Google states that token pricing matches Gemini 3.5 Live Translate: $3.50 audio input and $21.00 audio output per 1M tokens (billed at 25 tokens per second of audio, about $0.0368 per minute). A free tier is available, with higher Tier 2 and Tier 3 rate limits.",
        "tag": {"label": "Google", "class": "dot-google"},
        "links": {
            "ja": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API リリースノート（2026-12-02）"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API 料金"},
            ],
            "en": [
                {"href": "https://ai.google.dev/gemini-api/docs/changelog", "label": "Gemini API release notes (2 Dec 2026)"},
                {"href": "https://ai.google.dev/gemini-api/docs/pricing", "label": "Gemini API pricing"},
            ],
        },
    },
    "sources": [
        {"url": "https://ai.google.dev/gemini-api/docs/changelog", "fetched_at": TODAY,
         "quote": "Released Gemini 4 Live Translate (gemini-4-live-translate) on the Gemini Live API for real-time speech-to-speech translation across more than 70 languages (4,900+ language pairs) ... Token pricing matches Gemini 3.5 Live Translate"},
        {"url": "https://ai.google.dev/gemini-api/docs/pricing", "fetched_at": TODAY,
         "quote": "Input price | Free of charge | $3.50 or $0.0053/min* (audio) ... Output price | Free of charge | $21.00 or $0.0315/min* (audio)"},
    ],
}

# ---------------- 2. pricing rows ----------------
tables = {t["anchor"]: t for t in d["pricing_tables"]}

mythos_ja = ('<tr><td class="model-name">Claude Mythos 5.2 </td><td class="price">$8.00</td>'
             '<td class="price">$10.00</td><td class="price">$0.20</td><td class="price">$40.00</td>'
             '<td>Anthropic の検証プログラム（Cyber Verification Program 等）で<strong>審査済みの組織のみ</strong>利用可'
             '（2026-12-03確認）。Fable 5.2 と同一仕様・同一料金（1Mコンテキスト／128K出力）。'
             'fast modeは$16/$80、Batchは入力$4/MTok <a href="/timeline/#claude-mythos-5-2" style="font-weight:700;">→年表</a></td>'
             '<td class="st-cell st-ltd">限定提供</td></tr>')
mythos_en = ('<tr><td class="model-name">Claude Mythos 5.2 </td><td class="price">$8.00</td>'
             '<td class="price">$10.00</td><td class="price">$0.20</td><td class="price">$40.00</td>'
             '<td>Available only to organizations verified through Anthropic’s verification programs (e.g. the Cyber Verification Program), confirmed 2026-12-03. '
             'Same specifications and rates as Fable 5.2 (1M context / 128K output). fast mode $16/$80; Batch input $4/MTok '
             '<a href="/en/timeline/#claude-mythos-5-2" style="font-weight:700;">→ timeline</a></td>'
             '<td class="st-cell st-ltd">Limited access</td></tr>')

live_ja = ('<tr><td class="model-name">Gemini 4 Live <br><small>(gemini-4-live)</small></td>'
           '<td class="price">$0.75</td><td class="price">—</td><td class="price">$4.50</td><td class="price">—</td>'
           '<td>2026-12-02公開（Live API の音声モデル）。上の単価は<strong>テキスト</strong>で、<strong>音声は入力$3.00／出力$12.00</strong>'
           '（分単位も入力$0.005／出力$0.018）、画像・動画の入力は$1.00。100万トークン全体にフラット単価。<strong>無料枠あり</strong>。'
           'thinking_level を省くと初回音声が3.8 Live比3倍超高速 <a href="/timeline/#gemini-4-live" style="font-weight:700;">→年表</a></td>'
           '<td class="st-cell st-cur">現行</td></tr>')
live_en = ('<tr><td class="model-name">Gemini 4 Live <br><small>(gemini-4-live)</small></td>'
           '<td class="price">$0.75</td><td class="price">—</td><td class="price">$4.50</td><td class="price">—</td>'
           '<td>Released 2026-12-02 (audio model on the Live API). The rates above are for <strong>text</strong>; <strong>audio is $3.00 input / $12.00 output</strong> '
           '(also $0.005 / $0.018 per minute) and image/video input is $1.00. Flat rate across the full 1M tokens. <strong>Free tier available.</strong> '
           'Omitting thinking_level makes time to first audio more than 3x faster than 3.8 Live '
           '<a href="/en/timeline/#gemini-4-live" style="font-weight:700;">→ timeline</a></td>'
           '<td class="st-cell st-cur">Current</td></tr>')

tr_ja = ('<tr><td class="model-name">Gemini 4 Live Translate <br><small>(gemini-4-live-translate)</small></td>'
         '<td class="price">$3.50</td><td class="price">—</td><td class="price">$21.00</td><td class="price">—</td>'
         '<td>2026-12-02公開（Live API の音声→音声同時通訳）。音声のみの課金で、入力$3.50／出力$21.00は'
         '<strong>25トークン/秒の音声換算で実効約$0.0368/分</strong>。70言語以上・4,900以上の言語ペア。'
         '初回待ちは3.5 Live Translate比で約半分（2秒未満）。<strong>無料枠あり</strong> '
         '<a href="/timeline/#gemini-4-live-translate" style="font-weight:700;">→年表</a></td>'
         '<td class="st-cell st-cur">現行</td></tr>')
tr_en = ('<tr><td class="model-name">Gemini 4 Live Translate <br><small>(gemini-4-live-translate)</small></td>'
         '<td class="price">$3.50</td><td class="price">—</td><td class="price">$21.00</td><td class="price">—</td>'
         '<td>Released 2026-12-02 (speech-to-speech translation on the Live API). Audio-only billing: $3.50 input / $21.00 output per 1M tokens, '
         'or <strong>about $0.0368 per minute</strong> at 25 tokens per second of audio. More than 70 languages and 4,900+ language pairs. '
         'Initial wait time is roughly half that of 3.5 Live Translate (under two seconds). <strong>Free tier available.</strong> '
         '<a href="/en/timeline/#gemini-4-live-translate" style="font-weight:700;">→ timeline</a></td>'
         '<td class="st-cell st-cur">Current</td></tr>')

ah = tables["ah"]["rows"]
ah.insert(1, {"ja": mythos_ja, "en": mythos_en, "state": "limited"})
gh = tables["gh"]["rows"]
gh.insert(1, {"ja": live_ja, "en": live_en, "state": "cur"})
gh.insert(2, {"ja": tr_ja, "en": tr_en, "state": "cur"})

# ---------------- 3. site_events ----------------
d["site_events"].append({
    "date": "2026-12-02",
    "kind": "model",
    "key": "gemini-4-live",
    "ja": "Gemini 4 Live／Gemini 4 Live Translate を掲載 — 2026-12-02に Gemini Live API で公開。Gemini 4 Live は音声入力$3.00／出力$12.00（テキストは$0.75/$4.50）、Gemini 4 Live Translate は音声の同時通訳で入力$3.50／出力$21.00（実効約$0.0368/分）。料金比較（/pricing/）・計算機・年表に追加",
    "en": "Added Gemini 4 Live and Gemini 4 Live Translate — released 2 Dec 2026 on the Gemini Live API. Gemini 4 Live is $3.00 input / $12.00 output for audio (text $0.75/$4.50); Gemini 4 Live Translate handles speech-to-speech translation at $3.50 input / $21.00 output (about $0.0368 per minute). Now in the pricing table (/en/pricing/), the calculator and the timeline",
})
d["site_events"].append({
    "date": "2026-12-02",
    "kind": "update",
    "key": "claude-mythos-5-2",
    "ja": "Claude Mythos 5.2 を掲載 — Fable 5.2 と同一仕様・同一料金（$8.00/$40.00）だが、Anthropic の検証プログラム（Cyber Verification Program 等）で審査済みの組織のみ利用可と公式ドキュメントで確認（2026-12-03）。料金比較では状態を「限定提供」で表示",
    "en": "Added Claude Mythos 5.2 — identical specs and rates to Fable 5.2 ($8.00/$40.00), but Anthropic’s model documentation (checked 3 Dec 2026) states it is available only to organizations verified through its verification programs, such as the Cyber Verification Program. The pricing table shows it as limited access",
})

# ---------------- 4. page chrome ----------------
for spec in d["page_chrome"]:
    p = spec["path"]
    if p == "pricing/index.html":
        spec["updated"] = TODAY
        spec["bar"] = ('<span class="dot">●</span>ページ更新: <time datetime="{date}">{date_text}</time> | '
                       '料金の確認日: Anthropic・Google (Gemini Live) = 2026-12-03 / OpenAI = 2026-11-26 / Qwen (Model Studio) = 2026-12-01 / '
                       'DeepSeek・Z.ai・Azure OpenAI = 2026-11-03 / Azure DeepSeek・Grok 4.6/4.7・Meta Model API・StepFun = 2026-11-05 | '
                       '出典は各セクション末尾のリンク参照。追加: <strong>Gemini 4 Live</strong>・<strong>Gemini 4 Live Translate</strong>'
                       '（2026-12-02公開・音声入出力は$3.00/$12.00と$3.50/$21.00）・<strong>Claude Mythos 5.2</strong>'
                       '（Fable 5.2 と同一料金の$8.00/$40.00、審査済み組織のみ）')
    elif p == "en/pricing/index.html":
        spec["updated"] = TODAY
        spec["bar"] = ('<span class="dot">●</span>Page updated: <time datetime="{date}">{date_text}</time> | '
                       'Pricing verified 2026-12-03 for Anthropic and Google (Gemini Live); 2026-11-26 for OpenAI; 2026-12-01 for Qwen (Alibaba Cloud Model Studio); '
                       '2026-11-03 for DeepSeek, Zhipu/Z.ai and Azure OpenAI; 2026-11-05 for Azure DeepSeek, Grok 4.6/4.7, Meta Model API and StepFun | '
                       'Primary-source links at the end of each section. Added: <strong>Gemini 4 Live</strong> and <strong>Gemini 4 Live Translate</strong> '
                       '(released 2 Dec 2026; audio at $3.00/$12.00 and $3.50/$21.00) and <strong>Claude Mythos 5.2</strong> '
                       '($8.00/$40.00 like Fable 5.2, verified organizations only)')
    elif p == "timeline/index.html":
        spec["updated"] = TODAY
        spec["bar"] = ('<span class="dot">●</span>最終更新: <time datetime="{date}">{date_text}</time> | 追加: '
                       'Gemini 4 Live・Gemini 4 Live Translate（2026-12-02公開・Live API の音声モデル）／'
                       'Claude Mythos 5.2（Fable 5.2 と同一仕様・同一料金、審査済み組織のみ） | '
                       '掲載: Gemini 4 Neon（2026-11-18 GA）・GPT-6.2 Astra for Law（2026-11-17）・GPT-6.2 Astra / Sol for Healthcare（2026-11-16） | '
                       '各項目に一次情報リンク掲載')
    elif p == "en/timeline/index.html":
        spec["updated"] = TODAY
        spec["bar"] = ('<span class="dot">●</span>Last updated: <time datetime="{date}">{date_text}</time> | Added: '
                       'Gemini 4 Live and Gemini 4 Live Translate (released 2 Dec 2026; audio models on the Live API) and '
                       'Claude Mythos 5.2 (same specs and rates as Fable 5.2, verified organizations only) | '
                       'Also listed: Gemini 4 Neon (GA 18 Nov 2026), GPT-6.2 Astra for Law (17 Nov 2026) and GPT-6.2 Astra / Sol for Healthcare (16 Nov 2026) | '
                       'Primary-source links per entry')

d["updated"] = TODAY
P.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print("models:", len(d["models"]), "ah rows:", len(tables["ah"]["rows"]), "gh rows:", len(tables["gh"]["rows"]))
for k in ("claude-mythos-5-2", "gemini-4-live", "gemini-4-live-translate"):
    r = d["models"][k]
    print(k, r["released"], r.get("released_source"), r["pricing_state"], r["sources"][0]["fetched_at"])
