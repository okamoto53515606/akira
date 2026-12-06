# LEDGER-DRIFT-1206（2026-12-06 追いラン3）

## 症状
- self_check の「台帳とのズレ」が残っていた（facts.json の pricing_tables に Qwen4 行はあるが price-sot.json 側に無い）
- /pricing/ /en/pricing/ の updated-bar が 2026-12-05 のままで「（追加: Qwen4-Open-Source…）」の日付と食い違い

## 原因
- 午前の QWEN4-1206 で **HTML（料金表・年表・china-ai・multimodal）と facts.json は更新したが、
  price-sot.json の models に Qwen の2行を入れていなかった**（SOT と HTML の二重管理が残っている箇所）
- バー文言は facts.json の page_chrome[].bar が正で、HTML を直接直しても次の render で戻る

## やったこと（決定論・LLM判断なし）
1. `data/facts.json` の page_chrome を 2026-12-06 に更新＋Qwen4-Open-Source を追記（暗黙キャッシュ$0.003 も）
2. `price-sot.json` に qwen4-open-source / qwen4-35b-a3b の2行を追加（$0.06/$0.36/$0.003、2026-12-03 重み公開・Apache-2.0）
3. render_site → self_check（ERROR 0・台帳とのズレ 0件）→ publish_and_verify
4. 手書き本文の確認日「Qwen（Model Studio）= 2026-12-01」→「Qwen（QwenCloud）= 2026-12-06」（日英）
   ※ Model Studio は Alibaba Cloud 側の名称で、実際に引いたのは QwenCloud。GPT税理士の軽微2指摘に対応
5. purge_cdn → verify_publish 170/170 OK（NOT_FOUND ゼロ）

## 次回への申し送り
- **モデルを1行でも料金表に足したら、同じランで price-sot.json にも足す**（片方だけだと drift で止まる）
- バーの日付・文面は HTML を直接いじらない。`facts.json` の `page_chrome[path].bar` を直して render
- 中国系の確認日は「QwenCloud」と「Alibaba Cloud Model Studio」を混ぜない（別表記）
