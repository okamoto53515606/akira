# インシデント 2026-12-02 — 11/15 から急に始まった CloudFront の課金（月 $11.7）

対象: okamo 指摘「この AWS アカウントで 11/15 から急に CloudFront の課金が始まった」。
請求（Cost Explorer）と CloudTrail、日報公開コード `report.py` の実測にもとづく。

## 0. 先に結論

| # | 事象 | 事実 | 打ち手 |
|---|---|---|---|
| A | CloudFront の請求が 11/15 から毎日 $0.06〜$2.29 発生（11月 $11.73） | 課金要素は **Invalidations だけ**。`$11.7250 = (3,345 − 1,000) × $0.005` と一致。転送量・リクエスト・CloudFront Functions はすべて $0.0000 | 無効化の出し方を変える（D） |
| B | 「11/15 から」始まった理由 | 無料枠は**月 1,000 パス**（アカウント全体）。9月 951・10月 703 で枠内だったのが、11月は 3,334。11/14 までの累計 625 に 11/15 の 530 が乗って **1,155** になり、その日から超過分が日割りで計上された。設定が変わったわけではない | — |
| C | パスを吐いていたのは日報サイト | 11月の内訳は **E1PETXZ81SSGJS（akira.okamomedia.tokyo）2,400（72%）**、E1V1Y3U21T20G（llm）682、その他 252。日報側は 35 回の呼び出しで平均 **68.6 パス**（llm 側は 152 回で平均 4.5） | `report.publish_reports()` を修正 |
| D | そもそも無効化は要らなかった | HTML は `max-age=300, must-revalidate`。日報ディストリビューションは Managed-CachingOptimized（**MinTTL=1**）なので origin の max-age がそのまま効く。実測で期限切れ後は `x-cache: RefreshHit`（304 再検証）＝**遅くとも5分で最新が返る** | 既定は無効化しない。非常時だけ `/*`（1パス） |

## 1. 請求の内訳（Cost Explorer / USAGE_TYPE 別）

| USAGE_TYPE | 11月 | 数量 |
|---|---|---|
| **Invalidations** | **$11.7250** | **3,345 パス** |
| JP-DataTransfer-Out-OBytes | $0.0008 | 0.01 |
| EU/AP/US/CA-DataTransfer-Out | $0.0004 以下 | 0.0x |
| Requests-Tier1 / Tier2-HTTPS / CloudFrontFunctions | $0.0000 | — |

`(3,345 − 1,000) × $0.005 = $11.725`。無料枠 1,000 パス・超過 $0.005/パスと一致する。
12/01 は 406 パスで **$0.00**（月次でリセットされることの確認）。

## 2. 月別・日別のパス数（CloudTrail `CreateInvalidation`）

| 月 | パス | 請求 |
|---|---|---|
| 9月 | 951 | $0 |
| 10月 | 703 | $0 |
| 11月 | 3,334 | 約 $11.7 |

11/14 まで 625 → 11/15 に 530（うち日報 372）で累計 1,155。ここが請求の開始点。
11/15 は手動 `run-task` 等で **1日7回** 日報を公開しており、1回 62 パス × 7。

## 3. 何が 68 パスを出していたか

`report.publish_reports()` は毎ラン全 70 本の日報＋入口（index/404/llms.txt/sitemap.xml/
robots.txt）＋アセットを作り直し、**その全パスを `create_invalidation` に並べていた**。
日報は1日1本ずつ増えるので1回あたりのパス数は 62 → 76 と増え、月を追うごとに高くなる構造。

```
for n, start in enumerate(range(0, len(published), 1000)):
    chunk = published[start:start + 1000]        # 70本をそのまま並べる
    cloudfront.create_invalidation(... "Quantity": len(chunk) ...)
```

同じリポジトリの `tools.flush_invalidations()`（llm サイト側）は
「15 パスを超えたら `/*` 1本に畳む」実装になっていた。日報側にだけ無かった。

## 4. なぜ無効化が不要か（実測）

| 確認 | 実測値 |
|---|---|
| キャッシュポリシー | `Managed-CachingOptimized`（MinTTL **1** / Default 86400 / Max 31536000） |
| origin 応答 | `cache-control: public, max-age=300, must-revalidate` |
| 期限切れ後 | `x-cache: RefreshHit`（条件付き再検証で 304 → 最新を配信） |

MinTTL が 1 なので origin の `max-age=300` がクランプされずに採用される。CloudFront は
期限切れオブジェクトを**次のリクエスト時に**再検証するため「誰も見ていない古い日報を
消して回る」必要がない。閲覧者から見た古さは最大 300 秒。

なお **invalidation はブラウザキャッシュには効かない**（HTML の max-age=300 は閲覧者側にも
効く）。favicon や apple-touch-icon の 3600 秒も invalidation では消せないので、即時反映が
要るアセットは `assets/report.<hash>.css` と同じ「URLに内容を入れる」方式で扱う。

## 5. 打ち手（コード）

- `report.publish_reports(invalidate: bool = False)` — **既定では invalidation しない**。
  描画・アップロードは従来どおり全件（コメントの焼き込みは5分以内に届く）。
- `report._invalidate_reports_all()` — 即時反映が要るときだけ `/*` を **1 パス**打つ。
  パスを並べると1本ずつ課金されるが、ワイルドカードは何件消しても1パス。
- `scripts/republish_reports.py --invalidate` — 手動の全件作り直しで即時反映したいとき。
- 既定で1回も `create_invalidation` を呼ばないこと、非常時が `/*` 1本であること、
  旧実装が戻っていないことを `test_regression_20261202.py`（12項目）で固定。

## 6. 残

- llm サイト側（`tools.flush_invalidations`）は 11月 682 パス。日報を止めると月合計は
  約 934 パスで無料枠内（余裕は 66 パス）。ここも同じ理屈（HTML は max-age=300）で
  削れるが、今回は請求の主因（72%）だけを止めた。
- 監視: CloudFront の `InvalidationPaths` もしくは Cost Explorer の
  `Invalidations` を月次で見る。無料枠 1,000 パスに対する使用率で気づけるようにする。
