#!/usr/bin/env python3
"""日報サイト（akira.okamomedia.tokyo）を今すぐ全件作り直す。

普段は毎ランの report.publish_reports() が同じことをする。テンプレート・共通CSS・
favicon を変えたときに、次の定時ランを待たずに **過去分の日報まで** 揃えたいとき用。

    REPORTS_DIST_ID=E1PETXZ81SSGJS python scripts/republish_reports.py

既定では invalidation しない（HTMLは max-age=300 なので遅くとも5分で追随する）。
すぐにエッジから消したいとき（誤情報の取り下げ等）だけ `--invalidate` を付ける。
ワイルドカード `/*` の1パスで済む（パスを並べると1本ずつ課金される）。

AWSの認証情報は通常のCLIと同じ（AWS_PROFILE など）。
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import report  # noqa: E402  （sys.path 追加後に読む）


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--invalidate",
        action="store_true",
        help="公開後に /* を1パスだけ無効化する（即時反映が要るとき）",
    )
    args = ap.parse_args()

    paths = report.publish_reports(invalidate=args.invalidate)
    print(f"published {len(paths)} paths")
    for p in paths[:8]:
        print(f"  {p}")
    if len(paths) > 8:
        print(f"  ... 他 {len(paths) - 8} 件")
    print("invalidation: " + ("/* (1 path)" if args.invalidate else "なし（max-age=300 で追随）"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
