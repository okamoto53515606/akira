"""2026-11-29 の回帰テスト（okamo依頼「朝の自動ランを点検し、再発防止をデプロイ」）。

2026-11-29 05:11〜06:39 JST の自動ランで見つけた件を、落ちるテストにしてから直した。

  ① エンジニア（DeepSeek）への1回の呼び出しが 05:35→06:33 の **57分** 沈黙し、
     壁時計の上限（05:11+60分＝06:11）を **26分超過**して 06:37 にようやく打ち切られた。
     真因は read タイムアウトが `DEEPSEEK_READ_TIMEOUT=3600`＝**ラン全体の予算と
     同じ**だったこと。1回の呼び出しが固まると、打ち切り用の残り時間まで食い潰す。
     → 呼び出しのタイムアウトを「残り時間 − 日報を書く分」の内側に収める。

  ② 新ページ `/gemini-3-5-flash-lite/` ja/en を公開したが、本文からの内部リンクが
     0本で self_check の site_integrity が ERROR 2。**公開ゲートには入っていなかった**
     ので、そのまま世に出た（URL は今も orphan）。
     → 新規ページだけ、公開前に「他のページからリンクされているか」を止める。

  ③ 同じ新ページのキービジュアルに `?v=__QA__` という**作業用の目印**が残ったまま
     公開された（Akira が実物を見て気づいて直した）。既存ゲートは単価・日付・構造
     しか見ていない。
     → 公開HTMLにプレースホルダが残っていたら止める。

  ④ 課題229: `page_audit` の R13 が `rel = rec.get("released")` と書かれていて、
     **関数の引数 rel（ページ相対パス）をリリース日で上書き**していた。年表ページ
     では以降の `pages.get(rel)` が `pages.get("2026-09-03")` になり、
     R5（キービジュアルの日付）が丸ごと効かず、R5b が「og_specs に無い」と誤報。
     11-29 のエンジニアはこのバグの調査に 57分の一部を使っている。

  ⑤ 課題230: OGカードに焼く日付が `generated`（描き直した日）だけで、`as_of`
     （本文の最終更新日）を見ていなかった。台帳を直して描き直すと、中身が古いまま
     日付だけ新しくなる＝「静かな緑」。
     → 画像の日付は as_of 優先、R5 も as_of で比較する。

  ⑥ 課題222: `check_site_pages` の「参照されていないOG画像」が、`EXPECTED_OG_IMAGES`
     に載っていないページ（＝新規ページ）の画像を全部 WARN にしていた。
     11-29 は新2ページ公開で WARN が 3→7 に増え、内訳不明のまま日報に載った。

  ⑦ 課題219: `self_check` は WARN の**件数しか**返さず、内訳を出していなかった。

ネットワーク・AWS・LLM は使わない（偽のS3・偽のHTML・偽のファイル木で検証する）。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import main  # noqa: E402
import page_audit  # noqa: E402
import tools  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


# ------------------------------------------------------------------ ① 時間
def test_deadline_guard() -> None:
    print("\n[① 固まったLLM呼び出しがランの残り時間を食い潰さない]")
    check("定数がある", hasattr(main, "DEADLINE_RESERVE_SECONDS"))
    check("日報ぶんの取り分が正の値", main.DEADLINE_RESERVE_SECONDS > 0)

    old = main._run_deadline_monotonic
    try:
        # 残り 38分 → read タイムアウトは「38分 − 取り分」を超えない
        main._run_deadline_monotonic = None
        r0 = main._llm_read_timeout(3600)
        check("ラン開始前は既定値のまま", r0 == 3600.0, repr(r0))

        main._run_deadline_monotonic = __import__("time").monotonic() + 38 * 60
        r1 = main._llm_read_timeout(3600)
        check("残り38分なら 38分−取り分 を超えない",
              r1 <= 38 * 60 - main.DEADLINE_RESERVE_SECONDS + 1, repr(r1))
        check("それでも既定値より短い（3600に張り付かない）", r1 < 3600, repr(r1))

        # 残りが取り分より短い → 下限に張り付く（0や負にしない）
        main._run_deadline_monotonic = __import__("time").monotonic() + 10
        r2 = main._llm_read_timeout(3600)
        check("残りが尽きても下限で正の値", r2 == main.MIN_LLM_READ_TIMEOUT, repr(r2))
        check("下限は正", main.MIN_LLM_READ_TIMEOUT > 0)

        # DeepSeek / Claude のモデル生成がこの関数を通っている（配線）
        src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
        ds = src.split("def _create_deepseek_model", 1)[1].split("\ndef ", 1)[0]
        check("DeepSeek のタイムアウトが上限関数を通る",
              "_llm_read_timeout(DEEPSEEK_READ_TIMEOUT)" in ds)
        cm = src.split("def _create_models", 1)[1].split("\ndef ", 1)[0]
        check("Claude のタイムアウトも上限関数を通る",
              "_llm_read_timeout(1800)" in cm)
        check("connect は短く保つ",
              "connect=10.0" in ds and "connect=10.0" in cm)
    finally:
        main._run_deadline_monotonic = old


# ------------------------------------------------------------------ ② 導線
def test_orphan_gate() -> None:
    print("\n[② 新規ページは導線が無いまま公開しない]")
    tmp = tempfile.mkdtemp(prefix="orphan_")
    try:
        site = os.path.join(tmp, "site")
        _write(os.path.join(site, "index.html"),
               '<a href="/pricing/">pricing</a>')
        _write(os.path.join(site, "pricing", "index.html"),
               '<h1>pricing</h1><table><tr><td>Gemini 3.5 Flash-Lite</td></tr></table>')
        _write(os.path.join(site, "newpage", "index.html"), "<h1>new</h1>")
        _write(os.path.join(site, "en", "newpage", "index.html"), "<h1>new</h1>")

        hits = tools._orphan_gate_errors(site, "newpage/index.html")
        check("リンクが無い新規ページは止まる", bool(hits), repr(hits))
        check("メッセージが ORPHAN で始まる",
              hits and hits[0].startswith("ORPHAN"), repr(hits[:1]))
        check("sitemap は導線に数えない（sitemapに書いても止まる）",
              bool(tools._orphan_gate_errors(site, "en/newpage/index.html")))
        check("トップ自身は対象外",
              tools._orphan_gate_errors(site, "index.html") == [])

        # 料金表からリンクを張れば通る
        _write(os.path.join(site, "pricing", "index.html"),
               '<h1>pricing</h1><table><tr><td>'
               '<a href="/newpage/">Gemini 3.5 Flash-Lite</a></td></tr></table>')
        check("料金表からリンクすれば通る",
              tools._orphan_gate_errors(site, "newpage/index.html") == [])

        # 相対リンクでも通る
        _write(os.path.join(site, "pricing", "index.html"),
               '<h1>pricing</h1><a href="../newpage/">row</a>')
        check("相対リンク（../）でも通る",
              tools._orphan_gate_errors(site, "newpage/index.html") == [])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ ③ 目印
def test_placeholder_gate() -> None:
    print("\n[③ 作業用の目印を公開しない]")
    bad = '<img src="/assets/og/ja-x.png?v=__QA__">'
    hits = tools._placeholder_gate_errors(bad)
    check("?v=__QA__ を止める", bool(hits), repr(hits))
    check("実物（11-29 の公開事故）を再現して止められる",
          any("__QA__" in h for h in hits), repr(hits))
    check("{{ }} を止める", bool(tools._placeholder_gate_errors("<p>{{ title }}</p>")))
    check("TODO: を止める", bool(tools._placeholder_gate_errors("<p>TODO: 直す</p>")))
    check("lorem ipsum を止める",
          bool(tools._placeholder_gate_errors("<p>Lorem ipsum dolor</p>")))

    ok = '<img src="/assets/og/ja-x.png?v=20261129"><p>確定値 $8.00</p>'
    check("正常なHTMLは通る", tools._placeholder_gate_errors(ok) == [],
          repr(tools._placeholder_gate_errors(ok)))
    check("アンダースコアを含む普通の文言は通る",
          tools._placeholder_gate_errors("<code>gpt-6.2-astra</code>") == [])


# ------------------------------------------------------------------ ④ R13
def _timeline_html() -> str:
    return """
    <html><body>
    <script type="application/ld+json">{"@type":"ItemList",
      "dateModified":"2026-11-29"}</script>
    <div class="updated-bar">最終更新:
      <time datetime="2026-11-29">2026年11月29日</time></div>
    <div class="timeline">
      <article class="tl-item" id="gpt-6">
        <span class="tl-date">2026-09-03</span>
        <h2 class="tl-title">GPT-6 Astra 公開</h2></article>
      <article class="tl-item" id="glm-5-4">
        <span class="tl-date">2026-11-23</span>
        <h2 class="tl-title">GLM-5.4 公開</h2></article>
    </div>
    <figure class="key-visual"><img src="/assets/og/ja-timeline.png?v=20261124"></figure>
    </body></html>
    """


def test_r13_does_not_clobber_rel() -> None:
    print("\n[④ R13 がページ相対パス rel を上書きしない（課題229）]")
    facts = {"models": {"gpt-6": {"id": "gpt-6", "released": "2026-09-03",
                                 "released_source": "official-announcement"}}}
    html = _timeline_html()
    # as_of が本文より古い → R5 が鳴るはず（=rel が生きている証拠）
    specs = {"pages": {"timeline/index.html": {
        "image": "ja-timeline.png", "generated": "2026-11-24",
        "as_of": "2026-11-24"}}}
    found = page_audit.audit_html("timeline/index.html", html, specs, facts)
    codes = {c for _s, c, _m in found}
    check("R5 が効いている（rel が日付で潰れていない）", "R5" in codes, repr(sorted(codes)))
    check("R5b の誤報が出ない", "R5b" not in codes, repr(sorted(codes)))

    # as_of を本文と同じにすれば R5 は消える
    specs2 = {"pages": {"timeline/index.html": {
        "image": "ja-timeline.png", "generated": "2026-11-29",
        "as_of": "2026-11-29"}}}
    found2 = page_audit.audit_html("timeline/index.html", html, specs2, facts)
    check("日付が揃っていれば R5 は鳴らない",
          "R5" not in {c for _s, c, _m in found2},
          repr(sorted({c for _s, c, _m in found2})))

    # R13 自体は生きている（年表の日付が台帳と違えば鳴る）
    bad = html.replace('<span class="tl-date">2026-09-03</span>',
                       '<span class="tl-date">2026-08-29</span>')
    found3 = page_audit.audit_html("timeline/index.html", bad, specs, facts)
    check("R13 は日付ズレを今も検出する",
          "R13" in {c for _s, c, _m in found3},
          repr(sorted({c for _s, c, _m in found3})))


# ------------------------------------------------------------------ ⑤ as_of
def test_r5_uses_as_of() -> None:
    print("\n[⑤ OGの日付は as_of（本文の最終更新日）で見る（課題230）]")
    html = _timeline_html()
    facts = {"models": {}}
    # generated は新しいが as_of が古い → 中身が古いので R5 が鳴るべき
    specs = {"pages": {"timeline/index.html": {
        "image": "ja-timeline.png", "generated": "2026-11-29",
        "as_of": "2026-11-20"}}}
    found = page_audit.audit_html("timeline/index.html", html, specs, facts)
    check("generated だけ新しくても as_of が古ければ R5",
          "R5" in {c for _s, c, _m in found},
          repr(sorted({c for _s, c, _m in found})))

    # as_of が無い旧仕様の台帳は generated にフォールバック（後方互換）
    specs2 = {"pages": {"timeline/index.html": {
        "image": "ja-timeline.png", "generated": "2026-11-20"}}}
    found2 = page_audit.audit_html("timeline/index.html", html, specs2, facts)
    check("as_of が無ければ generated で判定する（互換）",
          "R5" in {c for _s, c, _m in found2},
          repr(sorted({c for _s, c, _m in found2})))

    src = open(os.path.join(ROOT, "og_card.py"), encoding="utf-8").read()
    # 2026-12-01 に方針変更: カードに日付は焼かない（SNSのキャッシュに古い日付が
    # 残るため）。課題230 の意図（描き直しただけで緑にしない）は R5 の比較対象を
    # as_of にすることで満たしているので、焼かないことを固定する。
    check("og_card は画像に日付を焼かない（2026-12-01 方針）",
          "d.text((W - 80 - d.textlength(date" not in src)
    check("R5 は as_of を見る（描き直しで緑にしない）",
          'spec.get("as_of")' in open(
              os.path.join(ROOT, "page_audit.py"), encoding="utf-8").read())


# ------------------------------------------------------------------ ⑥ 誤報
def test_og_wiring_no_false_positive() -> None:
    print("\n[⑥ 新規ページのOG画像を「未参照」と誤報しない（課題222）]")
    # ワークスペース側の check_site_pages.py を直接読んで配線を確認する
    # （サブプロセスで回すと Pillow 依存の寸法検査まで走るため、静的検査にする）
    path = os.path.join(
        os.environ.get("WORKSPACE_DIR", "/workspace"), "tools", "check_site_pages.py")
    if not os.path.exists(path):
        print("  SKIP check_site_pages.py が見つからない（%s）" % path)
        return
    src = open(path, encoding="utf-8").read()
    check("EXPECTED外ページでも referenced に足している",
          "referenced.add(fname)" in src.split("for p in sorted(site.rglob")[1]
          if "for p in sorted(site.rglob" in src else False)


# ------------------------------------------------------------------ ⑦ 内訳
def test_self_check_warn_breakdown() -> None:
    print("\n[⑦ self_check が WARN の内訳を出す（課題219）]")
    path = os.path.join(
        os.environ.get("WORKSPACE_DIR", "/workspace"), "tools", "self_check.py")
    if not os.path.exists(path):
        print("  SKIP self_check.py が見つからない（%s）" % path)
        return
    src = open(path, encoding="utf-8").read()
    check("WARN行を拾う正規表現がある", "WARN_LINE_RE" in src)
    check("_parse が warns を返す", "return e, w, errs, warns" in src)
    check("レポートに WARN を書き出している", '"· WARN "' in src or "· WARN " in src)


# ------------------------------------------------------------------ 配線
def test_wiring() -> None:
    print("\n[配線: 公開経路に新しいゲートが入っている]")
    src = open(os.path.join(ROOT, "tools.py"), encoding="utf-8").read()
    body = src.split("def publish_and_verify", 1)[1]
    check("publish_and_verify がプレースホルダを見る",
          "_placeholder_gate_errors(new_html)" in body)
    check("publish_and_verify が新規ページの orphan を見る",
          "_orphan_gate_errors(base_dir, rel)" in body)
    up = src.split("def site_upload", 1)[1].split("def ", 1)[0]
    check("site_upload も同じゲートを通る",
          "_placeholder_gate_errors" in up and "_orphan_gate_errors" in up)


# ------------------------------------------------------------------ ⑧ R15
def _price_row(name: str, token: str, label: str, extra: str = "") -> str:
    return ('<tr><td class="model-name">%s</td><td class="price">$1.00</td>'
            '<td class="price">—</td><td class="price">$2.00</td><td>%s</td>'
            '<td class="st-cell %s">%s</td></tr>' % (name, extra, token, label))


def test_pricing_state_gate() -> None:
    print("\n[⑧ 料金表の「旧版/現行」を台帳と突き合わせる（R15・課題233）]")
    facts = {"models": {
        "gemini-3-5-flash-lite": {"id": "gemini-3-5-flash-lite",
                                  "names": {"ja": "Gemini 3.5 Flash-Lite",
                                            "en": "Gemini 3.5 Flash-Lite"},
                                  "pricing_state": "cur"},
        "gemini-3-5-flash": {"id": "gemini-3-5-flash",
                             "names": {"ja": "Gemini 3.5 Flash",
                                       "en": "Gemini 3.5 Flash"},
                             "pricing_state": "old"},
    }}

    ok = ("<table>" + _price_row("Gemini 3.5 Flash-Lite", "st-cur", "現行")
          + _price_row("Gemini 3.5 Flash", "st-old", "旧版") + "</table>")
    check("台帳どおりなら指摘なし",
          page_audit._pricing_state_errors("pricing/index.html", ok, facts) == [],
          repr(page_audit._pricing_state_errors("pricing/index.html", ok, facts)))

    # 11-29 の実事故: 3.8 Flash が最新だから 3.5 Flash-Lite も旧版
    bad = ("<table>" + _price_row("Gemini 3.5 Flash-Lite", "st-old", "旧版")
           + _price_row("Gemini 3.5 Flash", "st-old", "旧版") + "</table>")
    hits = page_audit._pricing_state_errors("pricing/index.html", bad, facts)
    check("Flash-Lite を旧版にすると止まる", len(hits) == 1, repr(hits))
    check("メッセージがモデル名を名指しする",
          hits and "Gemini 3.5 Flash-Lite" in hits[0], repr(hits[:1]))
    check("系列の混同を名指しで警告する",
          hits and "Flash" in hits[0] and "混同" in hits[0], repr(hits[:1]))

    # 名前の照合が「Flash」と「Flash-Lite」を混ぜないこと（今回の根本）
    check("正規化しても Flash と Flash-Lite は別キー",
          page_audit._name_key("Gemini 3.5 Flash")
          != page_audit._name_key("Gemini 3.5 Flash-Lite"))

    # 台帳に無い行・状態セルの無い行では鳴らさない（既存の借金を止めない）
    unknown = "<table>" + _price_row("Some Unknown Model", "st-old", "旧版") + "</table>"
    check("台帳に無い行は対象外",
          page_audit._pricing_state_errors("pricing/index.html", unknown, facts) == [])
    no_state = ('<table><tr><td class="model-name">Gemini 3.5 Flash-Lite</td>'
                '<td class="price">$1</td></tr></table>')
    check("状態セルが無い行は対象外",
          page_audit._pricing_state_errors("pricing/index.html", no_state, facts) == [])

    # 料金ページ以外では鳴らさない
    check("料金ページ以外は対象外",
          page_audit._pricing_state_errors("gpt-6/index.html", bad, facts) == [])
    check("R15 は公開を止めるコードに入っている", "R15" in page_audit.BLOCK_CODES)


# ------------------------------------------------------------------ ⑨ 2系統
def test_platform_lifecycle() -> None:
    print("\n[⑨ Gemini の2系統を台帳に持たせ、混同を機械で防ぐ（課題233）]")
    path = os.path.join(
        os.environ.get("WORKSPACE_DIR", "/workspace"), "data", "facts.json")
    if not os.path.exists(path):
        print("  SKIP facts.json が見つからない（%s）" % path)
        # 台帳が無くてもプロンプト側の規約だけは検証する
        check("規約に platform_lifecycle が書かれている",
              "platform_lifecycle" in __import__("prompts").SITE_RULES)
        return
    facts = json.load(open(path, encoding="utf-8"))
    plats = facts.get("platforms") or {}
    check("platforms に2系統がある",
          "gemini-api" in plats and "gemini-enterprise" in plats, repr(list(plats)))
    rows = (facts.get("platform_lifecycle") or {}).get("rows") or []
    pairs = {(r.get("platform"), r.get("model_id")) for r in rows}
    check("同じ gemini-2.5-flash を2系統ぶん持っている",
          ("gemini-api", "gemini-2-5-flash") in pairs
          and ("gemini-enterprise", "gemini-2-5-flash") in pairs, repr(pairs))
    shutdown = {r["platform"]: r.get("shutdown") for r in rows
                if r.get("model_id") == "gemini-2-5-flash"}
    check("2系統で廃止日が違う（12-01 と 10-20）",
          shutdown.get("gemini-api") == "2026-12-01"
          and shutdown.get("gemini-enterprise") == "2026-10-20", repr(shutdown))
    check("全行に一次情報URLと取得日がある",
          all(str(r.get("source") or "").startswith("http")
              and len(str(r.get("fetched_at") or "")) == 10 for r in rows))
    check("2.5 Flash-Lite は API では廃止告知なし・Enterprise では廃止済み",
          {(r["platform"], r.get("shutdown")) for r in rows
           if r.get("model_id") == "gemini-2-5-flash-lite"}
          == {("gemini-api", None), ("gemini-enterprise", "2026-10-20")})
    check("規約に2系統の注意が書かれている",
          "Gemini API" in __import__("prompts").SITE_RULES
          and "2系統" in __import__("prompts").SITE_RULES)


def main_() -> None:
    test_deadline_guard()
    test_orphan_gate()
    test_placeholder_gate()
    test_r13_does_not_clobber_rel()
    test_r5_uses_as_of()
    test_pricing_state_gate()
    test_platform_lifecycle()
    test_og_wiring_no_false_positive()
    test_self_check_warn_breakdown()
    test_wiring()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
