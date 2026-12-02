"""サイト横断の整合性チェッカー（LLM Data Hub）: ページ間で事実が食い違っていないかを見る。

背景（2026-11-14）:
    既存の公開ゲートは「1ページの構造」（check_site_pages）と「日付」（check_dates）だけ
    を見ていた。そのため、次の3種類の故障が全部すり抜けて公開されていた。

      1. /timeline/ の並び順が壊れている（新規が末尾に追記され、降順でない）
      2. 日英でエントリ数が違う（ja 54件 / en 49件。凍結中に追加した5件が欠落）
      3. 同じモデルの状態がページによって違う（/china-ai/ に「プレビュー開始」と
         「公式は学習中」が併存、/pricing/ に Hydrogen が無い）

    どれもHTTP 200で本文も読めるため「表示されない誤情報」になる。原因は
    「事実の置き場所がHTMLの文章」であること（docs/facts-ledger-plan-2026-11-14.md）。
    恒久対策（facts.json + レンダラ）は未実装なので、まず**検出だけ**を機械化する。

検査項目:
    [ERROR] timeline-integrity
        - tl-date が YYYY-MM-DD でない
        - 日付が降順でない
        - 同一ファイル内で id が重複
        - ja と en の id 集合が一致しない
    [WARN]  coverage
        - 直近30日の timeline エントリのモデル名が /pricing/ にも
          data/models.json にも無い（反映漏れの疑い）
    [WARN]  sot-drift
        - /workspace/data/price-sot.json の last_verified が14日より古い
        - 直近30日の timeline エントリが SOT に無い
    [ERROR] topic-page-coverage
        - `topic_pages` で covered と宣言したモデル名が、その特集ページの
          日英どちらかの本文に無い（2026-12-03 追加）
        - `topic_pages` のキーが台帳 features に無い／値が covered・n/a 以外
    [WARN]  topic-page-coverage
        - 直近30日・単価ありのモデルが、`covers` に当てはまる特集ページを
          持つのに `topic_pages` を一度も書いていない（着地先が未決定）
    [INFO]  append-style
        - 「YYYY-MM-DD 追記」「Update, YYYY-MM-DD」形式のブロックを持つページ数。
          日付付きの注記そのものは正当な運用なので、**件数そのものは善悪ではない**。
          見るのは推移で、**増え続けるなら「追記型編集」が直っていない**（仮説H1の判定指標）。
          2026-11-14 の実測は 8件（claude-fable-5-1 / deepseek-v4-1-flash(2) /
          deepseek-v4-pro / gpt-6 / en/gpt-6 / multimodal / qwen-3-8-flash / timeline）。

使い方:
    python3 /workspace/tools/check_facts_consistency.py [site_dir]
    site_dir 省略時は環境変数 SITE_LOCAL_DIR、無ければ /tmp/site。
    ワークスペースは WORKSPACE_DIR（既定 /workspace）。

import時のネットワーク通信・ファイル書込は行わない（読取のみ）。
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from strands import tool

DEFAULT_SITE_DIRS = (os.environ.get("SITE_LOCAL_DIR", ""), "/tmp/site")
WORKSPACE_DIR = os.environ.get("WORKSPACE_DIR", "/workspace")
SOT_REL = "data/price-sot.json"
RECENT_DAYS = 30
SOT_MAX_AGE_DAYS = 14

ART_RE = re.compile(r'<article class="tl-item[^"]*" id="([^"]+)">(.*?)</article>', re.S)
DATE_RE = re.compile(r'<div class="tl-date">([^<\s]*)')
TITLE_RE = re.compile(r'<h2 class="tl-title">(.*?)</h2>', re.S)
APPEND_RE = re.compile(r'(?:<strong>)?\d{4}-\d{2}-\d{2}\s*追記|Update,\s*\d{4}-\d{2}-\d{2}')


def _load_facts():
    """台帳（WORKSPACE_DIR/data/facts.json）を読む。読めなければ None。"""
    p = Path(WORKSPACE_DIR) / "data" / "facts.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _norm(text: str) -> str:
    """比較用の正規化（タグ除去・空白/ハイフン除去・小文字化）。"""
    t = re.sub(r"<[^>]+>", "", text)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&")
    return re.sub(r"[\s\-–—_/]+", "", t).lower()


def _timeline(site: Path, rel: str):
    path = site / rel
    if not path.exists():
        return None
    html = path.read_text(encoding="utf-8", errors="replace")
    out = []
    for m in ART_RE.finditer(html):
        aid, body = m.group(1), m.group(2)
        d = DATE_RE.search(body)
        t = TITLE_RE.search(body)
        out.append({
            "id": aid,
            "date": d.group(1) if d else "",
            "title": t.group(1) if t else "",
        })
    return out


def _models_json_names(site: Path):
    path = site / "data" / "models.json"
    if not path.exists():
        return set()
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return set()
    return {_norm(m.get("name", "")) for m in d.get("models", []) if isinstance(m, dict)}


def _calc_price_drift(site: Path, facts: dict) -> list:
    """計算機データの単価が台帳より古くないか（2026-12-01 追加・ERROR）。

    なぜ:
        11-30 で終わった導入価格（Gemini 4 Argon/Carbon $2/$10、GPT-5.6 Sol $4/$20）が
        12-01 のランでも計算機に残っていた。料金表は台帳から描き直されて $4/$20 に
        なったのに `data/models.json` は**新規の追加しか**しておらず、既存行は
        11-30 のまま固定されていた。既存の検査（ga-not-in-calculator ほか）は
        **名前の有無しか見ていない**ので、値が違っても全部緑だった。

    規則は render_site.calc_price_targets と同じ。次は判定しない（誤検知より
    「決めない」を選ぶ）:
      ・計算機に同じ名前の行が2本以上ある（DeepSeek のオフピーク/ピーク行）
      ・台帳に同じ名前で違う単価が2つ以上ある（どちらが正か決められない）
      ・台帳の shown_on に calculator が無い（計算機に出さない決定）
    """
    path = site / "data" / "models.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    rows = [m for m in (payload.get("models") or []) if isinstance(m, dict)]
    by_name: dict = {}
    for mid, r in sorted((facts.get("models") or {}).items()):
        if not isinstance(r, dict):
            continue
        p = r.get("price")
        if not p or p.get("input") is None or p.get("output") is None:
            continue
        if "shown_on" in r and "calculator" not in (r.get("shown_on") or []):
            continue
        name = p.get("name") or ((r.get("names") or {}).get("ja") or "")
        key = _norm(name)
        if key:
            by_name.setdefault(key, []).append((mid, p))
    rows_by_name: dict = {}
    for i, row in enumerate(rows):
        rows_by_name.setdefault(_norm(row.get("name") or ""), []).append(i)
    out = []
    for key, cands in by_name.items():
        idx = rows_by_name.get(key) or []
        if len(idx) != 1:
            continue
        vals = {(float(p["input"]), float(p["output"])) for _mid, p in cands}
        if len(vals) != 1:
            continue
        row = rows[idx[0]]
        want = vals.pop()
        try:
            got = (float(row.get("input")), float(row.get("output")))
        except (TypeError, ValueError):
            out.append("calc-price-drift: %s の単価が数値でない（%r/%r）"
                       % (row.get("name"), row.get("input"), row.get("output")))
            continue
        if got != want:
            out.append("calc-price-drift: %s の計算機単価 $%s/$%s が台帳 $%s/$%s と違う"
                       "（料金改定・導入価格の終了が計算機に届いていない）"
                       " → render_site で data/models.json を描き直す"
                       % (row.get("name"), got[0], got[1], want[0], want[1]))
    return out


# --------------------------------------------------------------------------
# 特集ページ（能力別の既存ページ）への追随 — 2026-12-03 追加
#
# なぜ:
#     12-03 のランは gemini-4-live / gemini-4-live-translate を台帳に入れ、
#     **料金比較・計算機・年表の3面だけ**を直して完了にした。ところが
#     `/multimodal/` の「リアルタイム音声対話」の行は Gemini 3.8 Live のまま、
#     `/speech-api-pricing/` は音声APIのページなのに新モデルが1行も無い。
#     Akira 自身がログで「multimodal に関係するかも」と書いたのに、合格条件
#     （accept）にその2ページが入っていなかったので誰も直さなかった。
#     3面は**コードが描ける面**でしかない。能力別の特集ページは HTML の文章なので
#     台帳からは自動で生えない＝**人が（Akiraが）着地させないと静かに腐る**。
#     だから「どのページに載せるかを決めたか」と「決めた通りに載ったか」を機械で見る。
#
# 規則:
#   [ERROR] topic-page-coverage
#     - モデルの `topic_pages` がオブジェクトでない
#     - `topic_pages` のキーが台帳 features に無いページ
#     - 値が covered / n/a 以外
#     - covered と宣言したのに、そのページの**日英どちらか**に名前が無い
#   [WARN]  topic-page-coverage
#     - 直近30日・単価ありのモデルが、`covers` に当てはまる特集ページがあるのに
#       `topic_pages` を一度も書いていない（＝着地先を決めていない）
#
# 「決めていない」を ERROR にしない理由: 既存94モデルの大半は判断済みで、
# 遡って全部に欄を足す作業は価値より高い。mission 側（main.py）が同じ関数で
# 毎朝「未掲載」を名指しするので、見落としは WARN でも表に出る。
TOPIC_RECENT_DAYS = 30
MODALITY_KEYWORDS = {
    "audio": ("音声", "audio", "tts", "asr", "speech", "voice", "realtime",
              "同時通訳", "live api", "live streaming"),
    "image": ("画像", "image"),
    "video": ("動画", "video"),
}
TOPIC_DECISIONS = ("covered", "n/a")


def _modalities(rec: dict) -> set:
    """レコードのモダリティ。明示（`modalities`）が無ければ名前と価格注記から推測。

    推測は**候補を出すためだけ**に使う（gate の ERROR 判定には使わない）。
    """
    explicit = [str(x).lower() for x in (rec.get("modalities") or [])]
    if explicit:
        return set(explicit)
    blob = " ".join([
        json.dumps(rec.get("price") or {}, ensure_ascii=False),
        json.dumps(rec.get("names") or {}, ensure_ascii=False),
        str(rec.get("id") or ""),
    ]).lower()
    return {m for m, kws in MODALITY_KEYWORDS.items() if any(k in blob for k in kws)}


def _model_name_candidates(mid: str, rec: dict) -> list:
    """サイト本文と突き合わせる名前候補（短すぎるものは誤ヒットするので捨てる）。"""
    cands = [(rec.get("price") or {}).get("name") or ""]
    for k in ("ja", "en"):
        cands += [x.strip() for x in str((rec.get("names") or {}).get(k) or "").split("/")]
    cands.append(mid)
    return [c for c in cands if c and len(_norm(c)) >= 6]


def _topic_page_texts(site: Path, feats: dict) -> dict:
    """特集ページの本文（正規化済み）を (slug, lang) で読む。"""
    texts = {}
    for slug in feats:
        for lang, rel in (("ja", "%s/index.html" % slug),
                          ("en", "en/%s/index.html" % slug)):
            p = site / rel
            if p.exists():
                texts[(slug, lang)] = _norm(p.read_text(encoding="utf-8", errors="replace"))
    return texts


def _topic_relevant_pages(rec: dict, feats: dict) -> list:
    """そのモデルを載せるべき特集ページの slug を返す（`covers` の宣言で決める）。

    `covers` が無いページは判定しない（推測で「載せるべき」と言わない）。
    """
    mods = _modalities(rec)
    out = []
    for slug, f in feats.items():
        cov = (f or {}).get("covers") or {}
        provs = cov.get("providers") or []
        cmods = set(cov.get("modalities") or [])
        if not provs and not cmods:
            continue
        if provs and "*" not in provs and (rec.get("provider") or "") not in provs:
            continue
        if cmods and not (mods & cmods):
            continue
        out.append(slug)
    return out


def topic_page_gaps(site_dir: str, facts: dict) -> dict:
    """特集ページの取りこぼしを列挙する（gate と毎朝の mission が共有する）。

    返り値: {"ok": bool, "error": str|None, "checked": [slug...],
             "gaps": [{"slug", "models": [{"id","released","declared"}]}],
             "undeclared": [{"id","released","pages":[...]}]}
    """
    res = {"ok": False, "error": None, "checked": [], "gaps": [],
           "undeclared": [], "invalid": []}
    site = Path(site_dir)
    if not site.is_dir():
        res["error"] = "site dir not found: %s" % site_dir
        return res
    feats = facts.get("features") or {}
    if not isinstance(feats, dict) or not feats:
        res["error"] = "台帳に features が無い（特集ページの一覧が引けない）"
        return res
    texts = _topic_page_texts(site, feats)
    if not texts:
        res["error"] = "特集ページのHTMLが1枚も読めない"
        return res
    res["checked"] = sorted(feats)
    today = date.today()

    gaps = {}
    for mid, rec in sorted((facts.get("models") or {}).items()):
        if not isinstance(rec, dict):
            continue
        cands = _model_name_candidates(mid, rec)
        if not cands:
            continue

        def _missing(slug, langs=("ja", "en")):
            return [lang for lang in langs
                    if (slug, lang) not in texts
                    or not any(_norm(c) in texts[(slug, lang)] for c in cands)]

        declared = rec.get("topic_pages")
        if declared is not None and not isinstance(declared, dict):
            res["invalid"].append({"id": mid, "why": "topic_pages がオブジェクトでない"})
            declared = {}
        declared = declared or {}
        for slug, decision in sorted(declared.items()):
            if slug not in feats:
                res["invalid"].append(
                    {"id": mid, "why": "topic_pages のキー %r が台帳 features に無い" % slug})
                continue
            if decision not in TOPIC_DECISIONS:
                res["invalid"].append(
                    {"id": mid, "why": "topic_pages[%s]=%r は covered / n/a のどちらか"
                                       % (slug, decision)})
                continue
            if decision != "covered":
                continue
            miss = _missing(slug)
            if miss:
                gaps.setdefault(slug, []).append(
                    {"id": mid, "released": rec.get("released") or "",
                     "declared": True, "langs": miss})

        # まだ決めていないモデルだけを候補にする（判断済みを蒸し返さない）
        try:
            age = (today - date.fromisoformat(rec.get("released") or "")).days
        except ValueError:
            continue
        price = rec.get("price") or {}
        if age < 0 or age > TOPIC_RECENT_DAYS:
            continue
        if price.get("input") is None or price.get("output") is None:
            continue
        if declared:
            continue
        rel_pages = [s for s in _topic_relevant_pages(rec, feats) if _missing(s)]
        if rel_pages:
            res["undeclared"].append({"id": mid, "released": rec.get("released") or "",
                                      "pages": rel_pages})

    res["gaps"] = [{"slug": s, "models": v} for s, v in sorted(gaps.items())]
    res["ok"] = True
    return res


def _topic_page_coverage(site: Path, facts: dict) -> tuple:
    """特集ページ追随の ERROR / WARN を作る（上記規則）。"""
    errors, warns = [], []
    g = topic_page_gaps(str(site), facts)
    if not g["ok"]:
        # 判定できないことを緑にしない（読めない＝不明と書く）
        warns.append("topic-page-coverage: 判定できず（%s）" % g["error"])
        return errors, warns
    for item in g["gaps"]:
        for m in item["models"]:
            errors.append(
                "topic-page-coverage: %s は /%s/ を covered と宣言しているが %s の本文に"
                "名前が無い（載せるか topic_pages を n/a に変える）"
                % (m["id"], item["slug"], "/".join(m["langs"])))
    for bad in g["invalid"]:
        errors.append("topic-page-coverage: %s … %s" % (bad["id"], bad["why"]))
    for u in g["undeclared"]:
        warns.append(
            "topic-page-coverage: %s（%s）は %s に載せるべき疑いがあるが topic_pages が未記入"
            "（載せる／n/a を台帳に書く）"
            % (u["id"], u["released"], "・".join("/%s/" % p for p in u["pages"])))
    return errors, warns


def _short_name(title: str) -> str:
    """「Gemini 4 Hydrogen 発表 — …」から「Gemini 4 Hydrogen」を取り出す（表示用）。"""
    return _name_candidates(title)[0] if _name_candidates(title) else ""


def _name_candidates(title: str):
    """タイトルから比較用のモデル名候補を作る。

    「Claude Fable 5.2 / Mythos 5.2 公開 — …」のように複数名を含むタイトルは
    分割して**どれか1つでも一致すれば反映済み**とみなす（そうしないと常に
    「未反映」の誤検知になる）。
    """
    head = re.split(r"\s+—\s+|\s+-\s+", title)[0]
    head = re.sub(r"<[^>]+>", "", head)
    head = re.sub(r"\s*(発表|公開|提供開始|が一般提供へ|released|announced|goes live|goes generally available)$",
                  "", head.strip())
    parts = re.split(r"\s*[/／・]\s*", head)
    out = []
    for p in parts:
        p = re.sub(r"\s*(シリーズ|series)$", "", p.strip())
        if p:
            out.append(p)
    return out or [head.strip()]


def report(site_dir: str) -> str:
    site = Path(site_dir)
    if not site.is_dir():
        return "site dir not found: %s" % site_dir
    errors, warns, infos = [], [], []

    # --- 1. timeline の構造 ---
    ja = _timeline(site, "timeline/index.html")
    en = _timeline(site, "en/timeline/index.html")
    if ja is None or en is None:
        warns.append("timeline-integrity: timeline/index.html か en/timeline/index.html が見つかりません")
    else:
        for label, items in (("ja", ja), ("en", en)):
            dates = [x["date"] for x in items]
            bad = [d for d in dates if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or "")]
            if bad:
                errors.append("timeline-integrity: %s に YYYY-MM-DD でない日付が %d 件: %s"
                              % (label, len(bad), ", ".join(sorted(set(bad))[:5])))
            valid = [d for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or "")]
            if valid != sorted(valid, reverse=True):
                # 最初に崩れた位置を指す（直すときに1件目を見ればよい）
                bad_at = next(i for i in range(1, len(valid)) if valid[i] > valid[i - 1])
                errors.append("timeline-integrity: %s が日付降順でない（%s の位置: %s → %s）"
                              % (label, bad_at + 1, valid[bad_at - 1], valid[bad_at]))
            ids = [x["id"] for x in items]
            dup = sorted({i for i in ids if ids.count(i) > 1})
            if dup:
                errors.append("timeline-integrity: %s で id 重複: %s" % (label, ", ".join(dup)))
        only_ja = {x["id"] for x in ja} - {x["id"] for x in en}
        only_en = {x["id"] for x in en} - {x["id"] for x in ja}
        if only_ja or only_en:
            errors.append("timeline-integrity: ja のみ %d 件 / en のみ %d 件（ja=%d, en=%d）: %s%s"
                          % (len(only_ja), len(only_en), len(ja), len(en),
                             ",".join(sorted(only_ja)[:6]),
                             (" / " + ",".join(sorted(only_en)[:6])) if only_en else ""))
        infos.append("timeline: ja %d件 / en %d件" % (len(ja), len(en)))

    # --- 2. 直近エントリの反映漏れ ---
    recent = []
    cutoff = (date.today() - timedelta(days=RECENT_DAYS)).isoformat()
    for x in (ja or []):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["date"] or "") and x["date"] >= cutoff:
            recent.append(x)
    if recent:
        pricing_html = ""
        for rel in ("pricing/index.html", "en/pricing/index.html"):
            p = site / rel
            if p.exists():
                pricing_html += p.read_text(encoding="utf-8", errors="replace")
        pricing_norm = _norm(pricing_html)
        calc = _models_json_names(site)
        missing = []
        for x in recent:
            cands = [c for c in _name_candidates(x["title"]) if c]
            if not cands:
                continue
            if any(_norm(c) in pricing_norm or _norm(c) in calc for c in cands):
                continue
            missing.append("%s(%s)" % (cands[0], x["date"]))
        if missing:
            warns.append("coverage: 直近%d日の年表エントリが /pricing/ と計算機データのどちらにも無い %d件: %s"
                         % (RECENT_DAYS, len(missing), ", ".join(missing[:8])))

    # --- 2b. GA なのに料金・掲載先が欠けている（2026-11-15 追加・ERROR）---
    # 11-15 に Claude Fable 5.2 と Muse Ember が「status=ga なのに price=null」で
    # 計算機に入っていないことが判明した。ステータスを上げたときに単価を入れ忘れる、
    # という**毎回起きる**型なので機械で止める。
    facts = _load_facts()
    if facts:
        models = _models_json_names(site)
        calc_norm = _norm(" ".join(models))
        tl_norm = _norm((site / "timeline/index.html").read_text(encoding="utf-8", errors="replace")
                        + (site / "en/timeline/index.html").read_text(encoding="utf-8", errors="replace"))
        for mid, r in sorted((facts.get("models") or {}).items()):
            if (r.get("status") or "") != "ga":
                continue
            price = r.get("price") or {}
            if price.get("input") is None or price.get("output") is None:
                errors.append("ga-without-price: %s は status=ga なのに単価が無い"
                              "（料金比較と計算機に入らない。sources の逐語から price を埋める）" % mid)
            names = [((r.get("names") or {}).get(k) or "") for k in ("ja", "en")]
            cands = [c for n in names for c in _name_candidates(n) if c] or [mid]
            if not any(_norm(c) in calc_norm for c in cands):
                errors.append("ga-not-in-calculator: %s が data/models.json に無い"
                              "（計算機に出ない）" % mid)
            if not any(_norm(c) in pricing_norm for c in cands):
                errors.append("ga-not-in-pricing: %s が /pricing/ に無い" % mid)
            if not any(_norm(c) in tl_norm for c in cands):
                errors.append("ga-not-in-timeline: %s が /timeline/ に無い" % mid)

        # 2b-2. 名前はあるが**値が古い**（2026-12-01 追加）
        errors += _calc_price_drift(site, facts)

        # 2b-3. 能力別の特集ページへの追随（2026-12-03 追加）
        #   3面（料金・計算機・年表）だけ直して終わると、/multimodal/ や
        #   /speech-api-pricing/ が旧モデルのまま静かに残る。
        tp_errors, tp_warns = _topic_page_coverage(site, facts)
        errors += tp_errors
        warns += tp_warns

    # --- 2c. platform_lifecycle（2026-11-29 追加・ERROR）---
    # Gemini は配布元（Gemini API / Enterprise Agent Platform）で廃止日が違う。
    # 11-29 に「同じ 2.5 Flash なのに 10-20 と 12-01 の2つの日付がある」ことで
    # okamo が混乱した。台帳に platform × model で持たせたので、**根拠の無い行は
    # 書けない**ようにする（推測で日付を埋めるのが一番危ない）。
    if facts:
        pl = facts.get("platform_lifecycle") or {}
        known_platforms = {k for k in (facts.get("platforms") or {}) if k != "schema_note"}
        seen_pairs = set()
        for i, row in enumerate(pl.get("rows") or []):
            if not isinstance(row, dict):
                errors.append("platform-lifecycle: rows[%d] がオブジェクトでない" % i)
                continue
            pf = row.get("platform") or ""
            mid = row.get("model_id") or ""
            tag = "platform-lifecycle: %s/%s" % (pf or "?", mid or "?")
            if pf not in known_platforms:
                errors.append("%s: platform が platforms に無い（%r）" % (tag, pf))
            if not mid:
                errors.append("%s: model_id が空" % tag)
            src = str(row.get("source") or "")
            if not src.startswith("http"):
                errors.append("%s: 一次情報の URL が無い（推測で書かない）" % tag)
            fa = str(row.get("fetched_at") or "")
            if not re.match(r"^20\d{2}-\d{2}-\d{2}$", fa):
                errors.append("%s: fetched_at が YYYY-MM-DD でない（%r）" % (tag, fa))
            sd = row.get("shutdown")
            if sd is not None and not re.match(r"^20\d{2}-\d{2}-\d{2}$", str(sd)):
                errors.append("%s: shutdown が YYYY-MM-DD か null でない（%r）" % (tag, sd))
            pair = (pf, mid)
            if pair in seen_pairs:
                errors.append("%s: (platform, model_id) が重複している" % tag)
            seen_pairs.add(pair)

    # --- 3. SOT の鮮度 ---
    sot_path = Path(WORKSPACE_DIR) / SOT_REL
    if sot_path.exists():
        try:
            sot = json.loads(sot_path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            warns.append("sot-drift: %s が JSON として読めません: %s" % (SOT_REL, e))
            sot = None
        if sot:
            lv = str(sot.get("last_verified", ""))
            try:
                age = (date.today() - datetime.strptime(lv[:10], "%Y-%m-%d").date()).days
            except Exception:  # noqa: BLE001
                age = None
                warns.append("sot-drift: last_verified を読めません（%r）" % lv)
            if age is not None and age > SOT_MAX_AGE_DAYS:
                warns.append("sot-drift: %s の last_verified=%s が %d日前（>%d日）"
                             % (SOT_REL, lv[:10], age, SOT_MAX_AGE_DAYS))
            keys = set()
            models = sot.get("models")
            if isinstance(models, dict):
                for k, v in models.items():
                    keys.add(_norm(k))
                    if isinstance(v, dict):
                        keys.add(_norm(v.get("name_en", "")))
                        keys.add(_norm(v.get("name_ja", "")))
            gap = []
            for x in recent:
                cands = [c for c in _name_candidates(x["title"]) if c]
                if not cands or any(_norm(c) in keys for c in cands):
                    continue
                gap.append(cands[0])
            if gap:
                warns.append("sot-drift: 直近%d日の年表エントリで SOT 未収録 %d件: %s"
                             % (RECENT_DAYS, len(gap), ", ".join(dict.fromkeys(gap))))
    else:
        warns.append("sot-drift: %s が見つかりません（WORKSPACE_DIR=%s）" % (SOT_REL, WORKSPACE_DIR))

    # --- 4. 追記型編集の残数（H1の判定指標）---
    appended = []
    for p in sorted(site.rglob("*.html")):
        try:
            html = p.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        n = len(APPEND_RE.findall(html))
        if n:
            appended.append("%s(%d)" % (p.relative_to(site).as_posix(), n))
    infos.append("append-style: 追記ブロックを持つページ %d件%s"
                 % (len(appended), (" … " + ", ".join(appended[:8])) if appended else ""))

    lines = ["checked %d html files in %s" % (len(list(site.rglob("*.html"))), site)]
    lines += ["[ERROR] " + e for e in errors]
    lines += ["[WARN]  " + w for w in warns]
    lines += ["[INFO]  " + i for i in infos]
    lines.append("ERROR: %d / WARN: %d" % (len(errors), len(warns)))
    return "\n".join(lines)


@tool
def check_facts_consistency(site_dir: str = "") -> str:
    """サイト横断の整合性を検査する（読み取り専用・LLMコスト0）。

    timeline の並び順・日付形式・日英のエントリ差分、直近エントリの反映漏れ、
    price-sot.json の鮮度、追記型編集の残数をまとめて報告する。
    公開前のゲートとして使い、ERROR が 1件でもあれば公開しない。

    Args:
        site_dir: 検査するローカルサイトのディレクトリ。省略時は SITE_LOCAL_DIR、無ければ /tmp/site。
    """
    if not site_dir:
        for cand in DEFAULT_SITE_DIRS:
            if cand and os.path.isdir(cand):
                site_dir = cand
                break
    if not site_dir or not os.path.isdir(site_dir):
        return "site dir not found"
    return report(site_dir)


TOOL = check_facts_consistency

if __name__ == "__main__":
    default = os.environ.get("SITE_LOCAL_DIR", "") or "/tmp/site"
    if len(sys.argv) > 2:            # ローカル検証用: 第2引数でワークスペースを指定
        WORKSPACE_DIR = sys.argv[2]
    print(report(sys.argv[1] if len(sys.argv) > 1 else default))
