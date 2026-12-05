#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-12-01 料金現行化（導入価格の終了を現在形に）。台帳+データ+HTMLを一括で直す。"""
import json, re, sys
from pathlib import Path

TODAY = "2026-12-01"
WS = Path("/workspace")
SITE = Path("/tmp/site")
LOG = []


def ok(msg):
    LOG.append(msg)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, o):
    Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")


def sub(s, pat, repl, want=1, label="", flags=re.S):
    out, n = re.subn(pat, repl, s, count=want, flags=flags)
    if n != want:
        raise SystemExit("FAIL %s: replaced %d, want %d" % (label, n, want))
    ok("sub %s x%d" % (label, n))
    return out


def write(rel, s):
    Path(SITE / rel).write_text(s, encoding="utf-8")
    ok("write %s" % rel)


def bump_dates(s, label):
    """updated-bar の可視日付と dateModified を今日に揃える（形式はそのまま）。"""
    n0 = len(re.findall(r'"dateModified"\s*:\s*"[0-9-]{10}"', s))
    s = re.sub(r'"dateModified"\s*:\s*"[0-9-]{10}"', '"dateModified": "%s"' % TODAY, s)
    s2, a = re.subn(r'(<time[^>]*datetime=")[0-9-]{10}(">)[0-9]{4}年[0-9]{1,2}月[0-9]{1,2}日(<)',
                    r'\g<1>%s\g<2>2026年12月1日\g<3>' % TODAY, s)
    s = s2
    s2, b = re.subn(r'(<time[^>]*datetime=")[0-9-]{10}(">)(January|February|March|April|May|June|July|August|September|October|November|December) [0-9]{1,2}, [0-9]{4}(<)',
                    r'\g<1>%s\g<2>December 1, 2026\g<3>' % TODAY, s)
    s = s2
    s2, c = re.subn(r'(<time[^>]*datetime=")[0-9-]{10}(">)[0-9]{4}-[0-9]{2}-[0-9]{2}(<)',
                    r'\g<1>%s\g<2>%s\g<3>' % (TODAY, TODAY), s)
    s = s2
    ok("dates %s: dateModified=%d bar=%d/%d/%d" % (label, n0, a, b, c))
    return s


# ------------------------------------------------------------------ 1. 台帳
f = load(WS / "data/facts.json")
f["updated"] = TODAY

m = f["models"]

# 1-1 Gemini 4 Argon（GA エントリ）: 現行価格を持たせる
m["gemini-4-argon"]["price"] = {
    "name": "Gemini 4 Argon", "input": 4.0, "output": 20.0,
    "note_ja": "現行価格（2026-12-01から）。キャッシュ入力$0.20（暗黙キャッシュのみ）。無料枠なし",
    "note_en": "Current price from 2026-12-01. Cached input $0.20 (implicit caching only). No free tier",
    "label": "Google", "provider": "google",
}
m["gemini-4-argon"]["timeline"]["desc_ja"] = (
    "<strong>料金</strong>: 入力$4.00・出力$20.00（思考トークン含む）・コンテキストキャッシュ$0.20（USD/1M）。"
    "いずれも<strong>2026年12月1日からの現行価格</strong>で、2026年11月30日までは導入価格（$2.00／$10.00／$0.10）だった。"
    "<strong>暗黙キャッシュのみ</strong>対応（明示キャッシュは非対応）、無料枠は「Not available」。<br>"
    "<strong>仕様</strong>: コンテキストウィンドウ1,048,576（入力と出力の統合上限）・最大出力65,536（同期）、long decodeで最大1,048,576。"
    "モデルID <code>gemini-4-argon</code>、ステータスはStable（GA＝一般提供）。公式モデルページの記載は「Latest update: October 2026」。<br>"
    "<strong>位置づけ</strong>: 複雑なソフトウェアエンジニアリング、数学・科学の難問、自律的なマルチステップエージェント、長い出力（long decode）向けのフラッグシップ推論モデル。"
    '<span class="tl-price-badge">$4.00 / $20.00（キャッシュ$0.20）</span>'
)
m["gemini-4-argon"]["timeline"]["desc_en"] = (
    "<strong>Pricing</strong>: $4.00 input / $20.00 output (including thinking tokens) / $0.20 context caching per 1M tokens. "
    "These are the <strong>current rates since December 1, 2026</strong>; through November 30, 2026 the introductory rates were $2.00 / $10.00 / $0.10. "
    "<strong>Implicit caching only</strong> (explicit caching is not supported) and no free tier (&ldquo;Not available&rdquo;).<br>"
    "<strong>Specs</strong>: 1,048,576-token context window (a unified input and output limit), 65,536 max output synchronously and up to 1,048,576 with long decode. "
    "Model ID <code>gemini-4-argon</code>, status Stable (GA); the official model page states &ldquo;Latest update: October 2026&rdquo;.<br>"
    "<strong>Positioning</strong>: built for complex software engineering, hard maths and science, autonomous multi-step agents and long decode."
    '<span class="tl-price-badge">$4.00 / $20.00 (cache $0.20)</span>'
)

# 1-2 Argon 発表エントリ（計算機に出ている価格を現行値へ）
m["gemini-4-argon-announced"]["price"].update({
    "input": 4.0, "output": 20.0,
    "note_ja": "現行価格（2026-12-01から）。キャッシュ入力$0.20。導入価格（$2/$10）は2026-11-30で終了",
    "note_en": "Current price from 2026-12-01. Cached input $0.20. Intro rates ($2/$10) ended 2026-11-30",
})

# 1-3 Carbon（GA エントリ / 発表エントリ）
for key in ("gemini-4-carbon-ga", "gemini-4-carbon"):
    m[key]["price"].update({
        "input": 4.0, "output": 20.0,
        "note_ja": "現行価格（2026-12-01から）。キャッシュ$0.20（暗黙のみ）。Batch API非対応・無料枠なし",
        "note_en": "Current price from 2026-12-01. Cache $0.20 (implicit only). No Batch API, no free tier",
    })

m["gemini-4-carbon-ga"]["timeline"]["desc_ja"] = (
    "2026-11-03時点では限定提供（cyber defenders・Fairwind）で、公式料金ページにモデル行がありませんでした。"
    "今回の公式ブログは「Today, we're making Gemini 4 Carbon available to developers, enterprises, scientists, and consumers.」と発表し、"
    "Google AI Studio・Gemini for business のAPIで<strong>支払いのある開発者・企業すべて</strong>が利用可能になりました。"
    "料金は<strong>入力$4.00 / 出力$20.00</strong>、コンテキストキャッシュ$0.20（USD/1M・2026年12月1日からの現行価格。"
    "11月30日までは導入価格$2.00/$10.00/$0.10）。ただしCarbonは<strong>Batch API非対応</strong>（公式料金ページに「Batch API isn't supported」）。"
    '<span class="tl-price-badge">$4.00 / $20.00（キャッシュ$0.20）</span>'
)
m["gemini-4-carbon-ga"]["timeline"]["desc_en"] = (
    "As of 2026-11-03 Carbon was invitation-only (cyber defenders and the Fairwind programme) and had no model row on the official pricing page. "
    "The official blog now says &ldquo;Today, we&#39;re making Gemini 4 Carbon available to developers, enterprises, scientists, and consumers.&rdquo;, "
    "so any paying developer or business can use it through Google AI Studio and the Gemini for business API. "
    "Pricing is <strong>$4.00 input / $20.00 output</strong> with $0.20 context caching per 1M tokens (current rates since December 1, 2026; "
    "the introductory $2.00/$10.00/$0.10 applied through November 30). Carbon does <strong>not</strong> support the Batch API "
    "(&ldquo;Batch API isn&#39;t supported&rdquo; on the official pricing page)."
    '<span class="tl-price-badge">$4.00 / $20.00 (cache $0.20)</span>'
)

# 発表エントリは「発表時点の記録」に寄せ、現在の状態へポインタを置く
m["gemini-4-carbon"]["timeline"]["desc_ja"] = (
    "<strong>2026-10-28 発表時点の記録</strong>。発表時は限定提供で、公式料金ページにモデル行は無かった（アクセスは trusted cyber defenders と "
    "Fairwind Program 経由の trusted partners に限定。開発者・企業・消費者向けは「as soon as possible」）。"
    "<strong>その後 2026-11-10 に一般提供（GA）となり、公式料金ページにモデル行が追加</strong>された（入力$4.00／出力$20.00／キャッシュ$0.20。"
    "2026-11-10 のエントリ参照）。<br>"
    "<strong>ベンチ</strong>: Artificial Analysis Intelligence Index v5.0 で59・1位（Artificial Analysisの指標）。SEC-bench Pro 88.2%（sec-bench）・"
    "ExploitGym 54.8%（sunblaze-ucb/exploitgym）・CWE-bench 71.0%（Collinear）はいずれも外部ベンチで、公式は「evaluated without guardrails」"
    "（ガードレール無しの評価）と明記。WebDev Arenaは1768で4位（+89 elo）。「Argon比で安全なコード生成の成功率2倍超」「Chromeチームが他社フラッグシップ比10倍超のパッチ品質」"
    "はGoogle社内・提携先の主張。"
    '<span class="tl-price-badge">現行 $4.00 / $20.00（キャッシュ$0.20）</span>'
)
m["gemini-4-carbon"]["timeline"]["desc_en"] = (
    "<strong>Record of the October 28, 2026 announcement.</strong> At that point access was limited (trusted cyber defenders and trusted partners "
    "through the Fairwind Program), developer/business/consumer access was &ldquo;as soon as possible&rdquo;, and the official pricing page had no Carbon row. "
    "<strong>On 2026-11-10 Carbon went generally available and a model row was added</strong> to the official pricing page ($4.00 input / $20.00 output / "
    "$0.20 cache per 1M tokens; see the 2026-11-10 entry).<br>"
    "<strong>Benchmarks</strong>: #1 at 59 on Artificial Analysis Intelligence Index v5.0 (Artificial Analysis's own index). SEC-bench Pro 88.2% (sec-bench), "
    "ExploitGym 54.8% (sunblaze-ucb/exploitgym) and CWE-bench 71.0% (Collinear) are third-party benchmarks, and Google notes they were "
    "&ldquo;evaluated without guardrails&rdquo;. WebDev Arena: #4 at 1768 (+89 elo). Claims such as &ldquo;more than 2x uplift&rdquo; in secure code generation "
    "versus Argon and the Chrome team's &ldquo;more than 10X better&rdquo; patch quality are Google-internal or partner claims."
    '<span class="tl-price-badge">Now $4.00 / $20.00 (cache $0.20)</span>'
)

# 1-4 GPT-5.6 Sol: プロモ終了 → 通常価格
sol_note_ja = ("旧版（2026-09-22にGPT-6 Solへ後継）。プロモ価格$4/$20は2026-11-30で終了し、通常価格$5.00/$30.00に戻った。"
               "現行の公式料金表に本モデルの行は無い（2026-12-01確認）。キャッシュ単価は未確認")
sol_note_en = ("Legacy (superseded by GPT-6 Sol on 2026-09-22). The $4/$20 promo ended on 2026-11-30 and the list price is back at $5.00/$30.00. "
               "Not listed in the current official price tables (checked 2026-12-01); cached input rate unconfirmed")
m["gpt-5-6-sol"]["price"].update({"input": 5.0, "output": 30.0, "note_ja": sol_note_ja, "note_en": sol_note_en})

if "gpt-5-6-sol-promo" in m:
    t = m["gpt-5-6-sol-promo"]["timeline"]
    t["title_ja"] = "GPT-5.6 Sol プロモ価格 — $4/$20（2026-11-30で終了）"
    t["title_en"] = "GPT-5.6 Sol promo price — $4/$20 (ended 2026-11-30)"
    t["desc_ja"] = ("フラッグシップSolを$5→$4（入力）/ $30→$20（出力）に値下げ（3ヶ月間）。Fast mode・long-context・Batch/Flexにも適用。"
                    "旧標準$5/$30。プロモは<strong>2026-11-30で終了</strong>し、通常価格$5.00/$30.00に戻った。"
                    '<span class="tl-price-badge">$4/$20 → 終了（通常 $5/$30）</span>')
    t["desc_en"] = ("Flagship Sol cut from $5→$4 input / $30→$20 output for 3 months. Applies to Fast mode, long-context, and Batch/Flex too. "
                    "The promo <strong>ended on 2026-11-30</strong> and list pricing returned to $5.00/$30.00."
                    '<span class="tl-price-badge">$4/$20 → ended (list $5/$30)</span>')

# 1-5 Gemini 2.5 Flash ルーティングの時制
mp = m["gemini-2-5-flash"]["price"]
mp["note_ja"] = ("配布元は Gemini API（ai.google.dev の従量課金）。2026-12-01 以降、API リクエストは 3.5 Flash-Lite へ自動ルーティングされ、"
                 "3.5 Flash-Lite の単価で課金される")
mp["note_en"] = ("Priced on the Gemini API (ai.google.dev pay-as-you-go). Since 2026-12-01, API requests auto-route to 3.5 Flash-Lite "
                 "and are billed at 3.5 Flash-Lite rates")

# 1-6 料金比較表の行
rows0 = f["pricing_tables"][0]["rows"]
rows0[11]["ja"] = (
    '<tr><td class="model-name">GPT-5.6 Sol </td><td class="price">$5.00</td><td class="price">—</td>'
    '<td class="price">$30.00</td><td>GPT-6 Solの前世代（<strong>旧版</strong>）。$4.00/$20.00のプロモは2026-11-30で終了し通常価格に戻った。'
    '現行の公式料金表に本モデルの行は無い（2026-12-01確認）· キャッシュ単価は未確認 '
    '<a href="/gpt-5-6-sol/" style="font-weight:700;">→詳細ページ</a></td><td class="st-cell st-old">旧版</td></tr>'
)
rows0[11]["en"] = (
    '<tr><td class="model-name">GPT-5.6 Sol </td><td class="price">$5.00</td><td class="price">—</td>'
    '<td class="price">$30.00</td><td>Previous generation of GPT-6 Sol (<strong>legacy</strong>). The $4.00/$20.00 promo ended on 2026-11-30 '
    'and list pricing resumed. Not listed in the current official price tables (checked 2026-12-01); cached rate unconfirmed '
    '<a href="/en/gpt-5-6-sol/" style="font-weight:700;">→Deep dive</a></td><td class="st-cell st-old">Legacy</td></tr>'
)

rows2 = f["pricing_tables"][2]["rows"]
rows2[2]["ja"] = (
    '<tr><td class="model-name">Gemini 4 Carbon <br><small>(gemini-4-carbon)</small></td>'
    '<td class="price">$4.00</td><td class="price">—</td><td class="price">$20.00</td><td class="price">—</td>'
    '<td>2026-11-10に一般提供（公式「available to developers, enterprises, scientists, and consumers」）。キャッシュは<strong>暗黙キャッシュのみ</strong>（$0.20）。'
    '<strong>Batch API非対応</strong>・無料枠なし。コンテキスト長は未確認。'
    '<a href="/gemini-4-carbon/" style="font-weight:700;">→詳細</a> <a href="/timeline/" style="font-weight:700;">→年表</a></td>'
    '<td class="st-cell st-cur">現行</td></tr>'
)
rows2[2]["en"] = (
    '<tr><td class="model-name">Gemini 4 Carbon <br><small>(gemini-4-carbon)</small></td>'
    '<td class="price">$4.00</td><td class="price">—</td><td class="price">$20.00</td><td class="price">—</td>'
    '<td>Generally available on 2026-11-10 ("available to developers, enterprises, scientists, and consumers"). <strong>Implicit caching only</strong> ($0.20). '
    '<strong>Batch API not supported</strong>, no free tier. Context length unconfirmed. '
    '<a href="/en/gemini-4-carbon/" style="font-weight:700;">→Deep dive</a> <a href="/en/timeline/" style="font-weight:700;">→timeline</a></td>'
    '<td class="st-cell st-cur">Current</td></tr>'
)
rows2[3]["ja"] = (
    '<tr><td class="model-name">Gemini 4 Argon <br><small>(gemini-4-argon)</small></td>'
    '<td class="price">$4.00</td><td class="price">—</td><td class="price">$20.00</td><td class="price">—</td>'
    '<td>2026年10月にGA（<code>gemini-4-argon</code>）。1Mコンテキスト・最大出力65,536（long decodeで最大1,048,576）。'
    'キャッシュは<strong>暗黙キャッシュのみ</strong>（$0.20）・無料枠なし。'
    '<a href="/gemini-4-argon/" style="font-weight:700;">→詳細</a> <a href="/timeline/" style="font-weight:700;">→年表</a></td>'
    '<td class="st-cell st-cur">現行</td></tr>'
)
rows2[3]["en"] = (
    '<tr><td class="model-name">Gemini 4 Argon <br><small>(gemini-4-argon)</small></td>'
    '<td class="price">$4.00</td><td class="price">—</td><td class="price">$20.00</td><td class="price">—</td>'
    '<td>GA in October 2026 (<code>gemini-4-argon</code>). 1M context, 65,536 max output (up to 1,048,576 with long decode). '
    '<strong>Implicit caching only</strong> ($0.20), no free tier. '
    '<a href="/en/gemini-4-argon/" style="font-weight:700;">→Deep dive</a> <a href="/en/timeline/" style="font-weight:700;">→timeline</a></td>'
    '<td class="st-cell st-cur">Current</td></tr>'
)
rows2[12]["en"] = rows2[12]["en"].replace(
    "Gemini API: from 2026-12-01, requests auto-route",
    "Gemini API: since 2026-12-01, requests auto-route")
rows2[12]["ja"] = rows2[12]["ja"].replace(
    "Gemini API：2026-12-01 から <a",
    "Gemini API：2026-12-01 以降、<a").replace(
    "へ自動ルーティング（3.5 Flash-Lite 料金で課金）",
    "へ自動ルーティングされ、3.5 Flash-Lite の単価で課金")

# 1-7 ページ外枠（pricing / timeline）の更新日と確認日
for sp in f["page_chrome"]:
    sp["updated"] = TODAY
    bar = sp.get("bar")
    if isinstance(bar, str):
        if "料金の確認日: OpenAI = 2026-11-26 / Anthropic・Google (Gemini)・DeepSeek・Z.ai・Azure OpenAI = 2026-11-03" in bar:
            sp["bar"] = bar.replace(
                "料金の確認日: OpenAI = 2026-11-26 / Anthropic・Google (Gemini)・DeepSeek・Z.ai・Azure OpenAI = 2026-11-03",
                "料金の確認日: OpenAI = 2026-11-26 / Google (Gemini) = 2026-12-01 / Anthropic・DeepSeek・Z.ai・Azure OpenAI = 2026-11-03")
        if "Pricing verified 2026-11-26 for OpenAI; 2026-11-03 for Anthropic, Google (Gemini), DeepSeek, Zhipu/Z.ai and Azure OpenAI" in bar:
            sp["bar"] = bar.replace(
                "Pricing verified 2026-11-26 for OpenAI; 2026-11-03 for Anthropic, Google (Gemini), DeepSeek, Zhipu/Z.ai and Azure OpenAI",
                "Pricing verified 2026-11-26 for OpenAI; 2026-12-01 for Google (Gemini); 2026-11-03 for Anthropic, DeepSeek, Zhipu/Z.ai and Azure OpenAI")

save(WS / "data/facts.json", f)
ok("facts.json saved")

# ------------------------------------------------------------------ 2. price-sot
sot = load(WS / "data/price-sot.json")
sot["last_verified"] = TODAY
a = sot["models"]["gemini-4-argon"]
pr = a["price"]
pr["cache_miss_input"] = 4.0
pr["cache_hit_input"] = 0.2
pr["output"] = 20.0
for k in ("cache_miss_input_from_2026_12_01", "cache_hit_input_from_2026_12_01", "output_from_2026_12_01"):
    pr.pop(k, None)
save(WS / "data/price-sot.json", sot)
ok("price-sot.json saved")

# ------------------------------------------------------------------ 3. 計算機データ
calc = load(SITE / "data/models.json")
calc["updated"] = TODAY
by = {x.get("name"): x for x in calc["models"]}
def setcalc(name, inp, out, note_ja, note_en, label=None):
    if name not in by:
        ok("calc missing: %s" % name); return
    e = by[name]
    e["input"], e["output"] = inp, out
    e["note"], e["note_en"] = note_ja, note_en
    if label: e["label"] = label

setcalc("Gemini 4 Argon", 4.0, 20.0,
        "現行価格（2026-12-01〜）・暗黙キャッシュ$0.20・無料枠なし",
        "Current price (from 2026-12-01). Implicit cache $0.20. No free tier", "Google")
setcalc("Gemini 4 Carbon", 4.0, 20.0,
        "現行価格（2026-12-01〜）・暗黙キャッシュ$0.20・Batch非対応",
        "Current price (from 2026-12-01). Implicit cache $0.20. No Batch API", "Google")
setcalc("GPT-5.6 Sol", 5.0, 30.0,
        "旧版（GPT-6 Solへ後継）・プロモ$4/$20は2026-11-30で終了・通常$5/$30",
        "Legacy (superseded by GPT-6 Sol). Promo $4/$20 ended 2026-11-30; list $5/$30", "OpenAI")
Path(SITE / "data/models.json").write_text(json.dumps(calc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ok("data/models.json saved (updated=%s, %d models)" % (TODAY, len(calc["models"])))

# ------------------------------------------------------------------ 4. HTML
# ---- 4-1 Gemini 4 Argon JA
p = "gemini-4-argon/index.html"
s = (SITE / p).read_text(encoding="utf-8")

HERO_JA = '''<section class="hero-g4"><div class="container">
  <p class="price-flag">🚀 2026年10月 GA — 現行価格は<strong>入力$4.00／出力$20.00</strong>（2026年12月1日から）</p>
  <h1>Gemini <span>4 Argon</span></h1>
  <p class="lead">Googleのフラッグシップ推論モデル。公式は「複雑なソフトウェアエンジニアリング、深い数学・科学の問題解決、自律的なマルチステップエージェント、最大1Mトークンのlong decode」向けと説明しています。現行価格は<strong>入力$4.00／出力$20.00</strong>（USD/1Mトークン・思考トークン込み）で、無料枠はありません。</p>
  <p class="lead">後継の <strong>Gemini 4 Carbon</strong> は 2026-10-28 に発表、<strong>2026-11-10 に一般提供（GA）</strong>となり Gemini API から利用できます（<a href="/gemini-4-carbon/">詳細</a> / <a href="/timeline/#gemini-4-carbon">年表の該当項目</a>）。</p>
  <div class="quick-stats">
    <div class="stat"><div class="val">$4.00</div><div class="lbl">入力 / 1M tokens</div></div>
    <div class="stat"><div class="val">$20.00</div><div class="lbl">出力 / 1M tokens</div></div>
    <div class="stat"><div class="val">1,048,576</div><div class="lbl">コンテキスト（入出力統合）</div></div>
    <div class="stat"><div class="val">65,536</div><div class="lbl">最大出力（同期）</div></div>
  </div>
</div></section>'''

PRICE_JA = '''<section class="section" style="padding-top:0;" aria-labelledby="price-h">
<h2 class="section-title" id="price-h" style="font-size:1.2rem;">料金（USD / 1Mトークン・公式価格ページ）</h2>
<p class="section-sub">Gemini API の Standard モードの現行価格です。<a href="/pricing/">料金比較</a>の Google セクションと同じ値。導入価格（$2.00／$10.00／$0.10）は<strong>2026年11月30日で終了</strong>し、2026年12月1日から下表の単価になっています。</p>
<div class="table-wrap"><table><thead><tr><th>項目</th><th>単価（USD / 1Mトークン）</th></tr></thead><tbody>
<tr><td class="model-name">入力（Input price）</td><td class="price">$4.00</td></tr>
<tr><td class="model-name">出力（Output price・思考トークン含む）</td><td class="price">$20.00</td></tr>
<tr><td class="model-name">コンテキストキャッシュ（Context caching）</td><td class="price">$0.20</td></tr>
<tr><td class="model-name">無料枠（Free Tier）</td><td>なし（Not available）</td></tr>
</tbody></table></div>
<div class="quote">
  <em>“Input price | Not available | $2.00 through November 30, 2026. $4.00 starting December 1, 2026.”</em><br>
  <em>“Output price (including thinking tokens) | Not available | $10.00 through November 30, 2026. $20.00 starting December 1, 2026.”</em><br>
  <em>“Context caching price | Not available | $0.10 through November 30, 2026. $0.20 starting December 1, 2026. Implicit caching only (explicit caching is not supported).”</em>
  <span class="who">— Gemini Developer API「Pricing」Gemini 4 Argon / Standard（2026-12-01 確認）</span>
</div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">※ 上の引用は公式の原文のまま（期間を明記した表記）。この表の単価は<strong>2026年12月1日からの現行値</strong>です。gemini-4-argon について Batch・Priority など別モードの単価や長文入力の追加料金は公式価格ページ上で確認できていないため<strong>「未確認」</strong>とし、推測値は載せません。</p>
</section>'''

CALC_JA = '''<section class="section" style="padding-top:0;" aria-labelledby="calc-h">
<h2 class="section-title" id="calc-h" style="font-size:1.2rem;">コストの目安（当サイトの試算）</h2>
<p class="section-sub">単価×トークン数で計算した当サイトの試算です（公式の見積もりではありません）。出力単価には思考トークンが含まれるため、thinking を多用すると出力側が増えます。</p>
<div class="table-wrap"><table><thead><tr><th>使い方</th><th>試算（USD）</th></tr></thead><tbody>
<tr><td class="model-name">入力1M + 出力0.1M</td><td class="price">$6.00</td></tr>
<tr><td class="model-name">入力100K + 出力20K</td><td class="price">$0.80</td></tr>
<tr><td class="model-name">入力1M + 出力1M（long decode 級）</td><td class="price">$24.00</td></tr>
<tr><td class="model-name">キャッシュ読込1M（暗黙キャッシュ）</td><td class="price">$0.20</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">自分のトークン数での試算は<a href="/calculator/">トークン計算機</a>、キャッシュ課金の仕組みは<a href="/glossary/prompt-cache/">プロンプトキャッシュ</a>を参照してください。</p>
</section>'''

s = sub(s, r'<section class="hero-g4">.*?</section>', HERO_JA, label="argon-hero-ja")
s = sub(s, r'<section[^>]*aria-labelledby="price-h">.*?</section>', PRICE_JA, label="argon-price-ja")
s = sub(s, r'<section[^>]*aria-labelledby="calc-h">.*?</section>', CALC_JA, label="argon-calc-ja")
s = sub(s, r'<li><strong>入力\$2\.00・出力\$10\.00・キャッシュ\$0\.10は「導入価格」です。</strong>.*?</li>',
        '<li><strong>入力$4.00・出力$20.00・キャッシュ$0.20は現行価格です。</strong>公式の価格欄は「$2.00 through November 30, 2026. $4.00 starting December 1, 2026.」と期間を明記しており、2026年11月30日までは導入価格（$2.00／$10.00／$0.10）でした。表には現行値のみを載せています。</li>',
        label="argon-tl-li-ja")
s = sub(s, r'<li><strong>12月1日以降の単価は「予告」です。</strong>.*?</li>',
        '<li><strong>単価は2026年12月1日からの現行値です。</strong>公式の価格セルは「$2.00 through November 30, 2026. $4.00 starting December 1, 2026.」と期間を明記しており、11月30日までは導入価格でした。旧価格と現行価格を同じ表に並べず、本文は現行値のみで書いています。</li>',
        label="argon-unk-li-ja")
s = sub(s, r'料金（入力\$2・出力\$10／12月1日から\$4・\$20）', '料金（入力$4・出力$20）', want=3, label="argon-title-ja")
s = sub(s, r'(<meta name="description" content=")[^"]*(")',
        r'\g<1>Google Gemini 4 Argon（gemini-4-argon）の料金・仕様を公式ドキュメントの逐語で整理。入力$4.00・出力$20.00（思考トークン含む）・キャッシュ$0.20（2026年12月1日からの現行価格）。無料枠なし、コンテキスト1,048,576、最大出力65,536。2026年12月1日更新。\g<2>',
        label="argon-desc-ja")
s = sub(s, r'(<meta property="og:description" content=")[^"]*(")',
        r'\g<1>入力$4.00・出力$20.00（思考トークン含む）・キャッシュ$0.20（2026年12月1日からの現行価格）。無料枠なし・コンテキスト1,048,576・最大出力65,536。2026年12月1日更新。\g<2>',
        label="argon-ogdesc-ja")
# JSON-LD description も同じ文言へ（Article のみ）
def fix_jsonld(s, desc, headline_pat, headline_new, label):
    out = []
    i = 0
    n = 0
    for mm in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        out.append(s[i:mm.start()])
        raw = mm.group(1)
        try:
            obj = json.loads(raw)
        except Exception:
            out.append(mm.group(0)); i = mm.end(); continue
        objs = obj if isinstance(obj, list) else [obj]
        changed = False
        for o in objs:
            if not isinstance(o, dict):
                continue
            t = o.get("@type")
            if t in ("Article", "NewsArticle", "BlogPosting"):
                if "description" in o:
                    o["description"] = desc; changed = True
                if "headline" in o and headline_pat:
                    o["headline"] = re.sub(headline_pat, headline_new, o["headline"]); changed = True
                o["dateModified"] = TODAY; changed = True
        if changed:
            n += 1
            out.append('<script type="application/ld+json">' + json.dumps(objs if isinstance(obj, list) else objs[0], ensure_ascii=False, indent=2) + '</script>')
        else:
            out.append(mm.group(0))
        i = mm.end()
    out.append(s[i:])
    ok("jsonld %s: %d block(s)" % (label, n))
    return "".join(out)

s = fix_jsonld(s, "Google Gemini 4 Argon（gemini-4-argon）の料金・仕様。入力$4.00・出力$20.00・キャッシュ$0.20（2026年12月1日からの現行価格）、コンテキスト1,048,576、最大出力65,536。",
               r'料金（入力\$2・出力\$10／12月1日から\$4・\$20）', '料金（入力$4・出力$20）', "argon-ja")
BAR_JA = ('<div class="updated-bar" style="margin-top:2rem;"><span class="dot">●</span>最終更新: '
          '<time datetime="2026-12-01">2026年12月1日</time><br>出典: '
          '<a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Gemini Developer API — Pricing</a> · '
          '<a href="https://ai.google.dev/gemini-api/docs/models/gemini-4-argon" target="_blank" rel="noopener">モデルページ（gemini-4-argon）</a> · '
          '<a href="https://ai.google.dev/gemini-api/docs/changelog" target="_blank" rel="noopener">Changelog</a>（2026-12-01 に再取得） | '
          '<a href="/pricing/">料金比較</a> · <a href="/calculator/">計算機</a> · <a href="/timeline/">年表</a></div>')
s = sub(s, r'<div class="updated-bar"[^>]*>.*?</div>', BAR_JA, label="argon-bar-ja")
write(p, s)

# ---- 4-2 Gemini 4 Argon EN
p = "en/gemini-4-argon/index.html"
s = (SITE / p).read_text(encoding="utf-8")
HERO_EN = '''<section class="hero-g4"><div class="container">
  <p class="price-flag">🚀 GA in October 2026 — current pricing is <strong>$4.00 input / $20.00 output</strong> (since December 1, 2026)</p>
  <h1>Gemini <span>4 Argon</span></h1>
  <p class="lead">Google's flagship reasoning model. The official listing says it is built for complex software engineering, deep mathematical and scientific problem solving, autonomous multi-step agents, and long decode up to 1M tokens. Current pricing is <strong>$4.00 input / $20.00 output</strong> per 1M tokens (thinking tokens included), and there is no free tier.</p>
  <p class="lead">The successor, <strong>Gemini 4 Carbon</strong>, was announced on Oct 28, 2026 and <strong>became generally available on 2026-11-10</strong>; it is usable through the Gemini API (<a href="/en/gemini-4-carbon/">details</a> / <a href="/en/timeline/#gemini-4-carbon">timeline entry</a>).</p>
  <div class="quick-stats">
    <div class="stat"><div class="val">$4.00</div><div class="lbl">input / 1M tokens</div></div>
    <div class="stat"><div class="val">$20.00</div><div class="lbl">output / 1M tokens</div></div>
    <div class="stat"><div class="val">1,048,576</div><div class="lbl">context (input + output)</div></div>
    <div class="stat"><div class="val">65,536</div><div class="lbl">max output (synchronous)</div></div>
  </div>
</div></section>'''
PRICE_EN = '''<section class="section" style="padding-top:0;" aria-labelledby="price-h">
<h2 class="section-title" id="price-h" style="font-size:1.2rem;">Pricing (USD per 1M tokens, official pricing page)</h2>
<p class="section-sub">Current Gemini API Standard rates; the same values as the Google section of our <a href="/en/pricing/">pricing comparison</a>. The introductory rates ($2.00 / $10.00 / $0.10) <strong>ended on November 30, 2026</strong>, and the rates below apply from December 1, 2026.</p>
<div class="table-wrap"><table><thead><tr><th>Item</th><th>USD per 1M tokens</th></tr></thead><tbody>
<tr><td class="model-name">Input price</td><td class="price">$4.00</td></tr>
<tr><td class="model-name">Output price (thinking tokens included)</td><td class="price">$20.00</td></tr>
<tr><td class="model-name">Context caching price</td><td class="price">$0.20</td></tr>
<tr><td class="model-name">Free tier</td><td>Not available</td></tr>
</tbody></table></div>
<div class="quote">
  <em>“Input price | Not available | $2.00 through November 30, 2026. $4.00 starting December 1, 2026.”</em><br>
  <em>“Output price (including thinking tokens) | Not available | $10.00 through November 30, 2026. $20.00 starting December 1, 2026.”</em><br>
  <em>“Context caching price | Not available | $0.10 through November 30, 2026. $0.20 starting December 1, 2026. Implicit caching only (explicit caching is not supported).”</em>
  <span class="who">— Gemini Developer API “Pricing”, Gemini 4 Argon / Standard (checked 2026-12-01)</span>
</div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">The quotes above keep the official wording, which states both periods. The table lists <strong>only the current rates from December 1, 2026</strong>. Batch / Priority rates and any long-context surcharge for gemini-4-argon could not be confirmed on the official pricing page, so we mark them <strong>unconfirmed</strong> rather than estimating.</p>
</section>'''
CALC_EN = '''<section class="section" style="padding-top:0;" aria-labelledby="calc-h">
<h2 class="section-title" id="calc-h" style="font-size:1.2rem;">Cost examples (our calculation)</h2>
<p class="section-sub">Unit price × token count, calculated by us — not an official quote. Output pricing includes thinking tokens, so heavy thinking increases the output side.</p>
<div class="table-wrap"><table><thead><tr><th>Usage</th><th>Estimate (USD)</th></tr></thead><tbody>
<tr><td class="model-name">1M input + 0.1M output</td><td class="price">$6.00</td></tr>
<tr><td class="model-name">100K input + 20K output</td><td class="price">$0.80</td></tr>
<tr><td class="model-name">1M input + 1M output (long decode)</td><td class="price">$24.00</td></tr>
<tr><td class="model-name">1M cache reads (implicit)</td><td class="price">$0.20</td></tr>
</tbody></table></div>
<p style="font-size:.78rem;color:var(--c-muted);margin-top:.3rem;">Use the <a href="/en/calculator/">token calculator</a> for your own token counts, and <a href="/en/glossary/prompt-cache/">prompt caching</a> for how cache billing works.</p>
</section>'''
s = sub(s, r'<section class="hero-g4">.*?</section>', HERO_EN, label="argon-hero-en")
s = sub(s, r'<section[^>]*aria-labelledby="price-h">.*?</section>', PRICE_EN, label="argon-price-en")
s = sub(s, r'<section[^>]*aria-labelledby="calc-h">.*?</section>', CALC_EN, label="argon-calc-en")
s = sub(s, r'<li><strong>\$2\.00 input, \$10\.00 output and \$0\.10 caching are introductory prices\.</strong>.*?</li>',
        '<li><strong>Current rates are $4.00 input, $20.00 output and $0.20 caching.</strong> The official cells read “$2.00 through November 30, 2026. $4.00 starting December 1, 2026.”, so the introductory rates applied until November 30, 2026. The table lists current rates only.</li>',
        label="argon-tl-li-en")
s = sub(s, r'<li><strong>December 1 pricing is a forecast\.</strong>.*?</li>',
        '<li><strong>Rates are the current ones from December 1, 2026.</strong> The official cells state both periods (“$2.00 through November 30, 2026. $4.00 starting December 1, 2026.”); we did not mix old and new values in one table.</li>',
        label="argon-unk-li-en")
s = sub(s, r'(<meta name="description" content=")[^"]*(")',
        r'\g<1>Google Gemini 4 Argon (gemini-4-argon) pricing and specs, quoted from the official docs: $4.00 input / $20.00 output (thinking tokens included) / $0.20 caching from December 1, 2026. No free tier, 1,048,576 context, 65,536 max output. Updated December 1, 2026.\g<2>',
        label="argon-desc-en")
s = sub(s, r'(<meta property="og:description" content=")[^"]*(")',
        r'\g<1>$4.00 input / $20.00 output (thinking tokens included) / $0.20 caching — the current rates since December 1, 2026. No free tier, 1,048,576 context, 65,536 max output. Updated Dec 1, 2026.\g<2>',
        label="argon-ogdesc-en")
s = fix_jsonld(s, "Google Gemini 4 Argon (gemini-4-argon): $4.00 input / $20.00 output / $0.20 cache per 1M tokens (current rates since December 1, 2026), 1,048,576 context, 65,536 max output.",
               None, None, "argon-en")
BAR_EN = ('<div class="updated-bar" style="margin-top:2rem;"><span class="dot">●</span>Last updated: '
          '<time datetime="2026-12-01">December 1, 2026</time><br>Sources: '
          '<a href="https://ai.google.dev/gemini-api/docs/pricing" target="_blank" rel="noopener">Gemini Developer API — Pricing</a> · '
          '<a href="https://ai.google.dev/gemini-api/docs/models/gemini-4-argon" target="_blank" rel="noopener">Model page (gemini-4-argon)</a> · '
          '<a href="https://ai.google.dev/gemini-api/docs/changelog" target="_blank" rel="noopener">Changelog</a> (re-fetched 2026-12-01) | '
          '<a href="/en/pricing/">Pricing</a> · <a href="/en/calculator/">Calculator</a> · <a href="/en/timeline/">Timeline</a></div>')
s = sub(s, r'<div class="updated-bar"[^>]*>.*?</div>', BAR_EN, label="argon-bar-en")
write(p, s)

# ---- 4-3 GPT-5.6 Sol（プロモ終了の明示）
p = "gpt-5-6-sol/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<p class="price-flag">.*?</p>',
        '<p class="price-flag">💰 価格 — プロモ価格 $4.00 / $20.00 は<strong>2026年11月30日で終了</strong>し、通常価格$5.00 / $30.00に戻りました（後継は GPT-6 Sol・2026-09-22）</p>',
        label="sol-flag-ja")
for old, new in [
    ('少なくとも2026年11月21日まで', '2026年11月30日で終了'),
    ('少なくとも2026-11-21まで', '2026-11-30で終了'),
    ('2026-11-21まで', '2026-11-30で終了'),
]:
    s = s.replace(old, new)
s = bump_dates(s, "sol-ja")
write(p, s)

p = "en/gpt-5-6-sol/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<p class="price-flag">.*?</p>',
        '<p class="price-flag">💰 Pricing — the $4.00 / $20.00 promo <strong>ended on November 30, 2026</strong>; list pricing is back at $5.00 / $30.00 (superseded by GPT-6 Sol on 2026-09-22)</p>',
        label="sol-flag-en")
for old, new in [
    ('valid at least through November 21, 2026', 'the promo ended November 30, 2026'),
    ('promo $4/$20 through Nov 21, 2026', 'promo $4/$20 ended Nov 30, 2026'),
    ('at least through Nov 21, 2026', 'ended Nov 30, 2026'),
    ('at least through 2026-11-21', 'ended 2026-11-30'),
]:
    s = s.replace(old, new)
s = bump_dates(s, "sol-en")
write(p, s)

# ---- 4-4 /prompt-cache-pricing/
p = "prompt-cache-pricing/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<tr><td>Google</td><td class="model-name">Gemini 4 Argon</td>.*?</tr>',
        '<tr><td>Google</td><td class="model-name">Gemini 4 Argon</td><td class="price">$4.00</td><td class="price">$0.20</td>'
        '<td>95%減（入力単価の5%）</td><td>記載なし（暗黙キャッシュのみ）</td><td>記載なし</td><td>未確認</td>'
        '<td>保存料 $0.50/1M/時（12/31まで）→$1.00</td></tr>', label="pc-row-ja")
s = s.replace('入力/出力単価（$2.00/$10.00）', '入力/出力単価（$4.00/$20.00）')
s = bump_dates(s, "pc-ja")
write(p, s)

p = "en/prompt-cache-pricing/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<tr><td>Google</td><td class="model-name">Gemini 4 Argon</td>.*?</tr>',
        '<tr><td>Google</td><td class="model-name">Gemini 4 Argon</td><td class="price">$4.00</td><td class="price">$0.20</td>'
        '<td>95% off (5% of input)</td><td>Not listed (implicit caching only)</td><td>Not listed</td><td>Not confirmed</td>'
        '<td>Storage $0.50/1M/hour (to 31 Dec) then $1.00</td></tr>', label="pc-row-en")
s = s.replace("its input/output rates ($2.00/$10.00)", "its input/output rates ($4.00/$20.00)")
s = bump_dates(s, "pc-en")
write(p, s)

# ---- 4-5 /batch-api-pricing/
p = "batch-api-pricing/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<tr><td>Google<br><small>Gemini Batch API</small></td>.*?</tr>',
        '<tr><td>Google<br><small>Gemini Batch API</small></td>'
        '<td>モデル別一覧は<strong>未確認</strong>。Gemini 4 Carbon は「Batch API isn&#39;t supported」</td>'
        '<td><strong>50%減</strong></td>'
        '<td>Gemini 4 Argon 入力$4.00／出力$20.00（2026-12-01からの現行価格）</td>'
        '<td>$2.00／$10.00<br><small>（計算値）</small></td>'
        '<td>目標24時間（多くの場合はそれより速い）</td><td>未確認</td>'
        '<td>入力ファイル最大2GB／インラインは20MB未満</td>'
        '<td><a href="https://ai.google.dev/gemini-api/docs/batch-mode" target="_blank" rel="noopener">Batch API</a>（12-01）</td></tr>',
        label="batch-row-ja")
s = s.replace('Gemini 4 Argon は11/30まで）', 'Gemini 4 Argon は2026-12-01からの現行価格）')
s = s.replace('Argon $2.00／$10.00', 'Argon $4.00／$20.00')
s = sub(s, r'<tr><td class="model-name">Gemini 4 Argon（\$2\.00／\$10\.00）</td>.*?</tr>',
        '<tr><td class="model-name">Gemini 4 Argon（$4.00／$20.00）</td><td class="price">$1,200 + $800 = $2,000</td><td class="price">$1,000</td><td class="price">−$1,000</td></tr>',
        label="batch-ex-ja")
s = bump_dates(s, "batch-ja")
write(p, s)

p = "en/batch-api-pricing/index.html"
s = (SITE / p).read_text(encoding="utf-8")
s = sub(s, r'<tr><td>Google<br><small>Gemini Batch API</small></td>.*?</tr>',
        '<tr><td>Google<br><small>Gemini Batch API</small></td>'
        '<td>Model-by-model list <strong>not confirmed</strong>. Gemini 4 Carbon: "Batch API isn&#39;t supported"</td>'
        '<td><strong>50% off</strong></td>'
        '<td>Gemini 4 Argon $4.00 in / $20.00 out (current rates from 2026-12-01)</td>'
        '<td>$2.00 / $10.00<br><small>(calculated)</small></td>'
        '<td>Target turnaround 24 hours (usually much quicker)</td><td>Not confirmed</td>'
        '<td>Input file up to 2GB / inline requests under 20MB</td>'
        '<td><a href="https://ai.google.dev/gemini-api/docs/batch-mode" target="_blank" rel="noopener">Batch API</a> (12-01)</td></tr>',
        label="batch-row-en")
s = s.replace('Gemini 4 Argon at its introductory price through Nov 30', 'Gemini 4 Argon at its current rates from 2026-12-01')
s = s.replace('Argon $2.00 / $10.00', 'Argon $4.00 / $20.00')
s = sub(s, r'<tr><td class="model-name">Gemini 4 Argon \(\$2\.00 / \$10\.00\)</td>.*?</tr>',
        '<tr><td class="model-name">Gemini 4 Argon ($4.00 / $20.00)</td><td class="price">$1,200 + $800 = $2,000</td><td class="price">$1,000</td><td class="price">-$1,000</td></tr>',
        label="batch-ex-en")
s = bump_dates(s, "batch-en")
write(p, s)

# ---- 4-6 calculator / jpy-pricing の日付
for rel, label in [("calculator/index.html", "calc-ja"), ("en/calculator/index.html", "calc-en"),
                   ("jpy-pricing/index.html", "jpy-ja"), ("en/jpy-pricing/index.html", "jpy-en")]:
    s = (SITE / rel).read_text(encoding="utf-8")
    s = bump_dates(s, label)
    write(rel, s)

# ---- 4-7 sitemap lastmod を揃える
sm = (SITE / "sitemap.xml").read_text(encoding="utf-8")
for rel in ["calculator/", "en/calculator/", "jpy-pricing/", "en/jpy-pricing/",
            "gpt-5-6-sol/", "en/gpt-5-6-sol/", "prompt-cache-pricing/", "en/prompt-cache-pricing/",
            "batch-api-pricing/", "en/batch-api-pricing/", "gemini-4-argon/", "en/gemini-4-argon/"]:
    url = "https://llm.okamomedia.tokyo/" + rel
    pat = r"(<loc>%s</loc>\s*<lastmod>)[0-9-]{10}(</lastmod>)" % re.escape(url)
    sm, n = re.subn(pat, r"\g<1>%s\g<2>" % TODAY, sm)
    ok("sitemap %s: %d" % (rel, n))
(SITE / "sitemap.xml").write_text(sm, encoding="utf-8")

print("\n".join(LOG))
print("DONE-APPLY")
