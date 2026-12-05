# -*- coding: utf-8 -*-
"""既存のOGP画像の文面を **台帳（data/og_specs.json）に回収する** 一回限りの移行スクリプト。

なぜ:
    2026-11-17 以降、OGカードの正は `data/og_specs.json` だが、それ以前に作った
    30枚は「Pillowスクリプトの文字列リテラル」「生成時のプロンプト」にしか文面が無く、
    公開物（PNG）にしか存在しない状態だった。SVGを原本にするには、まず**文面を台帳に
    集める**必要がある（画像からは文字を取れない）。

回収の優先順:
    1. 既存の台帳（最新。人が直したもの）
    2. 旧生成スクリプトの SPECS / make_og(...) 呼び出しリテラル
    3. それも無いページは、そのページ自身の `<h1>` と `<h2>` から機械的に作る
       （＝本文と食い違わない。内容の良し悪しは問わない方針: 2026-12-05 okamo）

出力は台帳のみ。描画は `og_card.py`（SVG原本 → PNG）が行う。

使い方:
    python scripts/build_og_specs.py \
        --site s3-snapshot/site --workspace s3-snapshot/workspace \
        --out s3-snapshot/workspace/data/og_specs.json
"""
from __future__ import annotations

import argparse
import ast
import html as htmllib
import json
import os
import re
import sys

CJK = "\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff00-\uffef"

# カードに日付・年月は焼かない（og_card.assert_no_dates と同じ方針）。
DATE_LIKE_RE = re.compile(
    r"20\d{2}\s*(?:年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?|[-/.]\s*\d{1,2}(?:\s*[-/.]\s*\d{1,2})?)"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}",
    re.I,
)

# 文面から日付だけを落とす（事実そのものは残す）。
DATE_SCRUBS = [
    # 日付を含む括弧は**括弧ごと**落とす（【2026年11月版】・（2026-11-12確認）・[Jan 2025 – Nov 2026]）
    re.compile(r"[（(【\[［][^）)】\]］]*20\d{2}[^）)】\]］]*[）)】\]］]"),
    re.compile(r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}\b", re.I),
    re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}\b", re.I),
    re.compile(r"20\d{2}年\s*\d{1,2}月\s*\d{1,2}日\s*(?:に|の|時点で)?"),
    re.compile(r"20\d{2}年\s*\d{1,2}月\s*(?:から|以降|時点)?"),
    re.compile(r"20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\s*(?:に|の|時点|確認)?"),
]

LEGACY_MODULES = [
    "parts/og/make_og_2026-10-29.py",
    "parts/og/make_og_2026-11-07_kimi.py",
    "parts/og/make_og_2026-11-15_jpy.py",
    "notes/make_og_speech_20261115.py",
]
LEGACY_CALLS = ["notes/build-2026-11-12-batch.py"]


def _clean(text: str) -> str:
    """CJK同士に紛れ込んだ空白を落とす（旧スクリプトに「コ ンテキスト」等がある）。"""
    t = re.sub(r"(?<=[%s])[ \t]+(?=[%s])" % (CJK, CJK), "", str(text))
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def _strip_dates(text: str) -> str:
    t = str(text)
    for pat in DATE_SCRUBS:
        t = pat.sub("", t)
    # 日付だけを抜いた跡に残る空の括弧（【】・[]・（））を消す
    t = re.sub(r"[（(【\[［]\s*[）)】\]］]", "", t)
    t = t.lstrip(" 　・、。,.–—-〜~:：")
    return _clean(t)


def _clip(text: str, limit: int = 44) -> str:
    """長い文を単語/文字境界で切る（英語を単語の途中で切らない）。"""
    t = _clean(text)
    if len(t) <= limit:
        return t
    cut = t[:limit]
    if " " in cut and not re.search(r"[%s]" % CJK, cut[-1:]):
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip("、,（(【[-–—・ ;:/：") + "…"


_HEAD_SPLIT = re.compile(r"\s+[—–]\s+|\s*[：:]\s*")


def _shorten(text: str, limit: int = 0) -> str:
    """カードの見出しとして読める長さにする（意味の切れ目で切る）。"""
    t = _clean(text)
    if not limit:
        limit = 30 if re.search(r"[%s]" % CJK, t) else 40
    parts = _HEAD_SPLIT.split(t, maxsplit=1)
    if len(parts) > 1 and len(parts[0]) >= 8:
        t = parts[0].strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    if " " in cut and not re.search(r"[%s]" % CJK, cut[-1:]):
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip("、,（(【[-–—・ ;") + "…"


def _legacy_from_module(path: str) -> dict:
    out = {}
    src = open(path, encoding="utf-8").read()
    for node in ast.parse(src).body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(getattr(t, "id", "") == "SPECS" for t in node.targets):
            continue
        for fn, kicker, title, facts, url in ast.literal_eval(node.value):
            out[fn] = {"kicker": kicker, "title": title, "facts": list(facts), "url": url}
    return out


def _legacy_from_calls(path: str) -> dict:
    out = {}
    src = open(path, encoding="utf-8").read()
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Call) or getattr(node.func, "id", "") != "make_og":
            continue
        try:
            args = [ast.literal_eval(a) for a in node.args]
        except Exception:                       # noqa: BLE001  動的な呼び出しは無視
            continue
        if len(args) >= 5 and isinstance(args[0], str) and args[0].endswith(".png"):
            out[args[0]] = {"kicker": args[1], "title": args[2],
                            "facts": list(args[3]), "url": args[4]}
    return out


def _page_map(site: str) -> dict:
    """assets/og/*.png → その画像を og:image にしているページ（相対パス）。"""
    m = {}
    for root, _dirs, files in os.walk(site):
        if "index.html" not in files:
            continue
        p = os.path.join(root, "index.html")
        s = open(p, encoding="utf-8", errors="replace").read()
        mm = re.search(r'<meta property="og:image" content="([^"]+)"', s)
        if not mm or "/assets/og/" not in mm.group(1):
            continue
        fname = mm.group(1).split("?")[0].rsplit("/assets/og/", 1)[1]
        rel = os.path.relpath(p, site).replace(os.sep, "/")
        m.setdefault(fname, rel)
    return m


def _visible(frag: str) -> str:
    t = re.sub(r"<br\s*/?>", " ", frag, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = htmllib.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def _derive(site: str, page: str, lang: str) -> dict:
    """ページ自身の h1 / h2 から作る（本文と食い違わない。内容の良し悪しは問わない）。"""
    s = open(os.path.join(site, page), encoding="utf-8", errors="replace").read()
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    raw = re.sub(r"<br\s*/?>", "\n", h1.group(1), flags=re.I) if h1 else ""
    title = _visible(raw.split("\n")[0]) if raw else page.split("/")[0]
    title = _shorten(_strip_dates(title))
    if not title:
        title = page.replace("/index.html", "").split("/")[-1]
    facts, seen = [], {title}
    # 1) まずページの要約（meta description）の先頭文。カードだけで中身が伝わる。
    md = re.search(r'<meta name="description" content="([^"]*)"', s)
    if md:
        text = _strip_dates(htmllib.unescape(md.group(1)))
        # 文の切れ目は「。」か「. + 空白」だけ（GPT-6.1 のような版数で切らない）
        for part in re.split(r"(?<=。)|(?<=[.!?])(?=\s)", text):
            part = part.strip(" 　")
            if len(part) >= 10 and part not in seen:
                seen.add(part)
                facts.append(_clip(part, 56))
                break
    # 2) 足りない分はページの h2（見出し）で埋める。
    for frag in re.findall(r"<h2[^>]*>(.*?)</h2>", s, re.S):
        if len(facts) >= 3:
            break
        t = _visible(frag)
        t = re.sub(r"\s*(?:New|NEW|更新|新着)\s*$", "", t)
        t = _strip_dates(t)
        if not t or t in seen or len(t) < 4:
            continue
        if any(t in f for f in facts):      # 「OpenAI」が要約に含まれるなら重複
            continue
        seen.add(t)
        facts.append(_clip(t, 56))
    if not facts:
        facts = ["LLM Data Hub"]
    return {"kicker": "LLM Data Hub", "title": title, "facts": facts,
            "url": "llm.okamomedia.tokyo/" + page.replace("index.html", "")}


def _url_for(page: str) -> str:
    return "llm.okamomedia.tokyo/" + page.replace("index.html", "")


def build(site: str, workspace: str, out: str, src_ledger: str | None = None) -> dict:
    source = src_ledger or os.path.join(workspace, "data", "og_specs.json")
    ledger = {}
    if os.path.exists(source):
        ledger = json.load(open(source, encoding="utf-8")).get("pages") or {}

    legacy = {}
    for rel in LEGACY_MODULES:
        p = os.path.join(workspace, rel)
        if os.path.exists(p):
            legacy.update(_legacy_from_module(p))
    for rel in LEGACY_CALLS:
        p = os.path.join(workspace, rel)
        if os.path.exists(p):
            legacy.update(_legacy_from_calls(p))

    page_of = _page_map(site)
    images = sorted(f for f in os.listdir(os.path.join(site, "assets", "og")) if f.endswith(".png"))

    pages, stats = {}, {"ledger": 0, "legacy": 0, "auto": 0}
    for img in images:
        page = page_of.get(img)
        if not page:
            print("WARN 参照ページが無い画像: %s" % img, file=sys.stderr)
            continue
        old = ledger.get(page)
        if old:
            spec = dict(old)
            spec["facts"] = list(spec.get("facts") or [])
            spec["_source"] = "ledger"
        elif img in legacy:
            spec = dict(legacy[img])
            spec["_source"] = "legacy"
        else:
            spec = _derive(site, page, "en" if page.startswith("en/") else "ja")
            spec["_source"] = "auto"

        spec["image"] = img
        spec["lang"] = "en" if page.startswith("en/") else "ja"
        spec["kicker"] = _clean(spec.get("kicker") or "LLM Data Hub")
        spec["title"] = _clean(spec.get("title") or "")
        spec["url"] = spec.get("url") or _url_for(page)
        if page.startswith("en/") and not spec["url"].startswith("llm.okamomedia.tokyo/en/"):
            spec["url"] = _url_for(page)

        # 日付を焼かない: 落としても意味が残るものは落とし、残らなければ捨てる。
        title = spec["title"]
        if DATE_LIKE_RE.search(title):
            title = _strip_dates(title) or _derive(site, page, spec["lang"])["title"]
        spec["title"] = title
        facts = []
        for f in spec["facts"]:
            f = _strip_dates(f)
            if not f or DATE_LIKE_RE.search(f):
                continue
            if len(f) >= 4 and f not in facts:
                facts.append(f)
        spec["facts"] = facts[:3]

        spec.setdefault("generated", "2026-12-05")
        stats[spec["_source"]] += 1
        pages[page] = spec

    data = dict(ledger)
    data["schema_note"] = (
        "OGカード（各ページ先頭のメインビジュアル）の唯一の真実。"
        "SVGの原本は data/og_svg/<image>.svg（og_card.py が台帳から生成）。"
        "配信は PNG（SNSはSVGを描かない）。ページ本文を更新したら、ここの facts と "
        "generated を更新して og_card.py で描き直す。generated がページの dateModified より "
        "古いと page_audit.py の R5 が ERROR にする（2026-11-17：/china-ai/ の画像だけ "
        "古い情報を映していた事故の再発防止）。_source は文面の出どころ"
        "（ledger=台帳, legacy=旧生成スクリプト, auto=ページのh1/h2から機械生成）。")
    data["updated"] = "2026-12-05"
    data["pages"] = pages
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print("wrote %s: %d pages (%s)" % (out, len(pages), stats))
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="s3-snapshot/site")
    ap.add_argument("--workspace", default="s3-snapshot/workspace")
    ap.add_argument("--in", dest="src_ledger", default=None,
                    help="既存台帳（既定: <workspace>/data/og_specs.json）")
    ap.add_argument("--out", default="s3-snapshot/workspace/data/og_specs.json")
    a = ap.parse_args()
    build(a.site, a.workspace, a.out, a.src_ledger)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
