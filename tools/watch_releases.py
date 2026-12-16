"""公式ソースの「新モデル」をコードで見張る（2026-11-21 追加）。

なぜ:
    2026-11-21 のランは GPT-6.2 Astra / Sol の公開に**気づかなかった**。
    原因は `_propose_themes()` の「新モデルの漏れ」判定が**台帳（facts.json）を
    自分で走査していた**こと。台帳に無いモデルは候補になりえないので、
    台帳が古いと「漏れ 0件」という**偽の緑**を出す。

    だから見張る先を台帳ではなく**各社の公式料金ページ**にする。
    ここで「公式ページに載っているのに台帳に無いID」を出し、ミッションの先頭に
    差し込む。LLMは「調べるかどうか」を判断するのではなく、
    **既に見つかっている候補を確認する**だけでよくなる。

取りこぼしの扱い（重要）:
    取得に失敗したソースは「新モデル無し」ではない。`ok_sources` と
    `failed_sources` を分けて返し、失敗があればミッションにも「**不明**」と書く。
    （2026-11-15 の鮮度キューが2ラン連続0件だった型＝静かな偽OKを繰り返さない）

    **見張っていない社**も同じ扱い（2026-12-01）:
        2026-12-01 まで見張りは4社（openai/anthropic/google/deepseek）だけだったのに、
        日報には「台帳に無いモデルIDは 0件」とだけ出ていた。読む側にも書く側にも
        「全社確認済み」に見える。実際 Qwen4-Max の API 単価（$1.50/$4.50、
        2026-11-15 提供開始）に気づいたのは見張りではなく okamo の指摘だった（11-19）。
        `UNWATCHED_PROVIDERS` を必ずミッション行に出す。

保存先: <WORKSPACE>/data/release_watch.json（日をまたいで持ち越す）

系列名が数字で始まらないモデル（2026-12-11 追加）:
    2026-12-08 に GA した `gemini-nano-banana-3` は Google の料金ページに載って
    いたのに、抽出パターンが `gemini-[0-9]` だったため**一度も拾われず**、
    さらに系列判定（`gemini-(\\d+)`）も通らず `continue` で捨てられていた。
    12-10 の日報は「台帳に無いモデルIDは 0件」＝偽の緑。
    → 抽出を `gemini-[a-z0-9]` に広げ、系列判定に汎用の `_generic_family` を足した。
      台帳に同じ系列が無いIDは候補枠を食わせず `unclassified_ids` として別枠で出す
      （黙って捨てない。0件とも書かない）。
"""
from __future__ import annotations

import html as html_lib
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from strands import tool

JST = timezone(timedelta(hours=9))
WORKSPACE = os.environ.get("WORKSPACE_LOCAL_DIR", "/workspace")
WATCH_PATH = os.path.join(WORKSPACE, "data", "release_watch.json")
TIMEOUT = 20
MAX_PENDING = 12
# 台帳のどの系列にも当たらないID（新しい命名の系列）を別枠で見せる上限と回数。
# 候補枠（MAX_PENDING）を食わせない。ただし**黙って捨てない**のが要点。
MAX_UNCLASSIFIED = 6
UNCLASSIFIED_REPEATS = 3
# 取得に使ってよい時間の上限（秒）。ソースを増やしたぶん、1社が固まると
# ランの頭で数分待たされる。**時間切れは「新モデル無し」ではない**ので
# `skipped` として返し、未監視と同じ扱いで日報に出す。
FETCH_BUDGET = 120

# 各社の公式料金ページ（モデルIDが必ず載る場所）。UAを付けないと弾くサイトがある。
# (名前, [URL候補…], 抽出パターン)。2026-11-21: 1本だけだと、その日の 403/5xx で
# **丸ごと「不明」**になる（実機で deepseek が HTTPError になった）。候補を複数持ち、
# 失敗したら次を試す。料金ページが落ちていてもチェンジログでIDは拾える。
#
# 2026-12-01: **4社だけ見て「漏れ 0件」と書いていた**。サイトは12社ぶんの料金表を
# 持っているのに、見張りは openai / anthropic / google / deepseek しか見ておらず、
# 日報には「台帳に無いモデルIDは 0件」とだけ出ていた（＝全社確認済みに見える偽の緑）。
# Qwen4-Max の API 単価（入力$1.50/出力$4.50）が 2026-11-15 から出ていることに
# 気づいたのは、見張りではなく okamo の指摘だった（11-19）。
# だから **サイトが扱っている社は全部 watch する**。URLが無い社は
# UNWATCHED_PROVIDERS で「見ていない」と明示する（0件と書かせない）。
SOURCES = (
    ("openai",
     ["https://developers.openai.com/ja-JP/api/docs/pricing",
      "https://developers.openai.com/api/docs/pricing"],
     r"(?<![a-z0-9/._-])gpt-[0-9][a-z0-9.\-]*"),
    ("anthropic",
     ["https://platform.claude.com/docs/en/about-claude/pricing",
      "https://docs.anthropic.com/en/docs/about-claude/pricing"],
     r"(?<![a-z0-9/._-])claude-(?:opus|sonnet|haiku|fable|mythos)-[0-9][a-z0-9.\-]*"),
    # 2026-12-11: `gemini-[0-9]` は**数字で始まる系列しか見ていなかった**。
    # `gemini-nano-banana-3`（2026-12-08 GA）は料金ページに載っていたのに一度も
    # 抽出されず、12-10 の日報は「台帳に無いモデルIDは 0件」と書いた（偽の緑）。
    # 系列名が数字で始まらないモデルは今後も出るので、先頭を `[a-z0-9]` にする。
    # ノイズ（`gemini-api-docs-mcp.dev` 等）は `_looks_like_model` が落とす。
    ("google",
     ["https://ai.google.dev/gemini-api/docs/pricing",
      "https://ai.google.dev/gemini-api/docs/changelog"],
     r"(?<![a-z0-9/._-])gemini-[a-z0-9][a-z0-9.\-]*"),
    ("deepseek",
     ["https://api-docs.deepseek.com/quick_start/pricing/",
      "https://api-docs.deepseek.com/quick_start/pricing",
      "https://api-docs.deepseek.com/updates/"],
     r"(?<![a-z0-9/._-])deepseek-[a-z0-9][a-z0-9.\-]*"),
    # 2026-12-01 追加。Alibaba Cloud Model Studio（QwenCloud）は**素のHTTPで取れる**
    # （526KB。JSレンダリング不要）。`qwen4-max` も `qwen3.8-max` も載っている。
    ("alibaba",
     ["https://www.alibabacloud.com/help/en/model-studio/model-pricing"],
     r"(?<![a-z0-9/._-])qwen-?[0-9][a-z0-9.\-]*"),
    # xAI: `docs.x.ai/docs/models` は308で返るので pricing を先に置く。
    ("xai",
     ["https://docs.x.ai/developers/pricing",
      "https://docs.x.ai/docs/pricing"],
     r"(?<![a-z0-9/._-])grok-[0-9][a-z0-9.\-]*"),
    ("zai",
     ["https://docs.z.ai/guides/overview/pricing"],
     r"(?<![a-z0-9/._-])glm-[0-9][a-z0-9.\-]*"),
    ("moonshot",
     ["https://platform.kimi.ai/docs/pricing/chat"],
     r"(?<![a-z0-9/._-])kimi-[a-z0-9][a-z0-9.\-]*"),
    ("xiaomi",
     ["https://mimo.xiaomi.com/mimo-v2-6",
      "https://mimo.xiaomi.com/"],
     r"(?<![a-z0-9/._-])mimo-[a-z0-9][a-z0-9.\-]*"),
)

# 2026-12-17: Gemini の新モデルは**料金ページより先にブログで発表される**ことがある。
# `Gemini Titanium`（2026-12-16 発表）は Fairwind Beacon の限定提供で
# ai.google.dev の料金ページには載らず、料金ページだけを見ていると「0件」のまま
# 見えなかった。ブログの RSS も見て、タイトルの「Gemini <名称>」とリンクの
# スラッグからモデルIDを拾う（ブログ由来だけは版番号の無い名前も認める）。
# (プロバイダ名, [URL], 抽出方法) — 結果はプロバイダ別集計に合算する。
BLOG_SOURCES = (
    ("google",
     ["https://blog.google/innovation-and-ai/models-and-research/gemini-models/rss/"],
     "blog"),
)

# サイトが扱っているのに**機械で見張っていない**社（2026-12-01 時点の実測）。
# `meta`（dev.meta.ai/pricing は404）・`minimax`（料金ページのIDが `M3.52` のような
# 版番号まみれで誤検出する）・`stepfun`（docs の pricing が404）。
# ここに載っている社は「0件」ではなく「不明」と書かせる。
UNWATCHED_PROVIDERS = ("meta", "minimax", "stepfun")

# 料金ページの付随語（モデルIDではない）。ノイズを落とす。
NOISE_TAIL = ("-models", "-pricing", "-docs", "-api", "-plan", "-tiers")

# モデルIDの「区切りの語」にはならない英単語（2026-12-01 追加）。
# xAI の料金ページの見出しアンカーが
#   `grok-47-fast-pricing-cursor-and-grok-build-only`
# という**URLスラッグ**で、初回スキャンの翌ランに「新モデル1件」として日報に出た。
# IDは `系列-版-変種`（reasoning / non-reasoning / beta / 0309 など）なので、
# 一般語が混ざっていたらIDではない。
NOISE_SEGMENTS = frozenset((
    "pricing", "price", "prices", "cursor", "build", "only", "and", "the", "with",
    "for", "from", "guide", "guides", "docs", "documentation", "model", "models",
    "here", "click", "learn", "more", "read", "see", "use", "using",
))


def _norm(mid: str) -> str:
    """`gpt-6.2-astra` と台帳の `gpt-6-2-astra` を同じキーにする。"""
    return re.sub(r"[^a-z0-9]+", "-", mid.lower()).strip("-")


# 系統（同じ系列）と版番号を取り出す。
#   gpt-6.2-astra        -> ("gpt", (6, 2))
#   claude-opus-5-5      -> ("claude-opus", (5, 5))
#   gemini-3.1-flash-lite-> ("gemini", (3, 1))
#   deepseek-v4.1-flash  -> ("deepseek", (4, 1))
_FAMILY = (
    (re.compile(r"(?<![a-z0-9/._-])gpt-(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "gpt"),
    (re.compile(r"(?<![a-z0-9/._-])gemini-(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "gemini"),
    (re.compile(r"(?<![a-z0-9/._-])claude-(opus|sonnet|haiku|fable|mythos)-(\d+)(?:[.-](\d+))?(?:[.-]|$)"),
     "claude-%s"),
    (re.compile(r"(?<![a-z0-9/._-])deepseek-v(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "deepseek"),
    (re.compile(r"(?<![a-z0-9/._-])qwen-?(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "qwen"),
    (re.compile(r"(?<![a-z0-9/._-])glm-(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "glm"),
    (re.compile(r"(?<![a-z0-9/._-])kimi-k(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "kimi"),
    (re.compile(r"(?<![a-z0-9/._-])mimo-v(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "mimo"),
    # xAI は `grok-4.20`（＝4.2系・0309=3月9日のサフィックス付き）と `grok-4.7` が
    # **同じ料金ページに併存する**。素直に数値比較すると 4.20 > 4.7 になり、
    # 旧モデルを毎回「新モデル」として積んでしまう。生ID（ドット付き）で来たときは
    # 小数第1位までで切る。正規化後（`grok-4-7`）は次の汎用パターンで拾う。
    (re.compile(r"(?<![a-z0-9/._-])grok-(\d+)\.(\d)"), "grok"),
    (re.compile(r"(?<![a-z0-9/._-])grok-(\d+)(?:[.-](\d+))?(?:[.-]|$)"), "grok"),
)


def _family_version(mid: str):
    """(系統, 版タプル) を返す。系列が分からないIDは None（判定しない）。"""
    low = mid.lower()
    for pat, fam in _FAMILY:
        m = pat.match(low)
        if not m:
            continue
        if "%s" in fam:          # claude-<line>-<major>[-<minor>]
            ver = tuple(int(g) for g in (m.group(2), m.group(3)) if g)
            return fam % m.group(1), ver
        ver = tuple(int(g) for g in m.groups() if g)
        return fam, ver
    return None


def _generic_family(mid: str):
    """`_FAMILY` が知らない系列を汎用的に読む（2026-12-11 追加）。

    なぜ:
        2026-12-08 に GA した `gemini-nano-banana-3` は料金ページに載っていたのに、
        `_FAMILY` の `gemini-(\\d+)` に一致せず `_family_version` が None を返し、
        呼び出し側の `continue` で**黙って捨てられていた**。12-10 の日報は
        「台帳に無いモデルIDは 0件」＝偽の緑。系列名が数字で始まらないモデルは
        この先も出る（`gemini-omni-*` 等）ので、`系列-版` を汎用に切り出す。

    `gemini-nano-banana-3`   -> ("gemini-nano-banana", (3,))
    `gemini-nano-banana-2-1` -> ("gemini-nano-banana", (2, 1))
    `gemini-omni-1-2-flash`  -> ("gemini-omni", (1, 2))
    `gemini-embedding-001`   -> ("gemini-embedding", (1,))
    """
    toks = re.split(r"[.\-]", mid.lower())
    for i, tok in enumerate(toks):
        if i > 0 and re.fullmatch(r"v?\d+", tok):
            series = "-".join(toks[:i])
            ver = tuple(int(t) for t in toks[i:] if re.fullmatch(r"\d+", t))
            if series and ver:
                return series, ver
            return None
    return None


def _max_versions(known_ids) -> dict:
    out: dict = {}
    for mid in known_ids:
        fv = _family_version(mid) or _generic_family(mid)
        if not fv:
            continue
        fam, ver = fv
        if ver > out.get(fam, ()):
            out[fam] = ver
    return out


_BLOG_ITEM_RE = re.compile(r"<item>(.*?)</item>", re.S | re.I)
_BLOG_TITLE_RE = re.compile(
    r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", re.S | re.I)
_BLOG_LINK_RE = re.compile(
    r"<link>(?:<!\[CDATA\[)?\s*([^<\s]+)", re.S | re.I)
_BLOG_TITLE_GEMINI_RE = re.compile(
    r"\bGemini\s+((?:\d+(?:\.\d+)?|[A-Z][A-Za-z0-9]*)"
    r"(?:\s+(?:[A-Z][A-Za-z0-9]*|\d+(?:\.\d+)?))*)")
_BLOG_SLUG_RE = re.compile(
    r"/(?:gemini-models|google-labs)/([a-z0-9][a-z0-9.\-]*)", re.I)
_BLOG_SLUG_PREFIXES = ("gemini-", "nano-banana-", "omni-")


def _extract_blog_model_ids(body: str) -> set[str]:
    """Gemini 公式ブログの RSS からモデルIDを拾う（2026-12-17 追加）。

    - タイトルの `Gemini Titanium` → `gemini-titanium`、`Gemini Live 1` →
      `gemini-live-1`、`Gemini Decision 2` → `gemini-decision-2`
    - スラッグは版番号を含むものだけ採用（`gemini-transcribe-1`・
      `nano-banana-3` → `gemini-nano-banana-3`）。
      `gemini-titanium-frontier-cyber-defense` のような説明的なスラッグは
      採用せず、タイトル側の名前を使う（`google-flow-nano-banana-3` も捨てる）。
    """
    out: set[str] = set()
    for item in _BLOG_ITEM_RE.findall(body or ""):
        tm = _BLOG_TITLE_RE.search(item)
        lm = _BLOG_LINK_RE.search(item)
        title = html_lib.unescape(tm.group(1)).strip() if tm else ""
        for m in _BLOG_TITLE_GEMINI_RE.finditer(title):
            cap = m.group(1)
            if re.fullmatch(r"\d+(?:\.\d+)?", cap.strip()):
                continue                      # 「Gemini 4 models」のようなバージョン言及
            name = re.sub(r"[^a-z0-9]+", "-", cap.lower()).strip("-")
            if name:
                out.add("gemini-" + name)
        if lm:
            sm = _BLOG_SLUG_RE.search(lm.group(1))
            if sm:
                slug = sm.group(1).lower().rstrip("-")
                # 説明的なスラッグをIDにしない（末尾が版番号のものだけ）。
                # 例: `nano-banana-3` / `gemini-transcribe-1` は採用、
                # `gemini-4-builders-projects` は捨てる。
                if (re.search(r"-\d+(?:\.\d+)?$", slug)
                        and slug.startswith(_BLOG_SLUG_PREFIXES)):
                    if not slug.startswith("gemini-"):
                        slug = "gemini-" + slug
                    out.add(slug)
    return out


def _looks_like_model(mid: str, allow_versionless: bool = False) -> bool:
    low = mid.lower()
    # 版番号が無いものはモデルではない。ただしブログ由来の名前
    # （`gemini-titanium` 等）だけは許可する（2026-12-17）。
    if not allow_versionless and not re.search(r"\d", low):
        return False
    # `gemini-31-pro-preview-customtools` のような**URLスラッグ**を落とす
    # （実際の版は `6.2` / `3.1` のように区切りが入る。`31` のような2桁ベタ書きは無い）
    if re.match(r"^(?:gpt|gemini)-\d{2,}(?:-|$)", low):
        return False
    if any(low.endswith(t) for t in NOISE_TAIL):
        return False
    # 一般語のセグメントが混ざっていたらURLの断片（2026-12-01: xAI の見出しアンカー）
    if any(seg in NOISE_SEGMENTS for seg in low.split("-")):
        return False
    if "preview-" in low and re.search(r"-\d{4}$", low):
        return False                        # `...-preview-12-2025` = 日付サフィックス
    return 4 <= len(low) <= 48


def _fetch(url: str, retries: int = 1) -> str:
    """1URLを取得する。一時的な失敗（5xx・切断）は1回だけやり直す。"""
    last = None
    for _ in range(retries + 1):
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (akira-release-watch)"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code < 500:
                raise
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def _fetch_any(urls: list[str]) -> tuple[str, str]:
    """候補URLを順に試し、(URL, 本文) を返す。全部だめなら最後の例外を投げる。"""
    last = None
    for u in urls:
        try:
            return u, _fetch(u)
        except Exception as e:  # noqa: BLE001
            last = e
    raise last if last else RuntimeError("no url")


def _load_state() -> dict:
    try:
        with open(WATCH_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return {}


def _save_state(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(WATCH_PATH), exist_ok=True)
        with open(WATCH_PATH, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
    except Exception:  # noqa: BLE001
        pass


def scan(ledger_models: dict, today: str | None = None) -> dict:
    """公式ページを取得し、台帳に無いモデルIDを返す（コードから呼べる関数）。

    Args:
        ledger_models: facts.json の `models`（{id: record}）
        today: YYYY-MM-DD（省略時は JST の今日）
    """
    today = today or datetime.now(JST).date().isoformat()
    known = {_norm(k) for k in (ledger_models or {})}
    for rec in (ledger_models or {}).values():
        for nm in ((rec or {}).get("names") or {}).values():
            if nm:
                known.add(_norm(str(nm)))
    state = _load_state()
    seen_all: set[str] = set()
    ok_sources, failed, skipped = [], [], []
    per_source: dict = {}
    used_url = {}
    # 正規化ID → 生ID。`grok-4.20`（4.2系）と `grok-4.7` を区別するには
    # 小数点が要る（`_norm` はドットを `-` に潰すため、正規化後では 4-20 と 4-7 になる）。
    raw_by_norm: dict[str, str] = {}
    started = time.monotonic()
    for name, urls, pattern in SOURCES:
        if time.monotonic() - started > FETCH_BUDGET:
            skipped.append(name)
            continue
        try:
            url, html = _fetch_any(urls)
        except Exception as e:  # noqa: BLE001
            # 失敗は「クラス名＋HTTPコード」まで残す（原因が分からないと直せない）
            code = getattr(e, "code", "")
            failed.append("%s（%s%s）" % (name, type(e).__name__,
                                         " %s" % code if code else ""))
            continue
        used_url[name] = url
        ids = set()
        for raw in re.findall(pattern, html, re.I):
            low = raw.lower().rstrip(".-")
            if _looks_like_model(low):
                ids.add(_norm(low))
                raw_by_norm.setdefault(_norm(low), low)
        ok_sources.append(name)
        per_source[name] = sorted(ids)
        seen_all |= ids

    # ブログ RSS の追加取得（2026-12-17）。結果は同じプロバイダの集計に合算する。
    versionless_blog_ids: set[str] = set()
    for name, urls, kind in BLOG_SOURCES:
        if time.monotonic() - started > FETCH_BUDGET:
            skipped.append(name + "_blog")
            continue
        try:
            url, body = _fetch_any(urls)
        except Exception as e:  # noqa: BLE001
            code = getattr(e, "code", "")
            failed.append("%s(blog)（%s%s）" % (
                name, type(e).__name__, " %s" % code if code else ""))
            continue
        used_url[name + "_blog"] = url
        b_ids = set()
        for raw in _extract_blog_model_ids(body):
            low = raw.lower().rstrip(".-")
            if not _looks_like_model(low, allow_versionless=True):
                continue
            n = _norm(low)
            b_ids.add(n)
            raw_by_norm.setdefault(n, low)
            if not re.search(r"\d", low):
                versionless_blog_ids.add(n)
        per_source[name] = sorted(set(per_source.get(name) or []) | b_ids)
        seen_all |= b_ids

    unknown = sorted(seen_all - known)

    # 「台帳の最大版より新しい」ものを優先する（過去の旧モデルで埋もれさせない）。
    # 11-21 の最初の実装は旧モデル12件で埋まり、**GPT-6.2 が候補から漏れた**。
    # ・strong = 系統の最大版より新しい（何があっても出す）
    # ・weak   = 同じ版の別バリアント。**前回のスキャン以降に現れたものだけ**出す
    #            （初回に旧モデルが全部並ぶのを防ぐ）
    prev_seen = {_norm(x) for x in (state.get("seen") or [])}
    # 2026-12-01: 見張りを5社増やした。**初回スキャンの社は「基準を取るだけ」**にする。
    # そうしないと、その社のページに載っている旧モデル（qwen3.5 系など数十件）が
    # いっせいに「新規」扱いになり、ミッションの候補枠（MAX_PENDING）を埋めて
    # 本物の新モデルを押し出す（2026-11-21 に旧モデル12件で GPT-6.2 が埋もれた型）。
    prev_src = state.get("models_by_source") or {}
    baseline_sources = [n for n in ok_sources if n not in prev_src]
    baseline_ids: set[str] = set()
    for n in baseline_sources:
        baseline_ids |= set(per_source.get(n) or [])
    fresh_ids = {m for m in unknown if _norm(m) not in prev_seen} - baseline_ids
    max_ver = _max_versions(known)
    strong, weak, unclassified = [], [], []
    direct: list[str] = []   # ブログ発表の版番号なし新モデル（最優先）
    for mid in unknown:
        if _norm(mid) in baseline_ids:
            continue
        if _norm(mid) in versionless_blog_ids and _norm(mid) not in known:
            direct.append(mid)
            continue
        raw = raw_by_norm.get(_norm(mid), mid)
        fv = _family_version(raw)
        generic = fv is None
        if generic:
            fv = _generic_family(raw)
        if not fv:
            unclassified.append(mid)
            continue
        fam, ver = fv
        top = max_ver.get(fam)
        if top is None:
            # 台帳に同じ系列が1件も無い。既知系列なら従来どおり strong に出すが、
            # 汎用判定でしか系列が分からないIDは**サイトの対象外かもしれない**
            # （embedding / robotics 等）。候補枠を埋めさせず、別枠で見せる。
            if generic:
                unclassified.append(mid)
                continue
            strong.append((ver, mid))
        elif ver > top:
            strong.append((ver, mid))
        elif ver == top and _norm(mid) in fresh_ids:
            weak.append((ver, mid))
    strong.sort(reverse=True)
    weak.sort(reverse=True)
    direct.sort()
    candidates = direct + [m for _, m in strong] + [m for _, m in weak]
    # `gpt-6-2` のように**版番号だけ**のIDは、同系統の具体的な候補があれば落とす
    # （`gpt-6-2-astra` は残す。`gpt-6-2-astra-law` に食われないように接頭辞比較はしない）
    def _bare_version(mid: str) -> bool:
        return bool(re.fullmatch(r"(?:gpt|gemini|deepseek)-?\d+(?:-\d+)?", _norm(mid)))

    candidates = [m for m in candidates
                  if not (_bare_version(m) and any(o != m and _norm(o).startswith(_norm(m) + "-")
                                                  for o in candidates))]

    # pending は毎回計算し直す（日をまたいで古い候補を抱えない）。
    # ・strong（台帳の最大版より新しい）は台帳に入れるまで何度でも出る
    # ・weak（同じ版の別バリアント）は初出の1回だけ出る
    pending = []
    for mid in candidates:
        n = _norm(mid)
        if n not in known and n not in pending:
            pending.append(mid)
    pending = pending[:MAX_PENDING]

    # 未分類（台帳に同じ系列が無い）は回数を数えて**最大3回**まで出す。
    # 1回だけだとその日のAkiraが見落としたら消える。ずっと出すとノイズになる。
    prev_unc = state.get("unclassified_seen") or {}
    unc_today: dict = {}
    for mid in unclassified:
        n = _norm(mid)
        prev = prev_unc.get(n) or {}
        unc_today[n] = {"id": mid,
                        "first": prev.get("first") or today,
                        "count": int(prev.get("count") or 0) + 1}
    shown_unclassified = [m for m in unclassified
                          if unc_today[_norm(m)]["count"] <= UNCLASSIFIED_REPEATS
                          ][:MAX_UNCLASSIFIED]
    unc_state = dict(prev_unc)
    unc_state.update(unc_today)
    # 古い未分類IDを無限に抱えない（直近200件だけ残す）
    if len(unc_state) > 200:
        keep = sorted(unc_state.items(),
                      key=lambda kv: kv[1].get("first") or "")[-200:]
        unc_state = dict(keep)

    state.update({
        "updated": today,
        "ok_sources": ok_sources,
        "used_urls": used_url,
        "failed_sources": failed,
        "skipped_sources": skipped,
        "baseline_sources": baseline_sources,
        "pending": pending,
        "unclassified_seen": unc_state,
        "seen": sorted(seen_all),
        "seen_count": len(seen_all),
        "models_by_source": {k: v[:40] for k, v in per_source.items()},
        "history": (state.get("history") or [])[-29:] + [
            {"date": today, "ok": ok_sources, "failed": len(failed),
             "unknown": len(unknown), "pending": len(pending)}],
    })
    _save_state(state)
    return {
        "date": today,
        "status": "ok" if not (failed or skipped) else ("partial" if ok_sources else "failed"),
        "ok_sources": ok_sources,
        "used_urls": used_url,
        "failed_sources": failed,
        "skipped_sources": skipped,
        "baseline_sources": baseline_sources,
        "unwatched_providers": [p for p in UNWATCHED_PROVIDERS],
        "unknown_in_ledger": pending,
        "unclassified_ids": shown_unclassified,
        "new_this_scan": unknown,
        "checked": len(seen_all),
    }


def mission_line(result: dict) -> str:
    """ミッションに差し込む1〜5行（失敗も**見ていない社**も必ず書く）。"""
    lines = []
    pending = result.get("unknown_in_ledger") or []
    unclassified = result.get("unclassified_ids") or []
    status = result.get("status")
    watched = result.get("ok_sources") or []
    total = len(watched) + len(result.get("failed_sources") or []) + \
        len(result.get("skipped_sources") or []) + len(UNWATCHED_PROVIDERS)
    if status == "failed":
        lines.append("## 公式ソースの見張り: **取得できず（新モデルが無い、ではない）** — "
                     + ", ".join(result.get("failed_sources") or [])
                     + "。この項目は「不明」として日報に書く。")
        return "\n".join(lines)
    if pending:
        lines.append("## 公式ソースの見張り: 台帳に無いモデルIDが **%d件**（公式ページに載っている）"
                     % len(pending))
        lines.append("- 候補: " + ", ".join("`%s`" % p for p in pending[:MAX_PENDING]))
        lines.append("- **これを最優先で調べる**（公式発表の日付・単価・提供段階）。"
                     "台帳・料金比較・計算機・年表に入れる。年表は**新事実だけ**を新しい日付で足し、"
                     "既にある古い出来事を作り直さない。")
        if unclassified:
            lines.append("- **系列を判定できないIDも %d件ある**（候補とは別枠）: %s。"
                         "新しい命名の系列か、サイトの対象外か（embedding 等）を確認する。"
                         % (len(unclassified),
                            ", ".join("`%s`" % u for u in unclassified)))
    elif unclassified:
        # 2026-12-11: 系列名が数字で始まらないモデル（`gemini-nano-banana-3`）を
        # `continue` で捨てていた頃、ここが「0件」と出て偽の緑になっていた。
        lines.append("## 公式ソースの見張り: 既知系列の新モデルは **0件**。ただし"
                     "**系列を判定できないIDが %d件**ある（下記）"
                     % len(unclassified))
        lines.append("- 未分類: " + ", ".join("`%s`" % u for u in unclassified))
        lines.append("- 新しい命名の系列か、サイトの対象外か（embedding 等）を**必ず確認**する。"
                     "対象外なら何もしなくてよい（この行は最大3回で消える）。")
    else:
        # 2026-12-01: ここが「台帳に無いモデルIDは 0件（確認: openai, anthropic, google,
        # deepseek）」とだけ出ていたため、**4社しか見ていないのに全社確認済みに読めた**。
        # 見張っていない社を同じ行に必ず出す。0件は「見た範囲で0件」でしかない。
        lines.append("## 公式ソースの見張り: 台帳に無いモデルIDは 0件"
                     "（**見た範囲で0件**。見張り %d/%d社: %s / 見えたID %d件）"
                     % (len(watched), total,
                        ", ".join(watched) or "-",
                        result.get("checked") or 0))
    blind = list(UNWATCHED_PROVIDERS) + list(result.get("skipped_sources") or [])
    if blind:
        lines.append("- **見張っていない社（=「0件」ではない。不明）**: " + ", ".join(blind)
                     + "。日報には「%s は機械監視の対象外」と1行書く。" % ", ".join(blind))
    if result.get("failed_sources"):
        lines.append("- **取得できなかったソース**: " + ", ".join(result["failed_sources"])
                     + " → そこは「不明」。日報に1行書く。")
    if result.get("baseline_sources"):
        lines.append("- 初回スキャンのため**基準の記録だけ**した社: "
                     + ", ".join(result["baseline_sources"])
                     + "（新モデルの候補には出さない。次回から差分で拾う）。")
    return "\n".join(lines)


@tool
def watch_official_releases() -> dict:
    """各社の公式料金ページを取得し、**台帳に無いモデルID**を返す。

    新モデルの見落としを防ぐための入口。実行の最初に1回だけ呼ぶ。
    返り値の `unknown_in_ledger` が候補、`failed_sources` は「不明」であって
    「新モデル無し」ではない点に注意。LLMの判断ではなくHTTP取得なので費用は0。
    """
    facts_path = os.path.join(WORKSPACE, "data", "facts.json")
    try:
        with open(facts_path, encoding="utf-8") as fh:
            models = (json.load(fh) or {}).get("models") or {}
    except Exception:  # noqa: BLE001
        models = {}
    r = scan(models)
    r["hint"] = ("unknown_in_ledger が空でも failed_sources があれば『不明』。"
                 "候補が出たら公式発表の日付・単価を1次情報で確認して台帳に入れる。")
    return r


TOOL = watch_official_releases
