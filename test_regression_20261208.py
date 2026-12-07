"""2026-12-08 の回帰テスト — 「毎朝52枚のOGカードを描き直す」運用を止める。

okamo 指摘（12-08 の日報から）:
    「audit_og_cards の v-today は『?v=今日』を全50ページに要求する。だから毎朝の
     自己点検は ERROR 150件前後で始まる。故障じゃない、前日の ?v= が残っているだけだ。
     ただし今日はそのせいで PNG 52枚の再描画を強いられた。毎日これをやるのは馬鹿げている。」

真因:
    `?v=` は**キャッシュバスター**で、値は「その画像を最後に描いた日（generated）」。
    ところが audit_og_cards の rule 10 だけが「今日」を要求していた
    （render_site.py / check_site_pages.py / make_og_cards.py は元から generated を見ている）。
    そのため毎朝 ERROR 約150件 → 消すために `make_og_cards --all` → 52枚描き直し
    → `generated` が全ページ当日に揃う → `as_of` を持たない28ページで
    page_audit R5（キービジュアルの鮮度）が**永久に緑**（静かな緑の再来）。

このテストが見るもの:
  ① `?v=` の期待値は generated（今日ではない）。描き直していないページは ERROR にしない
  ② 逆に、`?v=` が generated と食い違う本物の不整合は今も ERROR（緩めすぎていない）
  ③ `generated` が無い spec は「決められない」と1件だけ言う
  ④ make_og_cards は画素が同じなら `generated` を動かさない（`?v=` を無駄に変えない）
  ⑤ make_og_cards は facts を直した時だけ `as_of` をページの日付まで進める
     （描き直しただけで鮮度を緑にしない）
  ⑥ page_audit R5 は as_of だけで判定する（generated へのフォールバックをしない）
  ⑦ grep_workspace が /workspace 配下を引ける（12-08 に file_read の search で10回空振り）
  ⑧ 公開中の og_specs は全ページが as_of を持つ（スナップショットがある時だけ）

ネットワーク・AWS・LLM は使わない（一時ディレクトリで完結）。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import page_audit  # noqa: E402
import tools  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AUDIT = _load(os.path.join(ROOT, "tools", "audit_og_cards.py"), "audit_og_cards_t")
MAKE = _load(os.path.join(ROOT, "tools", "make_og_cards.py"), "make_og_cards_t")

PAGE_HTML = (
    '<html><head><script type="application/ld+json">'
    '{"@type":"Article","dateModified":"2026-12-06"}</script>'
    '<meta property="og:image" content="https://llm.okamomedia.tokyo/assets/og/ja-pricing.png?v=%s">'
    '<meta property="twitter:image" content="https://llm.okamomedia.tokyo/assets/og/ja-pricing.png?v=%s">'
    '</head><body>'
    '<div class="updated-bar"><time datetime="2026-12-06">2026年12月6日</time></div>'
    '<figure class="key-visual"><img src="/assets/og/ja-pricing.png?v=%s"></figure>'
    '<h1>料金</h1></body></html>'
) % ("20261206", "20261206", "20261206")


# ---------------------------------------------------------------- ① ② ③ ?v= の期待値
print("[1] audit_og_cards の ?v= は generated と比較する（今日ではない）")
spec = {"image": "ja-pricing.png", "generated": "2026-12-06"}
errs, ok, figs = AUDIT.v_wire_errors("pricing/index.html", spec, PAGE_HTML)
check("generated と一致する ?v= は ERROR 0（今日ではない日付でも通る）", errs == [], str(errs))
check("3点すべてを数える", ok == {"og:image": 1, "twitter:image": 1,
                                  "figure.key-visual": 1}, str(ok))
check("ヒーロー欠落は WARN 側（figs）に出ない", figs == [], str(figs))

errs, ok, _ = AUDIT.v_wire_errors("pricing/index.html", spec, PAGE_HTML.replace("20261206", "20261201"))
check("generated と違う ?v= は ERROR（緩めすぎていない）", len(errs) == 3, str(errs))

errs, _, _ = AUDIT.v_wire_errors("pricing/index.html", {"image": "ja-pricing.png"},
                                 PAGE_HTML)
check("generated が無ければ「決められない」を1件だけ出す",
      len(errs) == 1 and "generated" in errs[0], str(errs))

check("期待値を『今日』にするコードが残っていない",
      "want_v = '?v=' + today" not in open(
          os.path.join(ROOT, "tools", "audit_og_cards.py"), encoding="utf-8").read())

_nohero = "<html><body><h1>x</h1></body></html>"
errs, _, figs = AUDIT.v_wire_errors("changelog/index.html", spec, _nohero)
check("ヒーローを置かないテンプレート（一覧）は figure 欠落だけ WARN",
      any("key-visual" in f for f in figs), str(figs))
check("og:image の欠落は ERROR のまま", any("og:image" in e for e in errs), str(errs))


# ---------------------------------------------------------------- ④ ⑤ make_og_cards
print("[2] make_og_cards は中身が変わっていないカードの generated を動かさない")
tmp = tempfile.mkdtemp(prefix="ogtest_")
site = os.path.join(tmp, "site")
os.makedirs(os.path.join(site, "pricing"), exist_ok=True)
os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
os.makedirs(os.path.join(tmp, "svg"), exist_ok=True)
os.makedirs(os.path.join(site, "assets", "og"), exist_ok=True)

page_path = os.path.join(site, "pricing", "index.html")
with open(page_path, "w", encoding="utf-8") as fh:
    fh.write(PAGE_HTML)

specs_path = os.path.join(tmp, "data", "og_specs.json")
spec_one = {
    "kicker": "LLM Data Hub",
    "title": "料金比較",
    "facts": ["入力 $1.50 / 出力 $7.50", "5社を横並びで比較"],
    "image": "ja-pricing.png",
    "url": "llm.okamomedia.tokyo/pricing/",
    "generated": "2026-01-01",
    "digest": MAKE.__dict__ and None,
}
spec_one["digest"] = __import__("hashlib").sha256(
    "\n".join([spec_one["kicker"], spec_one["title"]] + spec_one["facts"]).encode()).hexdigest()[:12]
with open(specs_path, "w", encoding="utf-8") as fh:
    json.dump({"pages": {"pricing/index.html": spec_one}, "updated": "2026-01-01"},
              fh, ensure_ascii=False)

SITE = site
SVG = os.path.join(tmp, "svg")


class _Meta(dict):
    pass


def _fake_render(_spec, out_path):
    """og_card.render の代わり。呼ばれるたび同じ中身を書く（画素が変わらない状況）。"""
    with open(out_path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\nFAKE")
    return {"burned": _spec["facts"], "burned_sha": "same", "png_md5": "same",
            "dropped_facts": [], "title_size": 40, "fact_size": 24, "bottom_y": 500}


MAKE._render = _fake_render
MAKE.SITE = site
MAKE.SVGDIR = SVG
MAKE.OGDIR = os.path.join(site, "assets", "og")
MAKE.OG_SPECS = specs_path

MAKE._make_og_cards_impl(paths="pricing")
ledger = json.load(open(specs_path, encoding="utf-8"))["pages"]["pricing/index.html"]
check("初回描画で generated が今日になる", ledger["generated"] != "2026-01-01",
      ledger["generated"])
check("初回描画で as_of がページの dateModified になる", ledger["as_of"] == "2026-12-06",
      str(ledger.get("as_of")))
check("初回描画で ?v= がページに配線される", "?v=" in open(page_path, encoding="utf-8").read())

first_gen = ledger["generated"]
MAKE._make_og_cards_impl(paths="pricing")
ledger = json.load(open(specs_path, encoding="utf-8"))["pages"]["pricing/index.html"]
check("画素が同じなら generated を据え置く", ledger["generated"] == first_gen,
      "%s -> %s" % (first_gen, ledger["generated"]))

# 本文を進めてから、facts を変えずに描き直す → as_of は動かない（＝R5 が鳴り続ける）
with open(page_path, "w", encoding="utf-8") as fh:
    fh.write(PAGE_HTML.replace("2026-12-06", "2026-12-20"))
MAKE._make_og_cards_impl(paths="pricing")
ledger = json.load(open(specs_path, encoding="utf-8"))["pages"]["pricing/index.html"]
check("facts を変えずに描き直しても as_of は進まない（描き直しで鮮度を偽らない）",
      ledger["as_of"] == "2026-12-06", str(ledger.get("as_of")))

# facts を変えて描き直す → as_of がページの日付まで進む
d = json.load(open(specs_path, encoding="utf-8"))
d["pages"]["pricing/index.html"]["facts"] = ["入力 $1.50 / 出力 $7.50", "5社を横並びで比較",
                                             "Gemini 4 Live も同じ表に載せる"]
json.dump(d, open(specs_path, "w", encoding="utf-8"), ensure_ascii=False)
MAKE._make_og_cards_impl(paths="pricing")
ledger = json.load(open(specs_path, encoding="utf-8"))["pages"]["pricing/index.html"]
check("facts を直したら as_of がページの日付まで進む", ledger["as_of"] == "2026-12-20",
      str(ledger.get("as_of")))


# ---------------------------------------------------------------- ⑥ R5
print("[3] page_audit R5 は as_of で判定する")
def r5(spec):
    return [f for f in page_audit.audit_html(
        "pricing/index.html", PAGE_HTML,
        {"pages": {"pricing/index.html": spec}}) if f[1] == "R5"]


check("as_of が本文より古い → ERROR",
      r5({"image": "ja-pricing.png", "as_of": "2026-12-03"})[0][0] == "ERROR")
check("as_of が本文と同じ → 指摘なし",
      r5({"image": "ja-pricing.png", "as_of": "2026-12-06"}) == [])
_w = r5({"image": "ja-pricing.png", "generated": "2026-12-06"})
check("as_of が無い → 黙って緑にせず WARN（generated で代用しない）",
      len(_w) == 1 and _w[0][0] == "WARN", str(_w))
check("as_of が無く generated が本文より新しくても ERROR にしない（描いた日で判断しない）",
      r5({"image": "ja-pricing.png", "generated": "2026-12-31"})[0][0] == "WARN")


# ---------------------------------------------------------------- ⑦ grep_workspace
print("[4] grep_workspace（/workspace を検索する手段）")
ws = os.path.join(tmp, "ws")
os.makedirs(os.path.join(ws, "tools"), exist_ok=True)
os.makedirs(os.path.join(ws, "cache"), exist_ok=True)
with open(os.path.join(ws, "tools", "g.py"), "w", encoding="utf-8") as fh:
    fh.write("a = 1\nv_today = 'x'\nb = 2\n")
with open(os.path.join(ws, "cache", "old.py"), "w", encoding="utf-8") as fh:
    fh.write("v_today = 'stale'\n")

_old = tools.WORKSPACE_LOCAL_DIR
tools.WORKSPACE_LOCAL_DIR = ws
try:
    out = tools.grep_workspace("v_today", rel_dir=".", glob="*.py")
    check("一致行を path:line で返す", "tools/g.py:2:" in out, out)
    check("cache/ は見ない（古い一次情報の再生を防ぐ）", "cache/old.py" not in out, out)
    out = tools.grep_workspace("nope_zzz")
    check("0件のとき走査範囲を明示する", "走査" in out and "一致なし" in out, out)
    out = tools.grep_workspace("x", rel_dir="../..")
    check("/workspace の外は拒否する", out.startswith("拒否"), out)
    out = tools.grep_workspace("")
    check("空パターンは使い方を返す（謎のエラーを出さない）", "pattern が空" in out, out)
finally:
    tools.WORKSPACE_LOCAL_DIR = _old


# ---------------------------------------------------------------- ⑧ 台帳の as_of
print("[5] 公開中の台帳（スナップショット）")
snap = os.path.join(ROOT, "s3-snapshot", "workspace", "data", "og_specs.json")
if os.path.isfile(snap):
    pages = json.load(open(snap, encoding="utf-8"))["pages"]
    no_asof = [k for k, v in pages.items() if not str(v.get("as_of") or "").strip()]
    check("全ページが as_of を持つ（R5 が鮮度を判定できる）", not no_asof, str(no_asof[:5]))
else:
    print("  SKIP スナップショットが無い（s3-snapshot/refresh.sh で作れる）")


print()
print("PASS %d / FAIL %d" % (len(PASS), len(FAIL)))
if FAIL:
    print("失敗:", ", ".join(FAIL))
    sys.exit(1)
print("ALL PASS")
