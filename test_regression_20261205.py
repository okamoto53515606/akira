"""2026-12-05 の回帰テスト — OGカードを「SVG原本 → PNG」にした件。

okamo の判断:
    画像の中身に希望は無い。ならば **SVGを原本**にして、PNG はその焼き直しにする。
    （更新漏れ・日付ミスを機械で見つけられるようにするため）

このテストが見るもの:
  ① SVG が原本（文字が `<text>` で入っている。grep/diff できる）
  ② PNG は SVG から焼いたもの（同じ入力なら同じバイト列。1200x630）
  ③ 日付・年月は焼かない（描画前に ValueError で止まる）
  ④ 台帳と公開物が揃っている（38枚すべてに仕様があり、PNG/SVG が実在する）
  ⑤ 描画コードが1箇所（make_og_cards に背景・折り返しの実装が残っていない）
  ⑥ 空のPNG（ラスタライズ失敗）を緑にしない

ネットワーク・AWS・LLM は使わない（一時ディレクトリに描く）。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import og_card  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


SPEC = {
    "kicker": "LLM Data Hub",
    "title": "主要LLM API 料金比較",
    "facts": ["OpenAI・Anthropic・Google・DeepSeek",
              "入出力とキャッシュ単価を同じ表で比較",
              "公式料金ページを毎日確認"],
    "url": "llm.okamomedia.tokyo/pricing/",
}


def _fonts_ready():
    try:
        og_card._fonts()
        return True
    except Exception as e:      # noqa: BLE001  フォントが無い環境では描画テストを飛ばす
        print("  SKIP フォントが無い: %s" % e)
        return False


# ---------------------------------------------------------------- ①
def test_svg_is_source():
    print("\n[① SVGが原本（文字がテキストで入っている）]")
    svg = og_card.build_svg(SPEC)
    check("1200x630 の SVG", 'width="1200" height="630"' in svg)
    check("見出しが <text> で入っている", ">%s</text>" % SPEC["title"] in svg)
    for f in SPEC["facts"]:
        check("箇条書きが <text> で入っている: %s" % f[:12], ">%s</text>" % f in svg)
    check("画像を埋め込んでいない（<image が無い）", "<image" not in svg)
    check("XMLとして読める", svg.startswith("<?xml") and svg.rstrip().endswith("</svg>"))
    check("title/desc を持つ（alt相当）", "<title>" in svg and "<desc>" in svg)

    # 日付を焼かない（2026-12-01 方針）— 台帳側で止めるのと同じ判定
    check("日付を含む文面は作らせない",
          og_card.date_like_phrases({"facts": ["2026年11月版です"]}) != [])


# ---------------------------------------------------------------- ②
def test_render_is_deterministic():
    print("\n[② PNGはSVGの焼き直し（決定的・1200x630）]")
    if not _fonts_ready():
        return
    with tempfile.TemporaryDirectory() as d:
        png1 = os.path.join(d, "a", "x.png")
        svg1 = os.path.join(d, "a", "x.svg")
        meta = og_card.render(SPEC, png1, svg_path=svg1)
        png2 = os.path.join(d, "b", "x.png")
        svg2 = os.path.join(d, "b", "x.svg")
        og_card.render(SPEC, png2, svg_path=svg2)

        check("SVG原件が保存される", os.path.exists(svg1) and os.path.getsize(svg1) > 500)
        check("PNGができる", os.path.exists(png1) and meta["bytes"] > 0)
        from PIL import Image
        with Image.open(png1) as im:
            check("実寸 1200x630", im.size == (1200, 630), str(im.size))
        h1 = hashlib.sha256(open(png1, "rb").read()).hexdigest()
        h2 = hashlib.sha256(open(png2, "rb").read()).hexdigest()
        check("2回描いて同じ絵（キャッシュ・乱数に依存しない）", h1 == h2, h1[:12])
        check("SVGも同一", open(svg1, encoding="utf-8").read() == open(svg2, encoding="utf-8").read())

        # PNG に焼かれた文字＝SVG の文字（原本から作ったことの確認）
        svg = open(svg1, encoding="utf-8").read()
        check("PNGの元になったSVGに見出しがある", SPEC["title"] in svg)


# ---------------------------------------------------------------- ③
def test_dates_refused():
    print("\n[③ 日付を焼こうとしたら描かずに止まる]")
    bad = {"kicker": "X", "title": "料金まとめ", "facts": ["2026-11-15 に値下げ"], "url": "x"}
    try:
        og_card.assert_no_dates(bad, "x/index.html")
        check("ValueError になる", False, "例外が出なかった")
    except ValueError as e:
        check("ValueError になる", "日付を焼こうとしています" in str(e), str(e))
    if _fonts_ready():
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ng.png")
            try:
                og_card.render(bad, p)
                check("render もしない", False, "描けてしまった")
            except ValueError:
                check("render もしない", True)
            check("失敗時に PNG を残さない", not os.path.exists(p))


# ---------------------------------------------------------------- ④
def test_ledger_matches_published():
    print("\n[④ 台帳と公開物が揃っている（38ページ）]")
    ws = os.environ.get("WORKSPACE_DIR") or os.path.join(ROOT, "s3-snapshot", "workspace")
    site = os.environ.get("SITE_DIR") or os.path.join(ROOT, "s3-snapshot", "site")
    ledger = os.path.join(ws, "data", "og_specs.json")
    if not os.path.exists(ledger):
        print("  SKIP 台帳が見つからない（%s）" % ledger)
        return
    pages = json.load(open(ledger, encoding="utf-8"))["pages"]
    pngs = {f for f in os.listdir(os.path.join(site, "assets", "og")) if f.endswith(".png")}
    svgs = {f for f in os.listdir(os.path.join(ws, "data", "og_svg")) if f.endswith(".svg")}
    check("台帳のページ数 = 公開PNGの数", len(pages) == len(pngs),
          "%d pages / %d png" % (len(pages), len(pngs)))
    missing_png = [s["image"] for s in pages.values() if s["image"] not in pngs]
    check("台帳の全画像にPNGがある", not missing_png, str(missing_png[:5]))
    missing_svg = [s["image"].replace(".png", ".svg") for s in pages.values()
                   if s["image"].replace(".png", ".svg") not in svgs]
    check("台帳の全画像にSVG原本がある", not missing_svg, str(missing_svg[:5]))
    bad_date = [k for k, s in pages.items() if og_card.date_like_phrases(s)]
    check("日付を焼く仕様が残っていない", not bad_date, str(bad_date[:5]))
    no_src = [k for k, s in pages.items() if not s.get("_source")]
    check("文面の出どころ（_source）が全件にある", not no_src, str(no_src[:5]))
    if _fonts_ready():
        from PIL import Image
        wrong = []
        for name in pngs:
            with Image.open(os.path.join(site, "assets", "og", name)) as im:
                if im.size != (1200, 630):
                    wrong.append((name, im.size))
        check("公開PNGはすべて1200x630", not wrong, str(wrong[:3]))


# ---------------------------------------------------------------- ⑤
def test_single_renderer():
    print("\n[⑤ 描画コードは1箇所（二重実装を残さない）]")
    src = open(os.path.join(ROOT, "tools", "make_og_cards.py"), encoding="utf-8").read()
    check("make_og_cards に自前の背景描画が無い", "ImageDraw" not in src)
    check("make_og_cards は og_card に委譲する", "og_card.render(" in src or
          "_load_og_card()" in src)
    oc = open(os.path.join(ROOT, "og_card.py"), encoding="utf-8").read()
    check("og_card が SVG を組み立てる", "def build_svg(" in oc)
    check("og_card がローカルでラスタライズする", "def _rasterize(" in oc)
    check("LLM/外部APIを呼ばない", "google" not in oc.lower() and "openai" not in oc.lower())


# ---------------------------------------------------------------- ⑥
def test_blank_png_is_not_green():
    print("\n[⑥ 空のPNG（焼けていない）を緑にしない]")
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "blank.png")
        Image.new("RGB", (1200, 630), (9, 17, 28)).save(p)
        try:
            og_card._verify_png(p)
            check("単色PNGは弾く", False, "通ってしまった")
        except ValueError as e:
            check("単色PNGは弾く", "ほぼ空" in str(e), str(e))
        q = os.path.join(d, "small.png")
        Image.new("RGB", (600, 315), (9, 17, 28)).save(q)
        try:
            og_card._verify_png(q)
            check("サイズ違いは弾く", False, "通ってしまった")
        except ValueError as e:
            check("サイズ違いは弾く", "実寸" in str(e), str(e))


def main_() -> None:
    test_svg_is_source()
    test_render_is_deterministic()
    test_dates_refused()
    test_ledger_matches_published()
    test_single_renderer()
    test_blank_png_is_not_green()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        print("FAILED: " + ", ".join(FAIL))
        raise SystemExit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
