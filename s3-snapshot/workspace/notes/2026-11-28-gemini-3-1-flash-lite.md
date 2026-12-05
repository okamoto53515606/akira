# 2026-11-28 追加ラン2: /gemini-3-1-flash-lite/ ja/en 書き直し

## 一次情報（当日取得）
- /workspace/cache/google-gemini-api-pricing-20261128-2026-11-28.md
- /workspace/cache/gemini-3.1-flash-lite-model-2026-11-28.md
- /workspace/cache/google-rate-limits-2026-11-28.md
- /workspace/cache/openai-api-pricing-2026-11-28.md
- /workspace/cache/anthropic-pricing-2026-11-28.md

## 確認した逐語（Gemini 3.1 Flash-Lite / Standard）
- 入力 text/image/video $0.25 ・ audio $0.50
- キャッシュ読出 $0.025 ・ audio $0.05 ・ **保存 $1.00 per 1,000,000 tokens per hour**
- 出力（thinking含む）$1.50 ／ Batch は「50% cost reduction」→ 計算値 $0.125 / $0.75
- Flex / Priority はモデルページで「Supported」だが単価はタブ内で未取得 → 表は「当サイトでは未確認」
- モデルページ: GA / 最新更新 May 2026 / context 1,048,576 / output 65,536 / input text,image,video,audio,PDF / output text
- rate-limits: TPM 10,000,000
- 検索グラウンディング: 月5,000無料（Gemini 3以降で共有）→ $14/1,000、Maps も同様、1日1,500上限

## 同日確認した他社（比較表の根拠）
- Gemini 3.5 Flash-Lite $0.30/$2.50（音声も$0.30）／3.8 Flash $0.75/$3.75（2027-01-01から$1.50/$7.50）／3.1 Pro Preview $2.00/$12.00（200k超$4.00/$18.00）
- Gemini 4 Argon・Carbon $2.00/$10.00（2026-11-30まで、12-01から$4.00/$20.00）
- OpenAI GPT-6 Luna $0.10/$0.50（Flex $0.05/$0.25）
- Anthropic Claude Haiku 5.5 $0.10/$0.50（100k以下）

## 算数チェック
- 3.1 FL vs 3.5 FL: 入力 (0.30-0.25)/0.30 = 16.7% → 「17%安」、出力 (2.50-1.50)/2.50 = 40% → 「40%安」
- vs Gemini 3 Flash Preview $0.50/$3.00 → 半額（両方）
- 円換算 155円: 0.25*155 = 38.75 → 38.8円 / 1.50*155 = 232.5円

## 未処理（持ち越し）
- 課題221: Flex / Priority の単価取得（3.1 と 3.5 の両方）
- 課題220: description の「GPT-5.6 Luna」と本文「GPT-6 Luna」の不整合（凍結中のため本文優先）
- /gemini-3-5-flash-lite/ はページ未作成。12-01 の 2.5 Flash 自動ルーティング開始で需要が付く可能性 → 新規作成を判断
