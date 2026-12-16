"""2026-12-17 の回帰テスト — 314ツール目の RecursionError と、未公開ページへの
自動公開（リンク切れの sitemap / ページ）。

きっかけ（2026-12-17 の自動ラン）:
    Claudeエンジニア（DeepSeek節約モード）が新ページ `/december-2026-pricing/`
    を作成中、ツール316回目で

        RecursionError: maximum recursion depth exceeded
        EventLoopException（約249.6円）

    で落ちた。ハーネスは「例外なら1回再依頼」するので同じ依頼を再送し、
    314ツール目（約209.3円）で同じ例外。約459円と30分を無駄にしたうえ、
    ページは未公開のまま。さらに後処理の `sync_ledger_derived_pages` が
    「描画物の公開漏れ」として `sitemap.xml`・`/pricing/`・`/timeline/`
    （新ページへのリンク入り）だけを先に公開し、**公開サイトに存在しない
    ページへのリンクと sitemap の 404 URL** を作った。

真因:
    ① strands のイベントループはツール1回ごとに async generator を再帰する
       （event_loop_cycle → _handle_tool_execution → recurse_event_loop →
       event_loop_cycle）。1ツール ≈ 3〜4 フレームなので既定の
       recursionlimit=1000 では約314ツールで RecursionError に達する。
    ② RecursionError は決定的（同じ手順なら同じ深さで落ちる）のに
       1回だけ再依頼していた。
    ③ 描画物の自動公開は「S3 と中身が違うか」しか見ておらず、参照先の
       ページが公開済みかを確かめていなかった。

このテストが見るもの:
    ① recursionlimit が引き上げられている
    ② EventLoopException に包まれた RecursionError を再帰由来と判定し、
       再依頼対象から外す
    ③ 委任呼び出しに limits（ターン上限）を渡す／非対応のモックでも壊れない
    ④ 未公開ページを参照する HTML は自動公開から外される
    ⑤ 同じアップロード内に参照先があれば通す
    ⑥ S3 に参照先が既にあれば通す
    ⑦ sitemap.xml の 404 URL も同様に止める
    ⑧ `sync_ledger_derived_pages` が blocked を返し、アップロードしない

ネットワーク・AWS・LLM は使わない（一時ディレクトリとスタブで完結）。
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


import main  # noqa: E402
import tools as A  # noqa: E402


class _FakeS3:
    """head_object だけ模す。etag が None なら 404 相当。"""

    def __init__(self, etags, list_keys=None):
        self.etags = dict(etags)
        self.list_keys = list_keys

    def head_object(self, Bucket, Key):
        if Key in self.etags and self.etags[Key] is not None:
            return {"ETag": '"%s"' % self.etags[Key]}
        raise RuntimeError("404")

    # list_objects_v2 を使わせたいときだけ paginator を生やす
    def get_paginator(self, name):
        if self.list_keys is None:
            raise RuntimeError("no paginator")
        keys = list(self.list_keys)

        class _Page:
            def __init__(self, ks):
                self._ks = ks

            def paginate(self, Bucket):
                yield {"Contents": [{"Key": k} for k in self._ks]}

        return _Page(keys)


def _mk_site(tmp, files):
    out = {}
    for rel, body in files.items():
        p = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body)
        out[rel] = hashlib.md5(body.encode("utf-8")).hexdigest()
    return out


print("[1] 再帰上限と再依頼の判定")
check("recursionlimit が 10000 以上に引き上げられている",
      sys.getrecursionlimit() >= 10000, str(sys.getrecursionlimit()))
check("委任のターン上限が正の整数", isinstance(main._DELEGATION_MAX_TURNS, int)
      and main._DELEGATION_MAX_TURNS > 0, str(main._DELEGATION_MAX_TURNS))


class _FakeEventLoopException(Exception):
    pass


try:
    try:
        raise RecursionError("maximum recursion depth exceeded")
    except RecursionError as _re:
        raise _FakeEventLoopException(str(_re)) from _re
except _FakeEventLoopException as _wrapped:
    check("EventLoopException に包まれた RecursionError を再帰由来と判定",
          main._is_recursion_error(_wrapped) is True)
    check("再帰由来は再依頼しない", main._should_retry_delegation(_wrapped) is False)

plain = ValueError("expected value at line 1 column 13")
check("通常の例外は再帰由来とみなさない", main._is_recursion_error(plain) is False)
check("通常の例外は再依頼してよい", main._should_retry_delegation(plain) is True)


print("[2] 委任呼び出しの limits 渡し")
seen = {}


class _AgentWithLimits:
    def __call__(self, prompt, limits=None, **kw):
        seen["prompt"] = prompt
        seen["limits"] = limits
        return "ok"


class _AgentNoLimits:
    def __call__(self, prompt):
        seen["plain"] = prompt
        return "ok"


r1 = main._invoke_agent(_AgentWithLimits(), "hello", limits={"turns": 350})
check("limits を受け取れる Agent には渡す",
      r1 == "ok" and seen.get("limits") == {"turns": 350}, str(seen))
r2 = main._invoke_agent(_AgentNoLimits(), "hello2", limits={"turns": 350})
check("limits を受け取れないモックでも壊れない",
      r2 == "ok" and seen.get("plain") == "hello2", str(seen))


print("[3] URL→S3キー変換")
check("/pricing/ → pricing/index.html",
      A._site_key_for_url("/pricing/") == "pricing/index.html")
check("/en/timeline/ → en/timeline/index.html",
      A._site_key_for_url("/en/timeline/") == "en/timeline/index.html")
check("/assets/style.css → assets/style.css",
      A._site_key_for_url("/assets/style.css") == "assets/style.css")
check("絶対URLもサイト内なら変換",
      A._site_key_for_url("https://llm.okamomedia.tokyo/december-2026-pricing/")
      == "december-2026-pricing/index.html")
check("外部URLは対象外",
      A._site_key_for_url("https://example.com/pricing/") is None)
check("アンカーは対象外", A._site_key_for_url("#top") is None)


print("[4] 未公開ページを参照する描画物は自動公開しない")
tmp_site = tempfile.mkdtemp()
_old_ws = A.WORKSPACE_LOCAL_DIR
ws = tempfile.mkdtemp()
os.makedirs(os.path.join(ws, "data"), exist_ok=True)
with open(os.path.join(ws, "data", "facts.json"), "w", encoding="utf-8") as fh:
    json.dump({"features": {}}, fh)
A.WORKSPACE_LOCAL_DIR = ws
try:
    md5s = _mk_site(tmp_site, {
        "timeline/index.html":
            "<p>ok</p><a href=\"/december-2026-pricing/\">new</a>",
        "december-2026-pricing/index.html": "<h1>new page</h1>",
        "pricing/index.html": "<p><a href=\"/timeline/\">tl</a></p>",
        "sitemap.xml":
            "<urlset><url><loc>https://llm.okamomedia.tokyo/december-2026-pricing/</loc>"
            "</url><url><loc>https://llm.okamomedia.tokyo/timeline/</loc></url></urlset>",
    })
    # S3: timeline は未公開（古い）、pricing は同一、sitemap は未公開、
    # 新ページは S3 に無い
    s3 = _FakeS3({"timeline/index.html": "0" * 32,
                  "pricing/index.html": md5s["pricing/index.html"],
                  "sitemap.xml": "0" * 32},
                 list_keys=["timeline/index.html", "pricing/index.html",
                            "sitemap.xml", "index.html"])
    files, added = A._add_unpublished_derived([], tmp_site, [], s3)
    check("未公開ページを参照する timeline は追加されない",
          "timeline/index.html" not in added, str(added))
    blocked_rels = {b["rel"]: b["missing"] for b in A._LAST_DERIVED_BLOCKED}
    check("見送り理由に未公開ページが入る",
          "timeline/index.html" in blocked_rels and
          "december-2026-pricing/index.html" in blocked_rels["timeline/index.html"],
          str(blocked_rels))
    check("404 になる sitemap も追加されない",
          "sitemap.xml" not in added, str(added))
    check("未公開ページへの参照が無い pricing は止めない（S3と同一なので追加なし）",
          "pricing/index.html" not in added, str(added))

    # ④ 同じアップロードバッチに参照先ページが入っていれば通す
    s3b = _FakeS3({"timeline/index.html": "0" * 32,
                   "sitemap.xml": "0" * 32},
                  list_keys=["timeline/index.html", "sitemap.xml", "index.html"])
    files2, added2 = A._add_unpublished_derived(
        [os.path.join(tmp_site, "december-2026-pricing/index.html")],
        tmp_site, [], s3b)
    check("同時アップロードに参照先があれば timeline/sitemap を通す",
          "timeline/index.html" in added2 and "sitemap.xml" in added2,
          str(added2))

    # ⑤ S3 に参照先が既にあれば通す
    s3c = _FakeS3({
        "timeline/index.html": "0" * 32,
        "sitemap.xml": "0" * 32,
        "december-2026-pricing/index.html": "1" * 32,
    }, list_keys=["timeline/index.html", "sitemap.xml",
                  "december-2026-pricing/index.html", "index.html"])
    files3, added3 = A._add_unpublished_derived([], tmp_site, [], s3c)
    check("参照先が S3 に既にあれば timeline/sitemap を通す",
          "timeline/index.html" in added3 and "sitemap.xml" in added3,
          str(added3))

    # ⑥ 後処理 sync_ledger_derived_pages は blocked を返してアップロードしない
    class _Uploader(_FakeS3):
        def __init__(self):
            super().__init__({})
            self.uploaded = []

        def upload_file(self, f, bucket, key, ExtraArgs=None):
            self.uploaded.append(key)

    up = _Uploader()
    _old_client, _old_render = A.boto3.client, A._render_site_from_ledger
    _old_add, _old_site = A._add_unpublished_derived, A.SITE_LOCAL_DIR
    _old_inv = A._invalidation_paths
    try:
        A.SITE_LOCAL_DIR = tmp_site
        A.boto3.client = lambda *a, **k: up
        A._render_site_from_ledger = lambda base: []
        # pick up は _ledger_derived_rels の既定 + rendered。
        # ここでは timeline/sitemap が拾われるように、実際の _add を使う
        A._add_unpublished_derived = _old_add
        A._invalidation_paths = []
        # timeline と sitemap が「描画で変わった」ことにする
        A._render_site_from_ledger = lambda base: [
            "timeline/index.html", "sitemap.xml"]
        res = A.sync_ledger_derived_pages()
        check("後処理は blocked を返す",
              res.get("status") == "blocked" and len(res.get("blocked") or []) >= 1,
              str(res))
        check("後処理は未公開参照のファイルをアップロードしない",
              "timeline/index.html" not in up.uploaded, str(up.uploaded))
    finally:
        A.boto3.client, A._render_site_from_ledger = _old_client, _old_render
        A._add_unpublished_derived, A.SITE_LOCAL_DIR = _old_add, _old_site
        A._invalidation_paths = _old_inv
finally:
    A.WORKSPACE_LOCAL_DIR = _old_ws


print("[5] Gemini 公式ブログ（RSS）から新モデルを拾う（Titanium 等）")
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location(
    "watch_releases_t1217", os.path.join(ROOT, "tools", "watch_releases.py"))
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)

SAMPLE_RSS = """<rss><channel>
<item><title>Advancing frontier cyber defense with Gemini Titanium</title>
<link>https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-titanium-frontier-cyber-defense</link></item>
<item><title>Pushing the frontier of natural conversations with Gemini Live 1 and Gemini Live Duplex 1</title>
<link>https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-live-duplex-1/</link></item>
<item><title>Gemini Decision 2: A frontier decision model</title>
<link>https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-decision-2/</link></item>
<item><title>Nano Banana 3 brings precise creative control to your images</title>
<link>https://blog.google/innovation-and-ai/models-and-research/gemini-models/nano-banana-3/</link></item>
<item><title>See what 14 builders are making with Gemini 4 models</title>
<link>https://blog.google/innovation-and-ai/models-and-research/gemini-models/gemini-4-builders-projects/</link></item>
</channel></rss>"""

ids = W._extract_blog_model_ids(SAMPLE_RSS)
check("Gemini Titanium を gemini-titanium として拾う",
      "gemini-titanium" in ids, str(sorted(ids)))
check("Gemini Live 1 / Live Duplex 1 を拾う",
      "gemini-live-1" in ids and "gemini-live-duplex-1" in ids, str(sorted(ids)))
check("Gemini Decision 2 を拾う", "gemini-decision-2" in ids, str(sorted(ids)))
check("スラッグの版番号つき nano-banana-3 を拾う",
      "gemini-nano-banana-3" in ids, str(sorted(ids)))
check("説明的なスラッグ（gemini-4-builders-projects）は拾わない",
      not any("builders" in i for i in ids), str(sorted(ids)))
check("版番号なしIDは通常判定では弾く（従来どおり）",
      not W._looks_like_model("gemini-titanium"))
check("ブログ由来なら版番号なしIDを許可する",
      W._looks_like_model("gemini-titanium", allow_versionless=True))
check("共通語はブログ由来でも弾く",
      not W._looks_like_model("gemini-api", allow_versionless=True)
      and not W._looks_like_model("gemini-models", allow_versionless=True))

# scan() 通し: 料金ページには無い Titanium がブログから候補に載る
tmp_w = tempfile.mkdtemp()
W.WORKSPACE = tmp_w
W.WATCH_PATH = os.path.join(tmp_w, "release_watch.json")
_old_fetch = W._fetch_any


def _fake_fetch(urls):
    if any("rss" in u for u in urls):
        return urls[0], SAMPLE_RSS
    return urls[0], "gemini-titanium-api-docs"


W._fetch_any = _fake_fetch
try:
    ledger = {"gemini-4-carbon": {}, "gemini-nano-banana-3": {}}
    state = {"seen": [], "models_by_source": {
        "openai": [], "anthropic": [], "google": [], "deepseek": [],
        "alibaba": [], "xai": [], "zai": [], "moonshot": [], "xiaomi": []}}
    with open(W.WATCH_PATH, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    res = W.scan(ledger, today="2026-12-17")
    check("scan が gemini-titanium を候補（unknown_in_ledger）に出す",
          "gemini-titanium" in res["unknown_in_ledger"],
          str(res["unknown_in_ledger"]))
    line = W.mission_line(res)
    check("ミッション行に gemini-titanium が出る", "gemini-titanium" in line, line[:200])
    ledger2 = dict(ledger, **{"gemini-titanium": {"id": "gemini-titanium"}})
    res2 = W.scan(ledger2, today="2026-12-17")
    check("台帳に入れたら候補から消える",
          "gemini-titanium" not in res2["unknown_in_ledger"],
          str(res2["unknown_in_ledger"]))
finally:
    W._fetch_any = _old_fetch


print()
print("PASS %d / FAIL %d" % (len(PASS), len(FAIL)))
if FAIL:
    print("失敗:", ", ".join(FAIL))
    sys.exit(1)
print("ALL PASS")
