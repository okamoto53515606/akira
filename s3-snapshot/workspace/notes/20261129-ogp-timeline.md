# 2026-11-29 /timeline/ og_specs 登録と R5b 誤検知の原因

## 1. やったこと
- `/workspace/data/og_specs.json` の `pages` に ja/en timeline を登録（既存キーは消していない）。
  image/lang/kicker/title/facts/url/generated=2026-11-24/as_of=2026-11-26/digest（og_card.facts_digest で再計算）。
- facts は本文と突き合わせて確認: 対象期間「2025年1月〜2026年11月」（ja title/alt に一致）、
  「GLM-5.4（2026-11-23）Loop Transformer・750B」（ja/en とも本文に 750B と Loop Transformer の記載あり）。
- 画像と `?v=20261124` は不変。

## 2. R5b が出続けた原因（＝og_specs 不在ではない）
`/app/page_audit.py` の R13 ブロックが **変数 `rel` を上書き**していた:
  642: `rel = rec.get("released") or ""`  ← ページ相対パスをモデルのリリース日に潰す
  668: R5/R5b の `spec = pages.get(rel)`  ← ここで `pages.get("2025-01-20")` を見ていた（実測）
そのため og_specs にキーを足しても R5b は消えない（R5 も永久に効かない）。
修正＝R13 内の局所変数を `rel_date` に改名（3箇所）。別プロセスで検証し R5b 消滅・R5 発火を確認。
保存: `/workspace/parts/page_audit.fixed.py`

## 3. 残った ERROR（＝本物）
R5: キービジュアル(ja/en-timeline.png)が 2026-11-24 のまま／本文の最終更新 2026-11-26 より古い。
本文は 11-26 に GPT-6.2 Astra / Sol for Healthcare の項目を追加済みで、画像（11-24 描画）には無い。
→ 解消には og カードの描き直し（as_of=2026-11-26 で再描画＋`?v=` 更新）が必要。今回の依頼では禁止。

## 4. 注意
- `/app` は毎ラン・イメージから再生成される（11-26 に追加した og_card.py の as_of 対応が今日は消えていた）。
  したがって page_audit の修正も翌朝には戻る。恒久化は app 側のパッチが必要（site_plan 課題200）。
- 監査ツールは起動時に import したモジュールを使い続けるため、/app を直しても同一セッションの
  `audit_pages` には反映されない（別プロセス検証で確認した）。
