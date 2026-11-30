"""2026-12-01 の回帰テスト（okamo依頼「今日の自動ランでおかしかった点を直せ」）。

2026-12-01 05:11〜05:37 JST の自動ラン（日報 + CloudWatch）で見つけた4件を、
落ちるテストにしてから直した。

  ① **見張りが4社しか見ていないのに「漏れ0件」と書いていた**
     `tools/watch_releases.py` の SOURCES は openai / anthropic / google / deepseek の
     4本だけ。日報には「公式ソースの見張り: 台帳に無いモデルIDは 0件（確認: openai,
     anthropic, google, deepseek / 見えたID 85件）」とだけ出て、**全社確認済み**に読めた。
     サイトは12社ぶんの料金表を持っている。Qwen4-Max の API 単価（$1.50/$4.50・
     2026-11-15 提供開始）が公式に出ていることに気づいたのは、この見張りではなく
     okamo の指摘（11-19）だった。→ 監視を9社に増やし、**見ていない社を必ず併記**する。

  ② **エンジニア（DeepSeek）が自分の依頼を忘れる**
     `SlidingWindowConversationManager(window_size=40)` で履歴が数百メッセージに
     なると、依頼文そのもの（item_id・合格条件）が窓から落ちる。今日は2回の委任の
     うち**2回とも**「item_id が分からない」と独白し、2回目は
     `DONE: og-prompt-cache-pricing-2026-12` という**存在しない id** を返した。
     → 要旨を **system プロンプト**にも置く（毎ターン届く）。

  ③ **`make_og_cards` が描くだけで `?v=` を配線しない**（しかも部分一致）
     `paths="pricing"` が `image-api-pricing` まで描き直し、描いた8ページの
     `og:image` が古い `?v=` のままで `check_site_pages` が **ERROR 8** で公開を止めた。
     エージェントが ad-hoc の sed で繋いでいる。
     → パス**セグメント**一致にし、同じ呼び出しで `?v=<generated>` まで配線する。

  ④ **`shell` の出力が日本語で化ける**
     strands_tools の `read_output()` は 1024バイト**ごとに** utf-8 デコードし、
     失敗すると latin-1 に落ちる。日本語がチャンク境界に掛かると以降が全部化ける。
     今日のログには `"ja": "Gemini 4 Argon å¬éï¼GAï¼â 1M…"` が残っている
     （page_audit.py のコメントも同じ理由で化けていた）。
     → 境界の途中を次チャンクへ持ち越す。

ネットワーク・AWS・LLM は使わない（偽のHTTP・偽のファイル木で検証する）。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import main  # noqa: E402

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


# ------------------------------------------------------------------ ① 見張り
def test_release_watch_coverage() -> None:
    print("\n[① 公式ソースの見張り: 監視範囲を偽らない]")
    tmp = tempfile.mkdtemp(prefix="watch_")
    old_ws = os.environ.get("WORKSPACE_LOCAL_DIR")
    try:
        os.environ["WORKSPACE_LOCAL_DIR"] = tmp
        wr = _load("tools/watch_releases.py", "wr_test_%d" % os.getpid())

        names = [s[0] for s in wr.SOURCES]
        for want in ("alibaba", "xai", "zai", "moonshot", "xiaomi"):
            check("監視対象に %s がある" % want, want in names, ",".join(names))
        check("Alibaba の料金ページを見ている",
              any("alibabacloud.com" in u for u in dict(
                  (s[0], s[1]) for s in wr.SOURCES)["alibaba"]))
        check("未監視プロバイダの一覧がある",
              isinstance(wr.UNWATCHED_PROVIDERS, tuple) and len(wr.UNWATCHED_PROVIDERS) > 0,
              repr(getattr(wr, "UNWATCHED_PROVIDERS", None)))

        pages = {
            "alibabacloud": "qwen4-max qwen4.1-max qwen3.8-max",
            "x.ai": "grok-4.20 grok-4.7 grok-4.8",
            "z.ai": "glm-5.4 glm-5.5",
            "kimi": "kimi-k3.1-pro kimi-k3.2",
            "mimo": "MiMo-V2.6",
        }

        def fake_fetch(urls):
            for u in urls:
                for key, body in pages.items():
                    if key in u:
                        return u, body
            return urls[0], "nothing"

        wr._fetch_any = fake_fetch
        ledger = {"qwen4-max": {}, "grok-4-7": {}, "glm-5-4": {},
                  "kimi-k3-1-pro": {}, "mimo-v2-6": {}}

        # 初回は「基準を取るだけ」。旧モデルが候補に溢れない。
        r1 = wr.scan(ledger, "2026-12-01")
        check("初回スキャンは候補を出さない（基準のみ）",
              r1["unknown_in_ledger"] == [], repr(r1["unknown_in_ledger"]))
        check("初回スキャンした社を記録している", len(r1["baseline_sources"]) > 0)

        r2 = wr.scan(ledger, "2026-12-02")
        pend = r2["unknown_in_ledger"]
        check("新しい Qwen を拾う", any(p.startswith("qwen4-1") for p in pend), repr(pend))
        check("grok-4.20 を『新モデル』と誤認しない",
              "grok-4-20" not in pend, repr(pend))
        check("新しい Grok は拾う", "grok-4-8" in pend, repr(pend))

        line = wr.mission_line(r2)
        check("候補があるときは件数を出す", "台帳に無いモデルIDが" in line, line[:120])

        # 空でも「見ていない社」を必ず書く（2026-12-01 の偽の緑の本体）
        r3 = dict(r2)
        r3["unknown_in_ledger"] = []
        r3["checked"] = 233
        line0 = wr.mission_line(r3)
        check("0件でも『見た範囲で0件』と書く", "見た範囲で0件" in line0, line0[:160])
        check("0件でも見張り社数を書く", "見張り " in line0, line0[:160])
        for p in wr.UNWATCHED_PROVIDERS:
            check("未監視の %s を明記する" % p, p in line0, line0[:200])

        # 2026-12-01 の追いランで実際に出た誤検知（xAI の見出しアンカー）
        check("URLスラッグを候補にしない（xAIの見出しアンカー）",
              not wr._looks_like_model(
                  "grok-47-fast-pricing-cursor-and-grok-build-only"))
        check("本物の grok は残す", wr._looks_like_model("grok-4.20")
              and wr._looks_like_model("grok-4.7-latest"))
        check("grok-4.20 は 4.2 として読む", wr._family_version("grok-4.20") == ("grok", (4, 2)))
        check("grok-4.7 は 4.7 として読む", wr._family_version("grok-4.7-latest") == ("grok", (4, 7)))

        # 失敗は「新モデル無し」ではない
        r4 = dict(r3, status="failed", failed_sources=["alibaba（HTTPError 403）"])
        line4 = wr.mission_line(r4)
        check("取得失敗は『不明』と書く", "取得できず" in line4 and "不明" in line4, line4[:120])

        # 時間切れは skipped として返し、失敗と同じ扱いで日報に出す
        r5 = dict(r3, skipped_sources=["xiaomi"])
        check("時間切れの社を明記する", "xiaomi" in wr.mission_line(r5))
        check("取得に使う時間の上限がある", getattr(wr, "FETCH_BUDGET", 0) > 0)
    finally:
        if old_ws is None:
            os.environ.pop("WORKSPACE_LOCAL_DIR", None)
        else:
            os.environ["WORKSPACE_LOCAL_DIR"] = old_ws
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ ② 依頼の要旨
def test_delegation_brief() -> None:
    print("\n[② 履歴の窓から依頼文が落ちても item_id と合格条件は届く]")

    class FakeAgent:
        def __init__(self):
            self.system_prompt = "SYS"

    brief = main._delegation_brief("OG-REG-PCACHE", "og_specs に ja/en がある")
    check("item_id が入っている", "OG-REG-PCACHE" in brief)
    check("合格条件が入っている", "og_specs に ja/en がある" in brief)
    check("最終行の書式を指示している", "DONE: OG-REG-PCACHE" in brief)
    check("通称を使うなと書いてある", "通称" in brief)

    a = FakeAgent()
    ok = main._attach_brief(a, "PRICE-1201", "input 4.0 / output 20.0")
    check("system プロンプトに足せる", ok is True)
    check("元の system プロンプトを壊さない", a.system_prompt.startswith("SYS"))
    check("system プロンプトに item_id が入る", "PRICE-1201" in a.system_prompt)
    check("system プロンプトに合格条件が入る", "input 4.0 / output 20.0" in a.system_prompt)

    b = FakeAgent()
    check("item_id が無ければ何もしない", main._attach_brief(b, "", "x") is False)
    check("そのとき system プロンプトは不変", b.system_prompt == "SYS")

    # 配線: 委任のたびに呼ばれている（窓の外でも効く位置＝Agent生成直後）
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    run_body = src.split("def create_delegation_tools", 1)[1]
    check("_run が _attach_brief を呼ぶ", "_attach_brief(agent, item_id, accept)" in run_body)
    check("窓サイズは 40 のまま（履歴肥大の対策を戻していない）",
          "window_size=40" in src and "per_turn=True" in src)


# ------------------------------------------------------------------ ③ OG カード
def test_make_og_cards_match_and_wire() -> None:
    print("\n[③ make_og_cards: パス一致で選び、?v= まで配線する]")
    tmp = tempfile.mkdtemp(prefix="og_")
    try:
        site = os.path.join(tmp, "site")
        for page, img in (("pricing", "ja-pricing.png"),
                          ("en/pricing", "en-pricing.png"),
                          ("image-api-pricing", "ja-image-api-pricing.png")):
            path = os.path.join(site, page, "index.html")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('<meta property="og:image" content="https://llm.okamomedia.tokyo'
                         '/assets/og/%s?v=20261101">' % img)
        os.makedirs(os.path.join(site, "assets", "og"), exist_ok=True)
        specs = {"schema_note": "x", "updated": "2026-11-30", "pages": {
            "pricing/index.html": {"image": "ja-pricing.png", "lang": "ja",
                                   "title": "料金比較", "facts": ["a"],
                                   "generated": "2026-11-30"},
            "en/pricing/index.html": {"image": "en-pricing.png", "lang": "en",
                                      "title": "Pricing", "facts": ["a"],
                                      "generated": "2026-11-30"},
            "image-api-pricing/index.html": {"image": "ja-image-api-pricing.png",
                                             "lang": "ja", "title": "画像API",
                                             "facts": ["a"], "generated": "2026-11-30"},
        }}
        specs_path = os.path.join(tmp, "data", "og_specs.json")
        os.makedirs(os.path.dirname(specs_path), exist_ok=True)
        with open(specs_path, "w", encoding="utf-8") as fh:
            json.dump(specs, fh, ensure_ascii=False)

        moc = _load("tools/make_og_cards.py", "moc_test_%d" % os.getpid())
        moc.OG_SPECS = specs_path
        moc.SITE = site
        moc.OGDIR = os.path.join(site, "assets", "og")
        moc.JST = __import__("datetime").timezone(
            __import__("datetime").timedelta(hours=9))
        # フォントDLを避けるため描画は差し替える（配線と選択だけを見る）
        moc._render = lambda spec, out: (68, 30, 405)

        keys = list(specs["pages"])
        check("pricing は /pricing/ と /en/pricing/ に当たる",
              sorted(moc._match_keys(keys, ["pricing"]))
              == ["en/pricing/index.html", "pricing/index.html"])
        check("image-api-pricing を巻き込まない",
              "image-api-pricing/index.html" not in moc._match_keys(keys, ["pricing"]))
        check("--contains なら従来どおり部分一致",
              "image-api-pricing/index.html" in
              moc._match_keys(keys, ["pricing"], contains=True))
        check("存在しないパスは no match を返す",
              moc._make_og_cards_impl(paths="nope").startswith("no match"))

        out = moc._make_og_cards_impl(paths="pricing")
        check("描いたことを報告する", "pricing/index.html" in out, out[:120])
        got = {}
        for page in ("pricing", "en/pricing", "image-api-pricing"):
            with open(os.path.join(site, page, "index.html"), encoding="utf-8") as fh:
                got[page] = fh.read()
        today = __import__("datetime").datetime.now(
            __import__("datetime").timezone(
                __import__("datetime").timedelta(hours=9))).date()
        v = today.isoformat().replace("-", "")
        check("?v= を描いた日に配線する（og:image）",
              "?v=%s" % v in got["pricing"], got["pricing"][:160])
        check("?v= を描いた日に配線する（en）",
              "?v=%s" % v in got["en/pricing"], got["en/pricing"][:160])
        check("触っていないページの ?v= は動かない",
              "?v=20261101" in got["image-api-pricing"], got["image-api-pricing"][:160])
        saved = json.load(open(specs_path, encoding="utf-8"))
        check("台帳の generated を今日にする",
              saved["pages"]["pricing/index.html"]["generated"] == today.isoformat())
        check("台帳の updated も今日にする", saved["updated"] == today.isoformat())
        check("触っていないページの generated は据え置き",
              saved["pages"]["image-api-pricing/index.html"]["generated"] == "2026-11-30")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ ④ shell の文字化け
def test_shell_utf8_boundary() -> None:
    print("\n[④ shell の出力が UTF-8 のチャンク境界で化けない]")

    class FakeShell:
        pass

    sh = FakeShell()

    def broken_read_output(fd):        # 元の実装（境界を無視して latin-1 に落ちる）
        data = os.read(fd, 1024)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1")

    sh.read_output = broken_read_output
    sh._akira_utf8_patched = False
    main._harden_shell_encoding(sh)
    check("パッチが当たった（2回呼んでも多重にならない）",
          sh._akira_utf8_patched is True and main._harden_shell_encoding(sh) is None)

    text = ("あ" * 500) + "QWEN4-MAX $1.50/$4.50\n"
    data = text.encode("utf-8")
    r, w = os.pipe()

    def producer():
        for i in range(0, len(data), 1024):
            os.write(w, data[i:i + 1024])
        os.close(w)

    threading.Thread(target=producer, daemon=True).start()
    got = ""
    while True:
        chunk = sh.read_output(r)
        if not chunk:
            break
        got += chunk
    os.close(r)
    check("3バイト文字を跨いでも本文が一致する", got == text,
          "%d/%d bytes" % (len(got), len(text)))
    check("化け文字が出ない", "\ufffd" not in got and "ã" not in got)

    # 配線: エンジニアの shell に当てている
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    check("create_delegation_tools が shell にパッチを当てる",
          "_harden_shell_encoding(shell)" in src)


def test_site_rules_and_no_false_done() -> None:
    print("\n[⑤ 規約: 見張りの範囲と、実物を見ない ✅ の禁止]")
    import prompts
    rules = prompts.SITE_RULES
    for p in ("openai", "anthropic", "google", "deepseek", "alibaba", "xai", "zai",
              "moonshot", "xiaomi"):
        check("規約に見張り対象 %s がある" % p, p in rules, "")
    for p in ("meta", "minimax", "stepfun"):
        check("規約に未監視 %s がある" % p, p in rules, "")
    check("規約が『見た範囲で0件』を要求する", "見た範囲" in rules)
    # 2026-12-01 の追いランは、okamo明示指示に ✅ を付けたのに実物を変えていなかった
    check("実物を見ずに ✅ を付けるのを禁じている",
          "site_plan に ✅ を付けるのは、実物を grep したときだけ" in rules)
    check("✅ に grep の結果を添えさせている", "grep` で確かめた実物の結果" in rules)


def test_og_card_has_no_date_and_s10_is_scoped() -> None:
    print("\n[⑥ キービジュアルに日付を焼かない（キャッシュ対策）／S10 の判定範囲]")
    moc = _load("tools/make_og_cards.py", "moc_date_%d" % os.getpid())

    class FakeDraw:
        def __init__(self):
            self.texts = []

        def line(self, *a, **k):
            pass

        def rectangle(self, *a, **k):
            pass

        def text(self, xy, s, **k):
            self.texts.append((xy, str(s)))

        def textlength(self, s, **k):
            return len(s) * 10

    class FakeImg:
        def save(self, *a, **k):
            pass

    d = FakeDraw()
    moc._bg = lambda: (FakeImg(), d)
    moc._font = lambda kind, size: object()
    spec = {"title": "T", "facts": ["f"], "url": "llm.okamomedia.tokyo/x/",
            "as_of": "2026-11-28", "generated": "2026-12-01", "image": "x.png"}
    moc._render(spec, "/tmp/unused.png")
    drawn = [t for _, t in d.texts]
    check("as_of を焼かない", "2026-11-28" not in drawn, str(drawn[-3:]))
    check("generated も焼かない", "2026-12-01" not in drawn, str(drawn[-3:]))
    check("年月表記も焼かない",
          not any(("年" in t and "月" in t) or t.endswith("版") for t in drawn), str(drawn[-3:]))
    check("事実（タイトル・箇条書き・URL）は焼く",
          "T" in drawn and any("f" in t for t in drawn)
          and any("llm.okamomedia.tokyo" in t for t in drawn), str(drawn[-4:]))

    # og_card.py（リポジトリ側）も同じ方針
    src = open(os.path.join(ROOT, "og_card.py"), encoding="utf-8").read()
    body = src.split("def render_page", 1)[0]
    check("og_card.py も日付を描かない",
          "d.text((W - 80 - d.textlength(date" not in body)

    import prompts
    g = prompts.GEMINI_MOTHER_PROMPT
    check("S10 が『カードには日付を焼かない方針』と書いている", "カードには日付を焼かない方針" in g)
    check("S10 が『日付が無いことは不一致ではない』と書いている", "日付が無いことは不一致ではない" in g)
    check("画像1枚の依頼では S10 だけ見ると書いている", "画像1枚だけを見る依頼では S1〜S9" in g)
    check("読めない文字を『無い』と断定するなと書いている", "読めなかった" in g)
    check("SITE_RULES に『カードに日付は焼かない』がある",
          "カードに日付は焼かない" in prompts.SITE_RULES)
    check("SITE_RULES に月だけの表記も焼かないと書いてある",
          "月だけの表記も同じ理由で焼かない" in prompts.SITE_RULES)


def main_() -> None:
    test_release_watch_coverage()
    test_delegation_brief()
    test_make_og_cards_match_and_wire()
    test_shell_utf8_boundary()
    test_site_rules_and_no_false_done()
    test_og_card_has_no_date_and_s10_is_scoped()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
