"""2026-12-11 の回帰テスト — 「数字で始まらないモデル名」を見張りが見落とす。

きっかけ:
    2026-12-08 に Google の `gemini-nano-banana-3`（Nano Banana 3）が GA した。
    料金ページ（ai.google.dev/gemini-api/docs/pricing）にも載っていたのに、
    2026-12-10 の自動ランの日報は

        公式ソースの見張り: 台帳に無いモデルIDは 0件（見た範囲で0件 / 見えたID 257件）

    と書いた（＝偽の緑）。台帳にも公開サイトにも Nano Banana 3 は入っていない。

真因（2つ。どちらか片方でも直すと「拾えない」）:
    ① 抽出パターンが `gemini-[0-9]...` で、**数字で始まる系列しか見ていない**。
       `gemini-nano-banana-3` は1文字目が `n` なので一度も抽出されない。
    ② 抽出を広げても、系列判定 `_FAMILY` の `gemini-(\\d+)` に一致しないため
       `_family_version()` が None を返し、候補ループの `continue` で
       **黙って捨てられる**（`unclassified` にも残らない）。

    同じ穴は `gemini-omni-1.2-flash`（台帳は 1.1 を持っている）にも効いており、
    12-08 に同時に GA していても拾えていなかった。

このテストが見るもの:
  ① Google の抽出が `gemini-nano-banana-3` を拾う（旧パターンでは拾えない）
  ② ノイズ（URLスラッグ・`-models`・2桁ベタ書き）は今も落とす
  ③ `_generic_family` が「系列名-版」を切り出せる
  ④ 台帳 `gemini-nano-banana-2-1` から系列の最大版 (2,1) を導ける
  ⑤ scan() が `gemini-nano-banana-3` を**候補（pending）**に出す（通しで）
  ⑥ 台帳に系列が無いID（embedding 等）は候補枠を食わず、`unclassified_ids` に出る
     （黙って捨てない／「0件」と言わない）
  ⑦ 未分類は最大3回で消える（毎回ノイズとして残らない）
  ⑧ 未分類があるとき mission_line が「0件」と断定しない
  ⑨ 未分類が無ければ従来どおり「見た範囲で0件」を出す（正常系を壊していない）

ネットワーク・AWS・LLM は使わない（一時ディレクトリとスタブで完結）。
"""
from __future__ import annotations

import importlib.util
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


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


W = _load(os.path.join(ROOT, "tools", "watch_releases.py"), "watch_releases_t")

# 実際の料金ページに載っていた文字列の抜粋（2026-12-11 取得）。
# 見出し・ID・価格の並びは実物に合わせてある。
PAGE = """
## Gemini Nano Banana 3 &#127826; {% id="gemini-nano-banana-3" %}
[`gemini-nano-banana-3`](/docs/models/gemini-nano-banana-3)
Input price $1.50 (text/image/video) / Output $7.50 (text and thinking)
$30.00 (images) Equivalent to $0.0336 per 1K image, $0.0504 per 2K image,
$0.113 per 4K image, and $0.3402 per 8K image.
## Gemini Omni 1.2 Flash
Update your model string to `gemini-omni-1.2-flash`.
## Gemini Embedding 2
`gemini-embedding-2` is generally available.
`gemini-api-docs-mcp.dev`
`gemini-4-models`
`gemini-31-pro-preview-customtools`
"""

# 台帳（facts.json の models）の最小形。Nano Banana 2.1 と Omni 1.1 を持つ。
LEDGER = {
    "gemini-nano-banana-2-1": {
        "id": "gemini-nano-banana-2-1",
        "names": {"ja": "Gemini Nano Banana 2.1", "en": "Gemini Nano Banana 2.1"},
    },
    "gemini-omni-1-1-flash": {
        "id": "gemini-omni-1-1-flash",
        "names": {"ja": "Gemini Omni 1.1 Flash", "en": "Gemini Omni 1.1 Flash"},
    },
    "gemini-4-neon": {
        "id": "gemini-4-neon",
        "names": {"ja": "Gemini 4 Neon", "en": "Gemini 4 Neon"},
    },
}

SOURCES_ALL = [s[0] for s in W.SOURCES]


def _run_scan(tmp, ledger=None, page=PAGE, state=None):
    """一時ディレクトリで scan() を通す。fetch は PAGE を返すスタブ。"""
    os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
    path = os.path.join(tmp, "data", "release_watch.json")
    if state is not None:
        json.dump(state, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    W.WATCH_PATH = path
    W.WORKSPACE = tmp
    W._fetch_any = lambda urls: (urls[0], page)
    ledger = LEDGER if ledger is None else ledger
    return W.scan(ledger, today="2026-12-11")


def _state(**over):
    """「12-10 までスキャン済み」の状態。google は baseline にしない。"""
    st = {"seen": [], "models_by_source": {s: [] for s in SOURCES_ALL}}
    st.update(over)
    return st


# ---------------------------------------------------------------- ① 抽出
print("[1] Google の抽出パターン")
google = dict((s[0], s) for s in W.SOURCES)["google"]
ids = {W._norm(m) for m in __import__("re").findall(google[2], PAGE, __import__("re").I)}
check("gemini-nano-banana-3 を拾う", "gemini-nano-banana-3" in ids, str(sorted(ids)))
check("gemini-omni-1-2-flash を拾う", "gemini-omni-1-2-flash" in ids, str(sorted(ids)))
old = r"(?<![a-z0-9/._-])gemini-[0-9][a-z0-9.\-]*"
old_ids = {W._norm(m) for m in __import__("re").findall(old, PAGE, __import__("re").I)}
check("旧パターンでは拾えない（欠陥の再現）",
      "gemini-nano-banana-3" not in old_ids, str(sorted(old_ids)))


# ---------------------------------------------------------------- ② ノイズ
print("[2] ノイズ除去は緩めていない")
check("URLのホスト断片を落とす", not W._looks_like_model("gemini-api-docs-mcp.dev"))
check("`-models` を落とす", not W._looks_like_model("gemini-4-models"))
check("2桁ベタ書きを落とす", not W._looks_like_model("gemini-31-pro-preview-customtools"))
check("日付サフィックスを落とす",
      not W._looks_like_model("gemini-3-1-flash-live-preview-12-2025"))
check("本物のIDは残す", W._looks_like_model("gemini-nano-banana-3"))


# ---------------------------------------------------------------- ③④ 系列
print("[3] 系列（family）と版")
check("nano-banana-3 -> (gemini-nano-banana, (3,))",
      W._generic_family("gemini-nano-banana-3") == ("gemini-nano-banana", (3,)),
      str(W._generic_family("gemini-nano-banana-3")))
check("nano-banana-2-1 -> (gemini-nano-banana, (2,1))",
      W._generic_family("gemini-nano-banana-2-1") == ("gemini-nano-banana", (2, 1)),
      str(W._generic_family("gemini-nano-banana-2-1")))
check("omni-1-2-flash -> (gemini-omni, (1,2))",
      W._generic_family("gemini-omni-1-2-flash") == ("gemini-omni", (1, 2)),
      str(W._generic_family("gemini-omni-1-2-flash")))
mv = W._max_versions(list(LEDGER))
check("台帳から gemini-nano-banana の最大版 (2,1) を導ける",
      mv.get("gemini-nano-banana") == (2, 1), str(mv))
check("既存系列（gemini）は従来どおり (4,)",
      mv.get("gemini") == (4,), str(mv.get("gemini")))


# ---------------------------------------------------------------- ⑤ 通し
print("[4] scan() が候補に出す（通し）")
tmp = tempfile.mkdtemp()
r = _run_scan(os.path.join(tmp, "a"), state=_state())
check("gemini-nano-banana-3 が候補に入る",
      "gemini-nano-banana-3" in r["unknown_in_ledger"], str(r["unknown_in_ledger"]))
check("gemini-omni-1-2-flash も候補に入る",
      "gemini-omni-1-2-flash" in r["unknown_in_ledger"], str(r["unknown_in_ledger"]))
check("候補の先頭は nano-banana-3（台帳の版より新しい）",
      r["unknown_in_ledger"][0] == "gemini-nano-banana-3", str(r["unknown_in_ledger"]))

# 既に台帳へ入れたら候補から消える（入れっぱなしにしない）
ledger2 = dict(LEDGER)
ledger2["gemini-nano-banana-3"] = {"id": "gemini-nano-banana-3",
                                   "names": {"ja": "Gemini Nano Banana 3",
                                             "en": "Gemini Nano Banana 3"}}
r2 = _run_scan(os.path.join(tmp, "b"), ledger=ledger2, state=_state())
check("台帳に入れたら nano-banana-3 は候補から消える",
      "gemini-nano-banana-3" not in r2["unknown_in_ledger"], str(r2["unknown_in_ledger"]))


# ---------------------------------------------------------------- ⑥⑦ 未分類
print("[5] 系列を判定できないID（捨てない・候補枠を食わない）")
r3 = _run_scan(os.path.join(tmp, "c"), state=_state())
unc = r3["unclassified_ids"]
check("embedding-2 は unclassified に出る", "gemini-embedding-2" in unc, str(unc))
check("embedding-2 は候補（pending）には入らない",
      "gemini-embedding-2" not in r3["unknown_in_ledger"], str(r3["unknown_in_ledger"]))
check("未分類は黙って消えない（結果に残る）", bool(unc), str(r3))

# 3回まで出て、4回目で消える（2回目以降は前回の state を引き継ぐ）
tmp_d = os.path.join(tmp, "d")
seen_counts = []
for i in range(4):
    ri = _run_scan(tmp_d, state=_state() if i == 0 else None)
    seen_counts.append("gemini-embedding-2" in (ri.get("unclassified_ids") or []))
check("未分類は繰り返し出し続けない（1〜3回目は出す）", seen_counts[:3] == [True] * 3,
      str(seen_counts))
check("未分類は4回目で消える", seen_counts[3] is False, str(seen_counts))


# ---------------------------------------------------------------- ⑧⑨ mission_line
print("[6] mission_line の文言")
m_unc = W.mission_line({"status": "ok", "ok_sources": SOURCES_ALL,
                        "unknown_in_ledger": [], "unclassified_ids": ["gemini-embedding-2"],
                        "checked": 10})
check("未分類があるとき『台帳に無いモデルIDは 0件』と断定しない",
      "台帳に無いモデルIDは 0件" not in m_unc, m_unc)
check("未分類があるとき『系列を判定できない』と書く", "系列を判定できない" in m_unc, m_unc)
m_ok = W.mission_line({"status": "ok", "ok_sources": SOURCES_ALL,
                       "unknown_in_ledger": [], "unclassified_ids": [], "checked": 10})
check("未分類が無ければ従来どおり『見た範囲で0件』", "見た範囲で0件" in m_ok, m_ok)


# ------------------------------------------------ ⑩ 描画物が公開範囲の外で残る
# 2026-12-11 の実測: render が /timeline/ に挿したのに、site_upload が
# "pricing/" などの個別パスだけを上げたため S3 の timeline は 12-08 のまま。
print("[7] 描画物の未公開を site_upload が拾う")
import tools as A  # noqa: E402  （boto3/strands は入っている・ネットワーク不要）


class _FakeS3:
    """head_object だけ模す。etag が None なら 404 相当。"""

    def __init__(self, etags):
        self.etags = etags

    def head_object(self, Bucket, Key):
        if Key in self.etags and self.etags[Key] is not None:
            return {"ETag": '"%s"' % self.etags[Key]}
        raise RuntimeError("404")


def _mk_site(tmp, files):
    import hashlib
    out = {}
    for rel, body in files.items():
        p = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(body)
        out[rel] = hashlib.md5(body.encode("utf-8")).hexdigest()
    return out


tmp_site = tempfile.mkdtemp()
ws = tempfile.mkdtemp()
os.makedirs(os.path.join(ws, "data"), exist_ok=True)
json.dump({"features": {"image-api-pricing": {}}},
          open(os.path.join(ws, "data", "facts.json"), "w", encoding="utf-8"))
_old_ws = A.WORKSPACE_LOCAL_DIR
A.WORKSPACE_LOCAL_DIR = ws
try:
    md5s = _mk_site(tmp_site, {
        "timeline/index.html": "<article id='gemini-nano-banana-3'></article>",
        "pricing/index.html": "<table>same</table>",
        "image-api-pricing/index.html": "<p>nano banana 3</p>",
    })
    # S3: timeline は**古い**（未公開）、pricing は同一（公開済み）
    s3 = _FakeS3({"timeline/index.html": "0" * 32, "pricing/index.html": md5s["pricing/index.html"]})
    files, added = A._add_unpublished_derived(
        ["/tmp/rt-dummy/pricing/index.html"], tmp_site,
        ["timeline/index.html"], s3)
    rels = {os.path.relpath(f, tmp_site).replace(os.sep, "/") for f in files}
    check("render が描いた timeline を公開対象に足す",
          "timeline/index.html" in added, str(added))
    check("S3 と同じ内容の pricing は足さない",
          "pricing/index.html" not in added, str(added))
    check("台帳 features の特集ページも対象（差があれば）",
          "image-api-pricing/index.html" in added, str(added))

    # 全部同一なら何も足さない（無駄なアップロードをしない）
    s3b = _FakeS3({k: v for k, v in md5s.items()})
    files2, added2 = A._add_unpublished_derived([], tmp_site, [], s3b)
    check("S3 と全一致なら auto_published は空", added2 == [], str(added2))

    # ランの後処理（sync_ledger_derived_pages）が実際に上げる・invalidation する
    class _FakeUploader:
        def __init__(self):
            self.keys = []

        def upload_file(self, f, bucket, key, ExtraArgs=None):
            self.keys.append(key)

    up = _FakeUploader()
    _old_client, _old_render = A.boto3.client, A._render_site_from_ledger
    _old_add, _old_site = A._add_unpublished_derived, A.SITE_LOCAL_DIR
    _old_inv = A._invalidation_paths
    try:
        A.SITE_LOCAL_DIR = tmp_site
        A.boto3.client = lambda *a, **k: up
        A._render_site_from_ledger = lambda base: ["timeline/index.html"]
        A._add_unpublished_derived = lambda files, base, rc, s3: (
            [os.path.join(tmp_site, "timeline/index.html")], ["timeline/index.html"])
        A._invalidation_paths = []
        res = A.sync_ledger_derived_pages()
        check("後処理: 未公開の描画物をアップロードする",
              res.get("uploaded") == ["timeline/index.html"], str(res))
        check("後処理: HTML は /* で invalidation する",
              "/*" in A._invalidation_paths, str(A._invalidation_paths))
    finally:
        A.boto3.client, A._render_site_from_ledger = _old_client, _old_render
        A._add_unpublished_derived, A.SITE_LOCAL_DIR = _old_add, _old_site
        A._invalidation_paths = _old_inv
finally:
    A.WORKSPACE_LOCAL_DIR = _old_ws


print()
print("PASS %d / FAIL %d" % (len(PASS), len(FAIL)))
if FAIL:
    print("失敗:", ", ".join(FAIL))
    sys.exit(1)
print("ALL PASS")
