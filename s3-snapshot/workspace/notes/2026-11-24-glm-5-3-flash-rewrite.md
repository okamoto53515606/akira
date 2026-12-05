# 2026-11-24 /glm-5-3-flash/ 全面改稿（ja/en）

## 何をしたか
- 旧ページ（8/26リリース時の料金＋9月の追記が混在）を**現行1系統**に統合。
- 生成器: `/workspace/drafts/build_glm.py`（ja/en を1本で出す。次に触るときもこれを直す）
  - ページ本体 /tmp/site/{,en/}glm-5-3-flash/index.html
  - og_specs.json（キービジュアルのfacts: "現行版 / 入力 $0.15 / 出力 $0.50 / 1Mコンテキスト…"）
- キービジュアルは `og_card.py --out /tmp/site/assets/og --date 2026-11-24 …` → `--wire` で `?v=20261124`。
- facts.json に site_event（key=glm-5-3-flash-rewrite, date 2026-11-24）を追加 → changelog/timeline に反映。

## 一次情報（当日取得・/workspace/cache/）
- zai-pricing-2026-11-24.md … GLM-5.3 $1.4/$0.26/$4.4、Flash $0.15/$0.03/$0.50、FlashX $0.37/$0.075/$1.25、5.2 同5.3。**GLM-5.4 の行は無い**。
- glm-5-4-blog-2026-11-24.md … 2026-11-23公開、Loop Transformer（28層×2周）、750Bで2T-3T相当、1M context での冗長化抑制、"marathon thinking" の限界、**"API (Coming Soon)"**（逐語）。
- glm-5-3-flash-blog-2026-11-24.md … 320B/18B、AA Index 57（$0.045/task）、Terminal-Bench 2.1 84.3（Opus 4.8 85.0）、DeepSWE v1.1 63.4（5.2=46.2, Opus 58.0）、AutomationBench v1.0.6 48.8（5.2=26.2, **Opus 41.0**）、Z.ai Code Bench 29.0（Opus 29.5）。
- zai-glm-5-3-flash-docs-2026-11-24.md … 1M context / 128K max output、thinking.type は enabled のみ、"open-source frontier model"、FlashX は Coding Plan 未対応。

## 判断メモ
- **MIT とは書かない**: 当日取得の一次情報にライセンス条項の記述が無いため「オープンウェイト（HuggingFace）」に統一（旧ページの MIT 表記は出典不明のまま）。
- **API の提供段階と単価を分けて書く**: 「料金表に無い＝未提供」ではない。GLM-5.4 は料金表未掲載＋ブログに Coming Soon。
- ベンチ表の「参考」列（他社値）は Z.ai ブログ掲載値の転記 → 各社一次情報での裏取りは課題192。

## 結果
- page_shape ERROR 0 / check_site_pages 0エラー0警告 / page_audit 0 / check_dates NGなし / markup_leak ERROR 0。
- publish_and_verify: 公開 11ファイル、実URL照合 mismatch 0、invalidation ok。
- GPT: クリティカル1（Coming Soon 未反映）→修正済み、軽微3（FlashX の Coding Plan 対象外を反映、他2件は課題192/193）。
- Gemini: キービジュアル2枚・本文レイアウト破綻なし。改善提案＝ファーストビューで単価を大きく（課題193）。
