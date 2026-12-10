# DESC-ALIGN-1210（2026-12-10）
- /pricing/・/en/pricing/ の description を表に実在する6モデルへ統一（ja/en 同一集合）。
- title 不変（render の title ゲート wrote 0 / drift 0）。
- live 200・新 description 配信・description内モデル名の表セル欠落0件・日英一致を実測。
- self_check ERROR 0 / 台帳とのズレ 0 / check_facts_consistency ERROR 0 / audit_pages ERROR 0。
- OGカード ja-pricing/en-pricing も同6モデルで描き直し（12-10）。changelog は R5 対応で facts 整理＋再描画。
- GPT税理士レビュー: クリティカル0 / 軽微1（他5モデルの単価は今回の一次情報では未照合＝既存SOTの値。
  次回の価格鮮度チェックで扱う）。
