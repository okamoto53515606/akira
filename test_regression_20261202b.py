"""2026-12-02（後半）の回帰テスト — llmサイトの invalidation を削っても検証が壊れないか。

前段（test_regression_20261202.py）で日報側の全件 invalidation を止めた。残る
llm サイト側（11月682パス）も同じ理屈で削りたいが、その前に確かめるべきことがある。

  ① **`?v=` / `?_cb=` は CloudFront を跨げない**
     キャッシュポリシーが QueryStringBehavior=none なので、クエリ文字列はキャッシュ
     キーに入らない（実測: `?_cb=111/222/333` がすべて同じ `x-cache: Hit`、
     `Cache-Control: no-cache` 要求ヘッダも無視）。`_cache_bust` が効くのは
     ブラウザ・SNSクローラに対してだけ。

  ② **invalidation をやめると、公開直後の照合が必ず偽の失敗になる**
     旧 `publish_and_verify` の step 6 は公開URLを `?_cb=` 付きで取り、ローカルと
     SHA-256 で比べていた。TTL300秒に対して待ちは最大45秒なので、invalidation を
     打たないと中身が古いままで `mismatch` → `status: partial`（＝公開できていない
     とAkiraが誤認する）。だから **照合の真実をS3へ移す**必要がある。

  ③ **「今の見た目」を見るには別のキーが要る**
     TTLを待たずに最新を見る唯一の方法は別キー。S3に一時コピー（`_preview/…`）を
     作ってそのURLを撮る。撮り終わったら消す。

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import tools  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


# --------------------------------------------------------------------------
# 偽物
# --------------------------------------------------------------------------
class FakeBody:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data


class FakeS3:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})   # key -> bytes
        self.copies = []
        self.deleted = []

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise KeyError("NoSuchKey: %s" % Key)
        data = self.objects[Key]
        import hashlib
        return {"Body": FakeBody(data),
                "ETag": '"%s"' % hashlib.md5(data).hexdigest()}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise KeyError("404: %s" % Key)
        return {"ContentType": "text/html; charset=utf-8"}

    def copy_object(self, **kw):
        self.copies.append(kw)
        return {}

    def delete_object(self, Bucket, Key):
        self.deleted.append(Key)


class FakeCF:
    def __init__(self):
        self.invalidations = []

    def create_invalidation(self, **kw):
        self.invalidations.append(kw)


class FakeBoto3:
    def __init__(self, s3, cf):
        self._s3, self._cf = s3, cf

    def client(self, name, **_kw):
        return self._cf if name == "cloudfront" else self._s3


class FakeResp:
    def __init__(self, status, etag):
        self.status = status
        self.headers = {"ETag": etag}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _patch(s3, cf):
    saved = (tools.boto3, tools.urllib.request.urlopen, tools.urllib.request.Request)
    tools.boto3 = FakeBoto3(s3, cf)
    # urllib の HEAD を差し替える（Request は素通しの器でよい）
    tools.urllib.request.Request = lambda url, method=None: url
    return saved


def _restore(saved):
    tools.boto3, tools.urllib.request.urlopen, tools.urllib.request.Request = saved


# --------------------------------------------------------------------------
# ① invalidation は既定で打たない
# --------------------------------------------------------------------------
def test_flush_skipped_by_default():
    s3, cf = FakeS3(), FakeCF()
    saved = _patch(s3, cf)
    tools._invalidation_paths[:] = ["/pricing/", "/timeline/"]
    try:
        r = tools.flush_invalidations(reason="test")
    finally:
        _restore(saved)
    check("既定では create_invalidation を呼ばない", cf.invalidations == [])
    check("戻り値は skipped", r == "skipped", r)
    check("溜めたパスは捨てる（次ランに持ち越さない）",
          tools._invalidation_paths == [], str(tools._invalidation_paths))


def test_flush_forced():
    s3, cf = FakeS3(), FakeCF()
    saved = _patch(s3, cf)
    tools._invalidation_paths[:] = ["/p%d/" % i for i in range(20)]
    try:
        r = tools.flush_invalidations(force=True, reason="test")
    finally:
        _restore(saved)
    check("force=True なら打つ", r == "ok" and len(cf.invalidations) == 1, r)
    if cf.invalidations:
        paths = cf.invalidations[0]["InvalidationBatch"]["Paths"]
        check("多いときは /* の1パスに畳む",
              paths == {"Quantity": 1, "Items": ["/*"]}, str(paths))


def test_flush_env_switch():
    old = os.environ.get("AKIRA_FORCE_INVALIDATE")
    try:
        os.environ["AKIRA_FORCE_INVALIDATE"] = "1"
        check("AKIRA_FORCE_INVALIDATE=1 で有効", tools._invalidation_enabled() is True)
        os.environ["AKIRA_FORCE_INVALIDATE"] = "0"
        check("=0 は無効", tools._invalidation_enabled() is False)
        os.environ.pop("AKIRA_FORCE_INVALIDATE", None)
        check("未設定は無効（既定）", tools._invalidation_enabled() is False)
    finally:
        if old is None:
            os.environ.pop("AKIRA_FORCE_INVALIDATE", None)
        else:
            os.environ["AKIRA_FORCE_INVALIDATE"] = old


# --------------------------------------------------------------------------
# ② 照合はS3が真実 / CDNの古さは pending
# --------------------------------------------------------------------------
def _verify(tmpdir, published, local_bytes, s3_objects, etag_of=None):
    for rel in published:
        p = os.path.join(tmpdir, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(local_bytes.get(rel, b""))
    s3 = FakeS3(s3_objects)
    saved = _patch(s3, FakeCF())
    url_map = {tools._url_for_rel(r): s3_objects.get(r, b"") for r in published}

    def _urlopen(url, timeout=None):
        if url not in url_map:
            raise OSError("network")
        import hashlib
        return FakeResp(200, etag_of(url) if etag_of else
                        '"%s"' % hashlib.md5(url_map[url]).hexdigest())

    tools.urllib.request.urlopen = _urlopen
    try:
        return tools._verify_published(s3, tmpdir, published)
    finally:
        _restore(saved)


def test_verify_s3_is_truth():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = _verify(d, ["pricing/index.html"], {"pricing/index.html": b"v2"},
                      {"pricing/index.html": b"v2"},
                      etag_of=lambda u: None)   # CDNのETagは不一致＝旧版
    check("S3とローカルが同じなら mismatch 0", out["mismatch"] == [], str(out["mismatch"]))
    check("CDNが旧版なら pending（失敗にしない）",
          len(out["pending"]) == 1, str(out))


def test_verify_detects_wrong_s3():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = _verify(d, ["pricing/index.html"], {"pricing/index.html": b"new"},
                      {"pricing/index.html": b"old"})
    check("S3の中身が違えば mismatch", len(out["mismatch"]) == 1, str(out))
    check("mismatch の理由が分かる", "S3" in out["mismatch"][0]["note"],
          out["mismatch"][0]["note"] if out["mismatch"] else "")


def test_verify_missing_s3_object():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = _verify(d, ["pricing/index.html"], {"pricing/index.html": b"x"}, {})
    check("S3に無ければ mismatch（公開できていない）", len(out["mismatch"]) == 1, str(out))


def test_verify_cdn_fresh():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = _verify(d, ["pricing/index.html"], {"pricing/index.html": b"v2"},
                      {"pricing/index.html": b"v2"})
    check("CDNのETagも一致なら cdn_fresh", out["cdn_fresh"] == 1, str(out))
    check("pending は 0", out["pending"] == [], str(out["pending"]))


# --------------------------------------------------------------------------
# ③ 「今」を見るのは別キー（一時コピー）
# --------------------------------------------------------------------------
def test_fresh_url_makes_preview_copy():
    s3 = FakeS3({"pricing/index.html": b"x"})
    cf = FakeCF()
    saved = _patch(s3, cf)
    try:
        url, key = tools._fresh_url(tools.LLM_SITE_URL + "/pricing/")
    finally:
        _restore(saved)
    check("プレビューは _preview/ 配下の新キー", url and "/_preview/" in url, str(url))
    check("拡張子を残す（CF Functionに書き換えられない）",
          key is not None and key.endswith("/pricing/index.html"), str(key))
    check("CopyObject は内容タイプを引き継ぎ max-age=60",
          bool(s3.copies) and s3.copies[0]["MetadataDirective"] == "REPLACE"
          and s3.copies[0]["CacheControl"] == "public, max-age=60", str(s3.copies))


def test_fresh_url_foreign_host():
    s3, cf = FakeS3(), FakeCF()
    saved = _patch(s3, cf)
    try:
        url, key = tools._fresh_url("https://example.com/a.png")
    finally:
        _restore(saved)
    check("外部URLは従来どおり _cb 付き", "_cb=" in url and key is None, str(url))


def test_fresh_url_unpublished_falls_back():
    s3 = FakeS3({})
    cf = FakeCF()
    saved = _patch(s3, cf)
    try:
        url, key = tools._fresh_url(tools.LLM_SITE_URL + "/nope/")
    finally:
        _restore(saved)
    check("未公開パスは _cb 付きにフォールバック", "_cb=" in url and key is None, str(url))
    check("コピーは作らない", s3.copies == [])


def test_drop_preview():
    s3 = FakeS3()
    cf = FakeCF()
    saved = _patch(s3, cf)
    try:
        tools._drop_preview("_preview/1-ab/x.html")
    finally:
        _restore(saved)
    check("後始末で delete_object を呼ぶ", s3.deleted == ["_preview/1-ab/x.html"],
          str(s3.deleted))


# --------------------------------------------------------------------------
# ④ 旧実装が戻っていない（静かな緑の再発防止）
# --------------------------------------------------------------------------
def test_source_guards():
    src = open(os.path.join(ROOT, "tools.py"), encoding="utf-8").read()
    body = src[src.find("def _verify_published"):src.find("def publish_and_verify")]
    # 旧実装（公開URLを _cb 付きで取って待つ）のコードが戻っていないこと。
    # docstring には経緯として `_cb=` が出るので、実際のコード片で見る。
    check("照合で `?_cb=` を使っていない（旧コードが戻っていない）",
          'url + "?_cb=%d"' not in body and "_time.sleep" not in body)
    check("照合は S3 を読む", "get_object" in body)
    check("CDNは HEAD の ETag で見る", 'method="HEAD"' in body and "ETag" in body)
    check("_cache_bust は「CDNを跨げない」と明記", "跨げない" in src)

    pv = src[src.find("def publish_and_verify"):]
    check("publish_and_verify は flush_invalidations に force を渡す",
          "force=invalidate" in pv)
    check("素の flush_invalidations() を呼んでいない",
          "            flush_invalidations()" not in pv)

    prompts = open(os.path.join(ROOT, "prompts.py"), encoding="utf-8").read()
    check("プロンプトが invalidation を前提にしていない",
          "invalidationは既定で打たない" in prompts)


def main_() -> None:
    test_flush_skipped_by_default()
    test_flush_forced()
    test_flush_env_switch()
    test_verify_s3_is_truth()
    test_verify_detects_wrong_s3()
    test_verify_missing_s3_object()
    test_verify_cdn_fresh()
    test_fresh_url_makes_preview_copy()
    test_fresh_url_foreign_host()
    test_fresh_url_unpublished_falls_back()
    test_drop_preview()
    test_source_guards()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
