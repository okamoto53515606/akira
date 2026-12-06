"""2026-12-03 の回帰テスト — 新モデルが「能力別の特集ページ」に着地しない件。

okamo 指摘:
    「今日の自動ランでおかしかった点。`/timeline/` に Gemini 4 Live Translate と
     Gemini 4 Live が追加されたが、以下関連ページの修正がない。
     https://llm.okamomedia.tokyo/speech-api-pricing/ と /multimodal/」

何が起きたか（2026-12-03 05:11〜05:36 の実測）:
    Akira は見張りが拾った3件を台帳に入れ、**料金比較・計算機・年表の3面**を
    直して `WATCH-NEW-1203` を DONE にした。日報にも「料金表の日英・計算機・
    年表の日英まで通した」と書いた。だが:
      - `/multimodal/` の「リアルタイム音声対話」の行は **Gemini 3.8 Live** のまま
      - `/speech-api-pricing/` は音声APIのページなのに新モデルが1行も無い
    しかも Akira 自身がログに「gemini-4-live は Live API のモデル。
    multimodal ページに関係するかも」と書いている。合格条件（accept）が
    3面しか挙げていなかったので、書いた懸念が作業に反映されなかった。

原因（構造）:
    3面（timeline / pricing / calculator）は `render_site` が台帳から**描ける**面。
    特集ページは `features.<slug>.blocks[]` の文章で、着地させる主体がいないと
    静かに古いまま残る。`_surfaces_shown()` の判定も 3面だけ、`shown_on` の
    語彙も 3面だけだった。つまり**「載っていない」を機械が見る面が存在しない**。

対策（このテストが見るもの）:
  ① 台帳の `features.<slug>.covers`（providers / modalities）から
     「このモデルを載せるべきページ」を決められる（推測で全ページに撒かない）
  ② `topic_pages` で covered と宣言したのに実物に名前が無ければ **ERROR**
  ③ 直近30日・単価ありで着地先が未決定なら **WARN**（黙って緑にしない）
  ④ 日英**片方だけ**入れたら鳴る（片肺を許さない）
  ⑤ 素の文章モデルを音声/マルチモーダルのページに誤って紐付けない
  ⑥ main.py の mission に「関連ページの追随」が入り、着地先を名指しする
  ⑦ 判定できないとき（ページが読めない）は「未載0件」ではなく「判定できず」

ネットワーク・AWS・LLM は使わない（一時ディレクトリに疑似サイトを作る）。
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

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


# ---------------------------------------------------------------- 材料
COVERS = {
    "speech-api-pricing": {"providers": ["*"], "modalities": ["audio"]},
    "image-api-pricing": {"providers": ["*"], "modalities": ["image"]},
    "multimodal": {"providers": ["*"], "modalities": ["audio", "image", "video"]},
    "china-ai": {"providers": ["DeepSeek", "Alibaba / Qwen", "Zhipu / Z.ai",
                               "Moonshot", "Xiaomi", "MiniMax", "StepFun"]},
    "mai": {"providers": ["Microsoft"]},
}

MODELS = {
    "gemini-4-live": {
        "id": "gemini-4-live", "provider": "Google", "released": "2026-12-02",
        "status": "ga", "modalities": ["audio"],
        "names": {"ja": "Gemini 4 Live", "en": "Gemini 4 Live"},
        "price": {"name": "Gemini 4 Live", "input": 0.75, "output": 4.5,
                  "note_ja": "Live API の音声モデル", "note_en": "Live API audio model"},
        "topic_pages": {"speech-api-pricing": "covered", "multimodal": "covered"},
    },
    "gemini-4-live-translate": {
        "id": "gemini-4-live-translate", "provider": "Google", "released": "2026-12-02",
        "status": "ga", "modalities": ["audio"],
        "names": {"ja": "Gemini 4 Live Translate", "en": "Gemini 4 Live Translate"},
        "price": {"name": "Gemini 4 Live Translate", "input": 3.5, "output": 21.0,
                  "note_ja": "音声→音声の同時通訳専用", "note_en": "speech-to-speech"},
        "topic_pages": {"speech-api-pricing": "covered", "multimodal": "covered"},
    },
    "gpt-9-text": {
        "id": "gpt-9-text", "provider": "OpenAI", "released": "2026-12-02",
        "status": "ga",
        "names": {"ja": "GPT-9 Text", "en": "GPT-9 Text"},
        "price": {"name": "GPT-9 Text", "input": 1.0, "output": 4.0,
                  "note_ja": "テキスト専用", "note_en": "text only"},
    },
    "deepseek-x": {
        "id": "deepseek-x", "provider": "DeepSeek", "released": "2026-12-02",
        "status": "ga",
        "names": {"ja": "DeepSeek X", "en": "DeepSeek X"},
        "price": {"name": "DeepSeek X", "input": 0.2, "output": 0.8,
                  "note_ja": "テキスト", "note_en": "text"},
    },
}


def make_site(tmp: Path, names_in: dict) -> Path:
    """疑似サイト。names_in = {"<slug>/<lang>": "本文"}。"""
    site = tmp / "site"
    for slug in COVERS:
        for lang, prefix in (("ja", ""), ("en", "en/")):
            d = site / prefix / slug
            d.mkdir(parents=True, exist_ok=True)
            body = names_in.get("%s/%s" % (slug, lang), "<p>既存モデルの話</p>")
            (d / "index.html").write_text(
                "<html><body>%s</body></html>" % body, encoding="utf-8")
    return site


def make_facts(tmp: Path, models: dict) -> dict:
    return {"models": dict(models),
            "features": {k: {"blocks": [], "covers": v} for k, v in COVERS.items()}}


def gate_source() -> Path:
    """判定スクリプトの現物。実ランの /tmp/ws が無ければリポジトリの控えを使う。

    2026-12-06 修正: ROOT は `os.path.dirname` の文字列なので、素の `/` は
    `str / str` で TypeError になり、テスト自体が落ちていた。また ⑥ は
    `/tmp/ws`（前回ランのワークスペース）を直接コピーしていて、片付け済みの環境では
    FileNotFoundError になっていた。どちらも「テストが落ちる＝コードが壊れている」と
    誤読させるので、控え（s3-snapshot）へフォールバックさせる。
    控えは S3 の現物と md5 一致を確認済み（2026-12-06）。
    """
    return ws_tool("check_facts_consistency.py")


def ws_tool(name: str) -> Path:
    """ワークスペース側ツールの実物。無ければリポジトリの控え。"""
    live = Path("/tmp/ws/tools") / name
    if live.exists():
        return live
    return Path(ROOT) / "s3-snapshot" / "workspace" / "tools" / name


def load_gate():
    path = gate_source()
    spec = importlib.util.spec_from_file_location("cfc_1203", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- ①②③④⑤
def test_detects_missing_on_both_pages():
    print("== ① 台帳の covers から着地先を決め、未掲載を名指しする")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        facts = make_facts(tmp, {"gemini-4-live": MODELS["gemini-4-live"]})
        mod = load_gate()
        res = mod.topic_page_gaps(str(site), facts)
        slugs = {g["slug"] for g in res["gaps"]}
        check("音声モデルは /speech-api-pricing/ と /multimodal/ に紐づく",
              slugs == {"speech-api-pricing", "multimodal"}, str(slugs))
        check("/image-api-pricing/ には紐づかない（誤爆しない）",
              "image-api-pricing" not in slugs, str(slugs))
        check("/china-ai/ には紐づかない（Google なので）",
              "china-ai" not in slugs, str(slugs))


def test_error_when_declared_but_absent():
    print("== ② covered 宣言と実物の食い違いは ERROR")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        facts = make_facts(tmp, {"gemini-4-live": MODELS["gemini-4-live"]})
        mod = load_gate()
        errs, warns = mod._topic_page_coverage(site, facts)
        check("ERROR が2ページぶん出る", len(errs) == 2, str(errs))
        check("ERROR に topic-page-coverage の名前が入る",
              all("topic-page-coverage" in e for e in errs), str(errs))

        # 実物に名前を入れたら消える（ja/en 両方）
        site2 = make_site(tmp / "ok", {
            "speech-api-pricing/ja": "<td>Gemini 4 Live</td><td>$0.75 / $4.50</td>",
            "speech-api-pricing/en": "<td>Gemini 4 Live</td><td>$0.75 / $4.50</td>",
            "multimodal/ja": "<td>Gemini 4 Live</td>",
            "multimodal/en": "<td>Gemini 4 Live</td>",
        })
        errs2, _ = mod._topic_page_coverage(site2, facts)
        check("日英とも載せれば ERROR 0", errs2 == [], str(errs2))


def test_one_language_is_not_enough():
    print("== ④ 片肺（ja だけ）は鳴る")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {
            "speech-api-pricing/ja": "<td>Gemini 4 Live</td>",
            "speech-api-pricing/en": "<td>old model only</td>",
            "multimodal/ja": "<td>Gemini 4 Live</td>",
            "multimodal/en": "<td>Gemini 4 Live</td>",
        })
        facts = make_facts(tmp, {"gemini-4-live": MODELS["gemini-4-live"]})
        mod = load_gate()
        errs, _ = mod._topic_page_coverage(site, facts)
        check("en が無いので ERROR 1件", len(errs) == 1, str(errs))
        check("ERROR は en を名指しする", errs and "en" in errs[0], str(errs))


def test_undeclared_is_warned_not_silent():
    print("== ③ 着地先が未決定なら WARN（黙って緑にしない）")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        rec = dict(MODELS["gemini-4-live"])
        rec.pop("topic_pages")
        facts = make_facts(tmp, {"gemini-4-live": rec})
        mod = load_gate()
        errs, warns = mod._topic_page_coverage(site, facts)
        check("ERROR にはしない（未決定は違反ではない）", errs == [], str(errs))
        check("WARN が1件出る", len(warns) == 1, str(warns))
        check("WARN に着地先の候補が入る",
              warns and "speech-api-pricing" in warns[0] and "multimodal" in warns[0],
              str(warns))


def test_text_model_not_flagged():
    print("== ⑤ 素の文章モデルを音声/マルチモーダルに誤って紐付けない")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        facts = make_facts(tmp, {"gpt-9-text": MODELS["gpt-9-text"]})
        mod = load_gate()
        errs, warns = mod._topic_page_coverage(site, facts)
        check("ERROR 0 / WARN 0", (errs, warns) == ([], []), "%s %s" % (errs, warns))


def test_provider_page_uses_provider():
    print("== 中国系のページは provider で決まる")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        facts = make_facts(tmp, {"deepseek-x": MODELS["deepseek-x"]})
        mod = load_gate()
        res = mod.topic_page_gaps(str(site), facts)
        check("DeepSeek は /china-ai/ の候補になる",
              any(u["id"] == "deepseek-x" and "china-ai" in u["pages"]
                  for u in res["undeclared"]), str(res["undeclared"]))


def test_unknown_is_not_green():
    print("== ⑦ 判定できないときは「0件」と言わない")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        empty = tmp / "empty"
        empty.mkdir()
        facts = make_facts(tmp, {})
        mod = load_gate()
        res = mod.topic_page_gaps(str(empty), facts)
        check("ok=False で error が入る", not res["ok"] and res["error"], str(res))
        errs, warns = mod._topic_page_coverage(empty, facts)
        check("ERROR にせず WARN で『判定できず』",
              errs == [] and warns and "判定できず" in warns[0], "%s %s" % (errs, warns))


# ---------------------------------------------------------------- ⑥
def test_mission_has_topic_block():
    print("== ⑥ mission に『関連ページの追随』が入り、着地先を名指しする")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        site = make_site(tmp, {})
        ws = tmp / "ws"
        (ws / "data").mkdir(parents=True)
        (ws / "tools").mkdir()
        shutil.copy(gate_source(), ws / "tools" / "check_facts_consistency.py")
        (ws / "data" / "facts.json").write_text(
            json.dumps(make_facts(tmp, {"gemini-4-live": MODELS["gemini-4-live"]}),
                       ensure_ascii=False), encoding="utf-8")

        os.environ["SITE_LOCAL_DIR"] = str(site)
        os.environ["WORKSPACE_LOCAL_DIR"] = str(ws)
        import tools as akira_tools
        akira_tools.SITE_LOCAL_DIR = str(site)
        import main as akira_main
        akira_main.WORKSPACE_LOCAL_DIR = str(ws)
        line = akira_main._topic_pages_line("2026-12-03")
        check("見出しがある", "関連ページの追随" in line, line[:200])
        check("/multimodal/ を名指しする", "`/multimodal/`" in line, line[:300])
        check("/speech-api-pricing/ を名指しする",
              "`/speech-api-pricing/`" in line, line[:300])
        check("accept に実物 grep を要求する", "grep" in line, line[:400])
        check("ミッションの雛形に {topic_line} がある",
              "{topic_line}" in akira_main.DAILY_MISSION_TEMPLATE)


def test_docs_reference_gate():
    print("== 規約とコードの両方に置いてある（実行者側にも届く）")
    import prompts
    check("SITE_RULES に topic_pages の説明",
          "topic_pages" in prompts.SITE_RULES)
    check("エンジニアのプロンプトにも入っている",
          "speech-api-pricing" in prompts.CLAUDE_ENGINEER_PROMPT
          and "その能力を扱う既存ページ" in prompts.CLAUDE_ENGINEER_PROMPT)


def test_og_card_has_no_date():
    print("== OGカードの文面に日付・年月を焼かせない（同日の okamo 追加指摘）")
    import og_card
    # 実物（2026-12-03 に公開した /timeline/ の spec）
    bad = {"title": "主要LLM リリース年表",
           "facts": ["2025年1月〜2026年11月。発表日・料金・出典を1行ずつ",
                     "GLM-5.4（2026-11-23）Loop Transformer・750B を追加"]}
    hits = og_card.date_like_phrases(bad)
    check("実物の日付・年月を検出する", len(hits) == 2, str(hits))
    try:
        og_card.assert_no_dates(bad, "timeline/index.html")
        check("描画前に止める（ValueError）", False, "例外が出なかった")
    except ValueError as e:
        check("描画前に止める（ValueError）", "日付を焼こうとしています" in str(e), str(e))

    ok = {"title": "主要LLM リリース年表",
          "facts": ["発表日・料金・出典を1行ずつ", "GLM-5.4 Loop Transformer・750B を追加"]}
    check("日付を外せば通る", og_card.date_like_phrases(ok) == []

          and og_card.assert_no_dates(ok) is None)

    # 誤爆しないこと（モデル名の版数・金額・長さ）
    natural = ["GPT-5.6 Sol は $5.00 / $30.00", "1.05M コンテキスト・128K 出力",
               "V4.1-Flash-1017 が現行", "750B の MoE", "Gemini 4 Argon は $4.00"]
    check("版数・金額・コンテキスト長は誤爆しない",
          og_card.date_like_phrases({"facts": natural}) == [],
          str(og_card.date_like_phrases({"facts": natural})))

    # 英語表記も止める
    check("英語の月表記も検出する",
          og_card.date_like_phrases(
              {"facts": ["GLM-5.4 added (23 Nov 2026): 750B"]}) != [])

    # ワークスペース側（実際に描く道具）と同じ判定であること
    spec = importlib.util.spec_from_file_location(
        "mog_1203", ws_tool("make_og_cards.py"))
    mog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mog)
    for probe in (bad, ok, {"facts": natural}):
        check("make_og_cards と og_card の判定が一致: %s" % probe["facts"][0][:12],
              mog._date_like(probe) == og_card.date_like_phrases(probe),
              "%s != %s" % (mog._date_like(probe), og_card.date_like_phrases(probe)))


def main_() -> None:
    test_detects_missing_on_both_pages()
    test_error_when_declared_but_absent()
    test_one_language_is_not_enough()
    test_undeclared_is_warned_not_silent()
    test_text_model_not_flagged()
    test_provider_page_uses_provider()
    test_unknown_is_not_green()
    test_mission_has_topic_block()
    test_docs_reference_gate()
    test_og_card_has_no_date()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
