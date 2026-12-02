"""2026-12-02 の回帰テスト — 日報の CloudFront 無効化で月$11.7を払っていた件。

okamo 指摘「11/15 から急に CloudFront の課金が始まった」から辿った。

  ① **課金の正体は invalidation だけ**
     Cost Explorer の USAGE_TYPE は `Invalidations` が $11.7250（3,345パス）。
     無料枠は月1,000パス、超過 $0.005/パスなので `(3345-1000)*0.005 = 11.725` と一致。
     転送量・リクエスト・CloudFront Functions は $0.0000。
     11/15 に「始まった」のは設定が変わったからではなく、累計が 1,000 パスを超えたから
     （11/14 まで 625、11/15 に 530 使って 1,155）。

  ② **犯人は report.publish_reports()**
     毎ラン全70本の日報＋入口を作り直し、**その全パスを invalidation** していた
     （62→76パス/回）。11/15 は手動 run-task 等で1日7回走り、1日で 434 パス。
     11月の内訳は日報 2,400 / llmサイト 682 / その他 252。

  ③ **そもそも要らない**
     HTMLは `max-age=300, must-revalidate`、日報ディストリビューションは
     Managed-CachingOptimized（MinTTL=1）なので origin の max-age がそのまま効く。
     実測で期限切れ後は `x-cache: RefreshHit`（304 再検証）＝遅くとも5分で最新になる。
     月1,000パスの無料枠を食う価値がない。既定は「打たない」、非常時だけ `/*` 1パス。

このテストは、既定で invalidation を呼ばないこと・非常時は `/*` 1パスだけであること・
旧実装（全パスを並べる）が戻っていないことを、AWS に出ずに検証する。

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import report  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


class FakeS3:
    def __init__(self):
        self.puts = []

    def put_object(self, **kw):
        self.puts.append(kw["Key"])


class FakeCloudFront:
    def __init__(self):
        self.invalidations = []

    def create_invalidation(self, **kw):
        self.invalidations.append(kw)


class FakeBoto3:
    def __init__(self, s3, cf):
        self._s3 = s3
        self._cf = cf

    def client(self, name, **_kw):
        return self._cf if name == "cloudfront" else self._s3


def _items(n):
    return [{"sk": f"2026-11-{i + 1:02d}"} for i in range(n)]


def _run(n_items, invalidate):
    """publish_reports を偽S3/偽CloudFrontで1回走らせる。"""
    s3, cf = FakeS3(), FakeCloudFront()
    saved = (report.boto3, report._s3, report.list_reports,
             report.REPORTS_DIST_ID, report._publish_assets,
             report.get_okamo_comment)
    report.boto3 = FakeBoto3(s3, cf)
    report._s3 = lambda: s3
    report.list_reports = lambda: _items(n_items)
    report.REPORTS_DIST_ID = "E1PETXZ81SSGJS"
    report._publish_assets = lambda s: []      # アセットは本題でない（実ファイルI/Oを避ける）
    report.get_okamo_comment = lambda _d: ""  # DynamoDB に出ない（描画だけ通す）
    try:
        published = report.publish_reports(invalidate=invalidate)
    finally:
        (report.boto3, report._s3, report.list_reports,
         report.REPORTS_DIST_ID, report._publish_assets,
         report.get_okamo_comment) = saved
    return published, s3, cf


def test_default_does_not_invalidate():
    published, s3, cf = _run(70, invalidate=False)
    check("既定では invalidation を1回も打たない", len(cf.invalidations) == 0,
          f"{len(cf.invalidations)} 回")
    check("70本ぶんは公開している（描画は止めていない）", len(published) == 70 + 5,
          f"{len(published)} パス")
    check("S3へのputも70本＋入口5本", len(s3.puts) == 75, f"{len(s3.puts)} 件")


def test_forced_uses_single_wildcard():
    _published, _s3, cf = _run(70, invalidate=True)
    check("invalidate=True で1回だけ打つ", len(cf.invalidations) == 1,
          f"{len(cf.invalidations)} 回")
    if cf.invalidations:
        batch = cf.invalidations[0]["InvalidationBatch"]
        check("パスは /* の1本だけ（70本を並べない）",
              batch["Paths"] == {"Quantity": 1, "Items": ["/*"]},
              str(batch["Paths"]))
        check("ディストリビューションは日報側",
              cf.invalidations[0]["DistributionId"] == "E1PETXZ81SSGJS")


def test_no_dist_id_does_not_crash():
    saved = report.REPORTS_DIST_ID
    report.REPORTS_DIST_ID = ""
    try:
        report._invalidate_reports_all()
    except Exception as exc:  # noqa: BLE001
        check("REPORTS_DIST_ID 未設定で落ちない", False, repr(exc))
        return
    finally:
        report.REPORTS_DIST_ID = saved
    check("REPORTS_DIST_ID 未設定で落ちない", True)


def test_old_implementation_is_gone():
    src = open(os.path.join(ROOT, "report.py"), encoding="utf-8").read()
    check("公開パスの全件 invalidation が残っていない",
          "range(0, len(published), 1000)" not in src)

    body = src[src.find("def publish_reports"):src.find("def _invalidate_reports_all")]
    check("publish_reports の途中で REPORTS_DIST_ID を見て早期return していない",
          "if not REPORTS_DIST_ID" not in body)
    check("invalidation は `if invalidate:` の中だけ",
          "if invalidate:\n        _invalidate_reports_all()" in body)

    idx = src.find("def _invalidate_reports_all")
    check("_invalidate_reports_all が `/*` を1本だけ渡す",
          idx >= 0 and '"Items": ["/*"]' in src[idx:])
    check("既定値は invalidate=False",
          "def publish_reports(invalidate: bool = False)" in src)


def main_() -> None:
    test_default_does_not_invalidate()
    test_forced_uses_single_wildcard()
    test_no_dist_id_does_not_crash()
    test_old_implementation_is_gone()
    print("\nRESULT: %d passed / %d failed" % (len(PASS), len(FAIL)))
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main_()
