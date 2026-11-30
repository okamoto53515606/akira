"""2026-12-01（後半）の回帰テスト — 終わった導入価格が計算機に残る／ゲートの偽の緑。

okamo 指摘「トークン計算機の Gemini Carbon と Gemini Argon がプロモ価格（11/30まで）の
まま。pricing の方は変更できてるが、calculator のほうは更新漏れ」から辿った4件。

  ① **計算機の値が台帳に追随しない**
     `render_site.render_models_json` は「台帳にあって models.json に無い行を足す」
     だけだった。既存行の input/output は**一度も更新されない**ので、料金改定・
     導入価格の終了があっても計算機だけ古いまま固定される。
     2026-12-01 の実測: /pricing/ は Gemini 4 Argon/Carbon $4/$20、計算機は $2/$10。
     さらに GPT-5.6 Sol も $4/$20（プロモ）のまま（台帳は $5/$30）。
     既存のゲート（C1 スキーマ・C5 台帳のGAが計算機に在るか・C7 ローカルと公開の差・
     ga-not-in-calculator）は**名前の有無しか見ていない**ので全部緑だった。

  ② **同じ名前の行が2本ある**（DeepSeek のオフピーク/ピーク）
     名前だけで突き合わせると片方の基準で上書きしてしまう。だから「同名の行が
     2本以上ある名前」「台帳側で単価が割れている名前」は**判定しない**。

  ③ **self_check が「実行できず」でも「公開可」と言う**
     ゲートのスクリプトが見つからない（rc=127）と `continue` するだけで、ERROR にも
     WARN にも数えていなかった。ワークスペースの復元に失敗した日は、8本すべて
     「実行できず」でも判定は **公開可（ERROR 0）** になる。実際に再現した。

  ④ **GPT税理士がローカルページを読めず、レビューが空振りする**
     Akira が依頼文に `/tmp/site/pricing/index.html・/tmp/site/en/pricing/index.html`
     と「・」で2本並べて書き、レビュー側はその文字列を1パスとして読もうとして失敗。
     「対象のローカルHTMLは確認できませんでした」のまま
     「公開を止める指摘はありません」と返した（日報は軽微2件として処理）。
     `read_site_file` でパスの解釈を1本化する。

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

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


WS_TOOLS = os.path.join(ROOT, "s3-snapshot", "workspace", "tools")

# 台帳（テスト用の最小形）。実データと同じ「同名・別基準」を含める。
FACTS = {
    "fx": {"usd_jpy": 155},
    "models": {
        "gemini-4-argon": {"status": "ga", "price": {
            "name": "Gemini 4 Argon", "input": 4.0, "output": 20.0,
            "note_ja": "現行（2026-12-01から）", "note_en": "current",
            "label": "Google", "provider": "google"}},
        "gemini-4-argon-announced": {"status": "unknown", "price": {
            "name": "Gemini 4 Argon", "input": 4.0, "output": 20.0,
            "note_ja": "現行（2026-12-01から）", "note_en": "current",
            "label": "Google", "provider": "google"}},
        "deepseek-v4-pro": {"status": "unknown", "price": {
            "name": "DeepSeek V4 Pro", "input": 0.66, "output": 1.98,
            "note_ja": "オフピーク", "note_en": "off-peak",
            "label": "DeepSeek", "provider": "deepseek"}},
        "deepseek-v4-pro-calc": {"status": "unknown", "price": {
            "name": "DeepSeek V4 Pro", "input": 1.32, "output": 3.96,
            "note_ja": "ピーク", "note_en": "peak",
            "label": "DeepSeek", "provider": "deepseek"}},
        "gpt-6-2-astra-law": {"status": "ga", "shown_on": ["pricing"],
                              "price": {
                                  "name": "GPT-6.2 Astra for Law",
                                  "input": 8.0, "output": 40.0,
                                  "note_ja": "", "note_en": "",
                                  "label": "OpenAI", "provider": "openai"}},
    },
}

ROWS = [
    {"name": "Gemini 4 Argon", "provider": "google", "label": "Google",
     "input": 2.0, "output": 10.0, "note": "導入価格(〜2026-11-30)",
     "note_en": "intro (through 2026-11-30)"},
    {"name": "DeepSeek V4 Pro", "provider": "deepseek", "label": "DeepSeek",
     "input": 0.66, "output": 1.98, "note": "オフピーク", "note_en": "off-peak"},
    {"name": "DeepSeek V4 Pro", "provider": "deepseek", "label": "DeepSeek",
     "input": 1.32, "output": 3.96, "note": "ピーク", "note_en": "peak"},
]


def _site_with(rows, tmp):
    site = Path(tmp) / "site"
    (site / "data").mkdir(parents=True)
    (site / "data" / "models.json").write_text(
        json.dumps({"updated": "2026-11-30", "fx": {"usd_jpy": 155},
                    "models": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    return site


# ---------------------------------------------------------------- ① 計算機の追随
def test_calculator_follows_ledger():
    rs = _load(os.path.join(WS_TOOLS, "render_site.py"), "render_site_1201b")
    tmp = tempfile.mkdtemp()
    try:
        site = _site_with(ROWS, tmp)
        changed = rs.render_models_json(site, FACTS)
        got = json.loads((site / "data" / "models.json").read_text(encoding="utf-8"))
        rows = got["models"]
        argon = [r for r in rows if r["name"] == "Gemini 4 Argon"][0]
        check("① 既存行の単価が台帳へ追随する（$2/$10 → $4/$20）",
              (argon["input"], argon["output"]) == (4.0, 20.0),
              str((argon["input"], argon["output"])))
        check("① 注記も台帳の現行表記へ変わる",
              "現行" in argon["note"] and "11-30" not in argon["note"],
              argon["note"])
        check("① 描画は『変更あり』を返す", changed is True)

        # 同名2行（オフピーク/ピーク）は触らない
        ds = [r for r in rows if r["name"] == "DeepSeek V4 Pro"]
        check("② 同名2行は台帳で上書きしない（基準が違う）",
              [(r["input"], r["output"]) for r in ds] == [(0.66, 1.98), (1.32, 3.96)],
              str([(r["input"], r["output"]) for r in ds]))
        check("② 計算機に出さない決定（shown_on）の行は追加しない",
              not any("for Law" in r["name"] for r in rows))

        # 冪等（2回目は何も変えない）
        check("① 2回目の描画は変更なし（冪等）",
              rs.render_models_json(site, FACTS) is False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_calc_price_targets_is_conservative():
    rs = _load(os.path.join(WS_TOOLS, "render_site.py"), "render_site_1201b2")
    t = rs.calc_price_targets(ROWS, FACTS)
    names = [ROWS[i]["name"] for i in sorted(t)]
    check("② 同期対象は『同名1行・台帳1値』だけ", names == ["Gemini 4 Argon"], str(names))
    # 台帳側で単価が割れている名前は、行が1本でも判定しない
    facts2 = json.loads(json.dumps(FACTS))
    del facts2["models"]["deepseek-v4-pro-calc"]
    rows2 = [ROWS[0]]
    facts2["models"]["split-a"] = {"price": {"name": "Split", "input": 1.0,
                                             "output": 2.0, "provider": "other"}}
    facts2["models"]["split-b"] = {"price": {"name": "Split", "input": 3.0,
                                             "output": 4.0, "provider": "other"}}
    rows3 = rows2 + [{"name": "Split", "provider": "other", "label": "Other",
                      "input": 9.0, "output": 9.0, "note": "", "note_en": ""}]
    names3 = [rows3[i]["name"] for i in sorted(rs.calc_price_targets(rows3, facts2))]
    check("② 台帳で単価が割れている名前は判定しない", "Split" not in names3, str(names3))


# ---------------------------------------------------------------- ① ゲート
def test_gate_detects_drift():
    cs = _load(os.path.join(WS_TOOLS, "check_facts_consistency.py"), "cfc_1201b")
    tmp = tempfile.mkdtemp()
    try:
        site = _site_with(ROWS, tmp)
        errs = cs._calc_price_drift(site, FACTS)
        check("① ゲートが古い単価を ERROR にする（Gemini 4 Argon）",
              any("Gemini 4 Argon" in e for e in errs), str(errs))
        check("② DeepSeek の2行を誤検知しない",
              not any("DeepSeek" in e for e in errs), str(errs))

        # 直したあとは黙る
        rs = _load(os.path.join(WS_TOOLS, "render_site.py"), "render_site_1201b3")
        rs.render_models_json(site, FACTS)
        check("① 描き直したあとはゲートが黙る",
              cs._calc_price_drift(site, FACTS) == [], str(cs._calc_price_drift(site, FACTS)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_published_contract_c8():
    """公開契約（C8）も公開中の値を見る（HTTPは差し替える）。"""
    tmp = tempfile.mkdtemp()
    old_ws, old_get = tools.WORKSPACE_LOCAL_DIR, tools._http_get
    try:
        os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
        with open(os.path.join(tmp, "data", "facts.json"), "w", encoding="utf-8") as fh:
            json.dump(FACTS, fh, ensure_ascii=False)
        tools.WORKSPACE_LOCAL_DIR = tmp
        body = json.dumps({"models": ROWS}, ensure_ascii=False).encode("utf-8")
        tools._http_get = lambda url: (200, body, None)
        v = tools._published_calculator_price_drift()
        check("① 公開契約 C8 が公開中の古い単価を止める",
              any("Gemini 4 Argon" in x for x in v), str(v))
        check("② C8 は同名2行を誤検知しない",
              not any("DeepSeek" in x for x in v), str(v))
    finally:
        tools.WORKSPACE_LOCAL_DIR, tools._http_get = old_ws, old_get
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- ③ self_check
def test_self_check_unrunnable_is_not_green():
    sc = _load(os.path.join(WS_TOOLS, "self_check.py"), "self_check_1201b")
    tmp = tempfile.mkdtemp()
    try:
        lonely = Path(tmp) / "lonely"
        lonely.mkdir()
        (Path(tmp) / "site").mkdir()
        (Path(tmp) / "ws").mkdir()
        # ゲートのスクリプトを1本も置かない＝ワークスペース復元に失敗した状態
        old = sc.HERE
        sc.HERE = lonely
        try:
            out = sc.self_check(site_dir=str(Path(tmp) / "site"),
                                workspace_dir=str(Path(tmp) / "ws"))
        finally:
            sc.HERE = old
        check("③ ゲートが実行できないとき『公開可』と言わない",
              "公開可" not in out, out[:200])
        check("③ 判定は『判定不能』になる", "判定不能" in out, out[:200])
        check("③ 実行できなかったゲート名を出す", "check_page_shape.py" in out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_self_check_warn_breakdown():
    sc = _load(os.path.join(WS_TOOLS, "self_check.py"), "self_check_1201b2")
    warns = ["long-text a.html: 本文 約6738字"] * 5 + \
            ["shared-text 2ページで同一文"] + \
            ["sot-drift: data/price-sot.json が見つかりません"] + \
            ["… 他 273 件（--all で全件）"]
    cats = sc._warn_breakdown(warns)
    check("③ WARN を種類別に数える",
          dict((k, n) for k, n, _s in cats) ==
          {"shared-text": 1, "sot-drift": 1, "long-text": 5}, str(cats))
    check("③ 珍しい種類が先に来る（埋もれ防止）",
          [k for k, _n, _s in cats][:2] in (["shared-text", "sot-drift"],
                                            ["sot-drift", "shared-text"]),
          str([k for k, _n, _s in cats]))
    check("③ ゲートの要約行（…他N件）は種類に数えない",
          all(k != "other" for k, _n, _s in cats), str(cats))


# ---------------------------------------------------------------- ④ read_site_file
def test_read_site_file_paths():
    tmp = tempfile.mkdtemp()
    old = tools.SITE_LOCAL_DIR
    try:
        site = Path(tmp)
        (site / "pricing").mkdir(parents=True)
        (site / "en" / "pricing").mkdir(parents=True)
        (site / "pricing" / "index.html").write_text(
            "<tr>Qwen4-Max $1.50</tr>\n<tr>other $2</tr>\n", encoding="utf-8")
        (site / "en" / "pricing" / "index.html").write_text(
            "<tr>Qwen4-Max $1.50</tr>\n", encoding="utf-8")
        tools.SITE_LOCAL_DIR = str(site)

        # 2026-12-01 の依頼文そのまま（「・」区切り・絶対パス）
        out = tools.read_site_file(
            "%s/pricing/index.html・%s/en/pricing/index.html" % (site, site),
            mode="search", pattern="Qwen4-Max")
        check("④ 『・』区切りの2パスを両方読む",
              out.count("=== ") == 2 and out.count("Qwen4-Max") >= 2, out[:200])

        # 相対パス（list_local_files が返す形）
        out2 = tools.read_site_file("pricing/index.html", mode="search",
                                    pattern="Qwen4-Max")
        check("④ 相対パスで読める（cwd に依存しない）", "Qwen4-Max" in out2, out2[:120])

        # 範囲外は拒否
        out3 = tools.read_site_file("/etc/passwd")
        check("④ SITE_LOCAL_DIR の外は読まない", "NOT FOUND" in out3, out3[:120])

        # 無いファイルは「NOT FOUND」を明示（黙って空を返さない）
        out4 = tools.read_site_file("pricing/nope.html")
        check("④ 無いファイルは NOT FOUND と返す", out4.startswith("NOT FOUND"),
              out4[:120])

        # lines モード
        out5 = tools.read_site_file("pricing/index.html", mode="lines",
                                    start_line=2, end_line=2)
        check("④ lines モードが行番号付きで返す", "other $2" in out5 and "2:" in out5,
              out5[:120])
    finally:
        tools.SITE_LOCAL_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def test_agents_get_read_site_file():
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    check("④ GPT税理士に read_site_file を配布", "akira_tools.read_site_file, file_read" in src)
    check("④ Akira本体に read_site_file を配布",
          src.count("akira_tools.read_site_file") >= 4, str(src.count("akira_tools.read_site_file")))
    import prompts
    check("④ エンジニアの依頼文に『パスは1行に1本』がある",
          "パスは1行に1本" in prompts.CLAUDE_ENGINEER_PROMPT)
    check("④ GPT税理士に『読めなかったことを指摘として返す』がある",
          "読めなかったこと自体を指摘として返す" in prompts.GPT_TAX_ADVISOR_PROMPT)
    check("④ SITE_RULES に計算機まで通す規約がある",
          "単価を変えたら計算機まで通す" in prompts.SITE_RULES)


def main_() -> None:
    test_calculator_follows_ledger()
    test_calc_price_targets_is_conservative()
    test_gate_detects_drift()
    test_published_contract_c8()
    test_self_check_unrunnable_is_not_green()
    test_self_check_warn_breakdown()
    test_read_site_file_paths()
    test_agents_get_read_site_file()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
