"""2026-12-06 の回帰テスト — OGカードを「Geminiの視認」から「SVGの文字照合」へ。

okamo 指摘（12-06 の日報から）:
    「Gemini の OCR がまた外した。en/china-ai のカードを『GLM-4』と読んだが、サイト全文にも
      og_specs にも GLM-4 は0件。あいつの目は疑いを立てるのにだけ使う。却下は grep でやる。
      →★OGP画像はSVG化してアプリ側で画像化する形に変更したので、SVGの方をチェックすれば
      よいはずだが、まだGeminiの画像チェックが動いている？」

原因:
    `page_audit.mission_line()` が「キービジュアルは Gemini子育てママに視認させる（S10）」と
    ミッションに書いていた。`prompts.py` の S10 も「画像の中の文字を読んで判定せよ」だった。
    画像はもう `data/og_svg/*.svg` が原本なので、読むべきは画像ではなくテキスト。

このテストが見るもの:
  ① ミッションが Gemini に画像を読ませない（audit_og_cards を指す）
  ② S10 が「OGカードの内容は判定しない」に変わっている
  ③ kicker の日付も描画前に止める（12-06 に「2026年11月版」が焼かれた）
  ④ 入り切らない箇条書きは「…」で切らず、丸ごと落として記録する
  ⑤ SVGの `<text>` と台帳の突合（stale 検出）
  ⑥ 監査ツールが「焼かれた文字」を見る（spec だけ見ない）

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import importlib.util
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


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fonts_ready():
    try:
        og_card._fonts()
        return True
    except Exception as e:      # noqa: BLE001
        print("  SKIP フォントが無い: %s" % e)
        return False


# ---------------------------------------------------------------- ①
def test_mission_does_not_use_ocr():
    print("\n[① ミッションが Gemini に画像の文字を読ませない]")
    import page_audit
    with tempfile.TemporaryDirectory() as d:      # 状態を /workspace に書かせない
        page_audit.STATE_PATH = os.path.join(d, "page_audit.json")
        page_audit.PRIORITY_PATH = os.path.join(d, "page_priority.json")
        line = page_audit.mission_line("2026-12-06")
    check("audit_og_cards を指している", "audit_og_cards" in line)
    check("Gemini に視認させないと明記", "Gemini に画像の文字を読ませるな" in line or
          "読ませるな" in line)
    check("「視認させる」指示が消えている", "視認させる" not in line, line[-200:])


# ---------------------------------------------------------------- ②
def test_s10_is_scoped():
    print("\n[② S10 は OGカードの内容を判定しない]")
    import prompts
    p = prompts.GEMINI_MOTHER_PROMPT
    i = p.find("S10")
    seg = p[i:i + 700]
    check("画像から読む判定を禁止している", "読み取って判定してはいけない" in seg or "読んではいけない" in seg, seg[:120])
    check("12-06 の GLM-4 誤読が根拠として書かれている", "GLM-4" in seg)
    check("SVG / 台帳で照合すると書いてある", "audit_og_cards" in seg or "SVG" in seg)


# ---------------------------------------------------------------- ③
def test_kicker_dates_refused():
    print("\n[③ kicker の日付も描画前に止める]")
    for spec in ({"kicker": "LLM Data Hub · 2026年11月版", "title": "T", "facts": ["a"]},
                 {"kicker": "LLM Data Hub · Nov 2026", "title": "T", "facts": ["a"]}):
        check("og_card: %s" % spec["kicker"][-12:],
              og_card.date_like_phrases(spec) != [])
    moc = _load("tools/make_og_cards.py", "moc_1206")
    check("make_og_cards も同じ判定",
          moc._date_like({"kicker": "LLM Data Hub · Nov 2026", "title": "T", "facts": ["a"]}) != [])
    try:
        og_card.assert_no_dates({"kicker": "2026年11月版", "title": "T", "facts": ["a"]})
        check("assert_no_dates で止まる", False, "例外なし")
    except ValueError:
        check("assert_no_dates で止まる", True)


# ---------------------------------------------------------------- ④
def test_overflow_drops_instead_of_ellipsis():
    print("\n[④ 入り切らない箇条書きは「…」で切らず丸ごと落とす]")
    if not _fonts_ready():
        return
    spec = {"kicker": "K",
            "title": "とても長い見出しのテストです。二行に折り返されるくらいの長さにしておきます",
            "facts": ["あ" * 70, "い" * 70, "う" * 70],
            "url": "llm.okamomedia.tokyo/x/"}
    with tempfile.TemporaryDirectory() as d:
        m = og_card.render(spec, os.path.join(d, "x.png"))
        burned = m["burned"]
        check("「…」を焼いていない", not any("…" in t for t in burned), str(burned))
        check("落とした箇条書きを記録する", len(m["dropped_facts"]) >= 1, str(m["dropped_facts"]))
        check("落とした分は焼かれていない",
              all(not any(f in t for t in burned) for f in m["dropped_facts"]))


# ---------------------------------------------------------------- ⑤
def test_svg_is_the_truth():
    print("\n[⑤ SVGの文字と台帳の突合（描き直し忘れを検出）]")
    if not _fonts_ready():
        return
    spec = {"kicker": "K", "title": "テスト見出し", "facts": ["一つ目", "二つ目"],
            "url": "llm.okamomedia.tokyo/x/"}
    with tempfile.TemporaryDirectory() as d:
        svg = os.path.join(d, "x.svg")
        m = og_card.render(spec, os.path.join(d, "x.png"), svg_path=svg)
        check("焼いた文字を返す", m["burned"][:3] == ["K", "テスト見出し", "一つ目"], str(m["burned"]))
        check("台帳とSVGが一致", og_card.spec_vs_svg(spec, svg) == [])

        stale = dict(spec)
        stale["facts"] = ["一つ目", "二つ目", "あとから足した"]
        check("台帳だけ直した（描き直していない）を検出",
              any("あとから足した" in x for x in og_card.spec_vs_svg(stale, svg)))

        # SVGを手で書き換えたら burned_sha が変わる
        txt = open(svg, encoding="utf-8").read().replace("一つ目", "ワン")
        open(svg, "w", encoding="utf-8").write(txt)
        import hashlib
        sha = hashlib.sha256("\n".join(og_card.read_svg_texts(svg)).encode()).hexdigest()[:12]
        check("SVGの手編集で burned_sha が変わる", sha != m["burned_sha"])
        try:
            og_card.verify_svg(svg, m["burned"])
            check("verify_svg が食い違いを落とす", False, "通ってしまった")
        except ValueError:
            check("verify_svg が食い違いを落とす", True)


# ---------------------------------------------------------------- ⑥
def test_audit_reads_svg_not_spec():
    print("\n[⑥ 監査は「焼かれた文字」を見る]")
    if not _fonts_ready():
        return
    aud = _load("tools/audit_og_cards.py", "aud_1206")
    with tempfile.TemporaryDirectory() as d:
        site = os.path.join(d, "site")
        svg_dir = os.path.join(d, "svg")
        os.makedirs(os.path.join(site, "assets", "og"))
        os.makedirs(svg_dir)
        os.makedirs(os.path.join(site, "x"))
        spec = {"image": "x.png", "kicker": "K", "title": "見出し", "facts": ["一つ目"],
                "url": "llm.okamomedia.tokyo/x/", "generated": "2026-12-06"}
        og_card.render(spec, os.path.join(site, "assets", "og", "x.png"),
                       svg_path=os.path.join(svg_dir, "x.svg"))
        open(os.path.join(site, "x", "index.html"), "w", encoding="utf-8").write(
            '<meta property="og:image" content="https://llm.okamomedia.tokyo/assets/og/x.png?v=20261206">'
            '<meta property="twitter:image" content="https://llm.okamomedia.tokyo/assets/og/x.png?v=20261206">')
        specs = os.path.join(d, "og_specs.json")
        spec_ok = dict(spec, digest=og_card.facts_digest(spec))
        json.dump({"pages": {"x/index.html": spec_ok}}, open(specs, "w"), ensure_ascii=False)

        aud.OG_SPECS, aud.SITE, aud.SVG_DIR = specs, site, svg_dir
        out = aud.audit_og_cards()
        check("一致していれば ERROR 0", "ERROR 0" in out, out)

        # spec だけ書き換える（描き直さない）→ 監査が落とす
        bad = dict(spec_ok, facts=["一つ目", "足した事実"], digest=og_card.facts_digest(
            dict(spec_ok, facts=["一つ目", "足した事実"])))
        json.dump({"pages": {"x/index.html": bad}}, open(specs, "w"), ensure_ascii=False)
        out = aud.audit_og_cards()
        check("描き直し忘れを ERROR にする", "ERROR 0" not in out and "足した事実" in out, out)


# ---------------------------------------------------------------- ⑦
def test_r16_stale_history():
    print("\n[⑦ 台帳では更新されているのに、ページの日付・履歴が古い（R16）]")
    import page_audit
    facts = {"site_events": [{"date": "2026-12-06", "key": "china-ai", "ja": "更新"}]}
    page = (
        '<script type="application/ld+json">{"dateModified":"2026-11-24"}</script>'
        '<div class="updated-bar"><time datetime="2026-11-24">2026-11-24</time></div>'
        '<h2 id="log-h">更新履歴</h2><ul class="changelog">'
        '<li><span class="cl-date">2026-11-21</span>古い</li></ul>'
    )
    found = page_audit.audit_html("china-ai/index.html", page, {"pages": {}}, facts)
    msgs = [m for s, c, m in found if c == "R16"]
    check("dateModified の遅れを検出", any("dateModified" in m for m in msgs), str(msgs))
    check("ページ内履歴の停止を検出", any("#log-h" in m for m in msgs), str(msgs))

    fresh = page.replace("2026-11-24", "2026-12-06").replace("2026-11-21", "2026-12-06")
    found2 = page_audit.audit_html("china-ai/index.html", fresh, {"pages": {}}, facts)
    check("揃っていれば R16 は出ない",
          not [m for s, c, m in found2 if c == "R16"], str([m for s, c, m in found2 if c == "R16"]))

    # 接頭辞の違い（en/pricing のイベントは key=pricing）
    f2 = {"site_events": [{"date": "2026-12-06", "key": "pricing"}]}
    en = page.replace("2026-11-24", "2026-12-03").replace("2026-11-21", "2026-12-03")
    check("en/ 配下のページも言語なしキーで照合する",
          any(c == "R16" for s, c, m in
              page_audit.audit_html("en/pricing/index.html", en, {"pages": {}}, f2)))


def main_() -> None:
    test_mission_does_not_use_ocr()
    test_s10_is_scoped()
    test_kicker_dates_refused()
    test_overflow_drops_instead_of_ellipsis()
    test_svg_is_the_truth()
    test_audit_reads_svg_not_spec()
    test_r16_stale_history()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        print("FAILED: " + ", ".join(FAIL))
        raise SystemExit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
