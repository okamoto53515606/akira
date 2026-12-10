# 2026-12-11 /workspace/data/og_specs.json は「編集と描画を同一プロセスで」

## 症状
- shell の python で og_specs.json の facts を書き換え → make_og_cards ツールを呼ぶと
  「画素が変わっていない／as_of 据え置き（facts を直してから描き直せ）」で**新ファクトが焼かれない**。
- 直後にファイルを見ると、facts は**元の Qwen4 の行に戻っていた**（書き込みが巻き戻る）。
  generated / digest も実行ごとに 12-03↔12-08 と揺れた。

## 結論（回避策）
ツール呼び出し境界で /workspace の og_specs.json が同期され、shell 側の単独書き込みは
make_og_cards（別プロセス）からは見えないことがある。
→ **facts の書き換えと `_make_og_cards_impl(paths=...)` の実行を1本の python で行う**:

```
python3 - <<'PY'
import json, importlib.util
p="data/og_specs.json"; d=json.load(open(p,encoding="utf-8"))
d["pages"]["timeline/index.html"]["facts"]=[...]
json.dump(d,open(p,"w",encoding="utf-8"),ensure_ascii=False,indent=1)
spec=importlib.util.spec_from_file_location("moc","tools/make_og_cards.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
print(m._make_og_cards_impl(paths="timeline"))
PY
```
これで as_of が本文の dateModified まで進み、burned に新ファクトが入るのを確認できる。

## 確認は burned を見る
`pages[k]["burned"]` に**実際に焼いた文字列**が残る。PNGのサイズが変わったか（59772 / 50534 bytes）と
`audit_og_cards` の「10) 台帳文面 × SVGの文字 不一致 0」で担保する。
