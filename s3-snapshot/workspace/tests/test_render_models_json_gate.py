#!/usr/bin/env python3
"""回帰テスト: render_site.render_models_json が shown_on ゲートを持つか（課題199 / 2026-11-28）。

決定事項: 業種別構成（for Healthcare / for Law 等）は台帳に独立IDで持つが、
計算機には入れない。台帳の shown_on に "calculator" が無いモデルは
/data/models.json に入ってはいけない。既存行に紛れ込んでいた場合も落とす。

壊れた入力 = 台帳の shown_on から "calculator" を外したモデル。
2026-11-28 に修正前の実装（notes/backup-20261128/render_site.py.bak）で
ケース1・ケース2 が FAIL することを実測済み。

使い方:
    python3 tests/test_render_models_json_gate.py [render_site.py のパス]
終了コード 0=合格 / 1=不合格
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "render_site.py"


def load_render_site(path=None):
    path = Path(path or TOOLS)
    loader = importlib.machinery.SourceFileLoader("render_site_under_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rec(mid, name, shown_on, inp=1.0, out=2.0):
    return {
        "id": mid,
        "names": {"ja": name, "en": name},
        "provider": "OpenAI",
        "released": "2026-11-16",
        "status": "ga",
        "price": {"name": name, "input": inp, "output": out, "label": "OpenAI",
                  "provider": "openai", "note_ja": "", "note_en": ""},
        "shown_on": shown_on,
        "events": [],
    }


def run_case(rs, rows, ledger):
    """一時サイトで render_models_json を1回走らせ、書き出た models の名前一覧を返す。"""
    tmp = Path(tempfile.mkdtemp(prefix="models-gate-"))
    (tmp / "data").mkdir(parents=True)
    (tmp / "data" / "models.json").write_text(
        json.dumps({"updated": "2026-01-01", "source": "test", "models": rows,
                    "fx": {"usd_jpy": 155, "source": "test"}},
                   ensure_ascii=False, indent=1),
        encoding="utf-8")
    rs.render_models_json(tmp, {"models": ledger, "fx": {"usd_jpy": 155.0}})
    out = json.loads((tmp / "data" / "models.json").read_text(encoding="utf-8"))
    return [r["name"] for r in out.get("models", [])]


def main() -> int:
    # 引数で別実装（修正前のバックアップ等）を指定できる。壊れた入力で鳴るかの実測用。
    rs = load_render_site(sys.argv[1] if len(sys.argv) > 1 else None)
    fails = []

    # ケース1: 既存行に「calculator を外したモデル」が既に紛れ込んでいる（11-26 の実況）。
    ledger = {
        "model-a": rec("model-a", "Model A", ["pricing", "calculator"]),
        "gpt-6.2-astra-healthcare": rec("gpt-6.2-astra-healthcare",
                                        "GPT-6.2 Astra for Healthcare", ["pricing"]),
    }
    got = run_case(rs, [{"name": "Model A", "provider": "openai", "label": "OpenAI",
                         "input": 1.0, "output": 2.0},
                        {"name": "GPT-6.2 Astra for Healthcare", "provider": "openai",
                         "label": "OpenAI", "input": 8.0, "output": 40.0}], ledger)
    if "GPT-6.2 Astra for Healthcare" in got:
        fails.append("case1: 既存行に残った（台帳は calculator 無しなのに models.json から落ちない）")
    if "Model A" not in got:
        fails.append("case1: 正当な行（calculator あり）が消えた")

    # ケース2: 台帳から新規追加する側も同じ規則で弾く。
    ledger2 = {
        "model-a": rec("model-a", "Model A", ["pricing", "calculator"]),
        "gpt-6.2-sol-healthcare": rec("gpt-6.2-sol-healthcare",
                                      "GPT-6.2 Sol for Healthcare", ["pricing"]),
    }
    got2 = run_case(rs, [], ledger2)
    if "GPT-6.2 Sol for Healthcare" in got2:
        fails.append("case2: 新規追加時に calculator 無しのモデルを入れた")
    if "Model A" not in got2:
        fails.append("case2: 正当な新規行（calculator あり）が入らなかった")

    # ケース3: 台帳に載っていない過去版の行は消さない。
    got3 = run_case(rs, [{"name": "Old Legacy Model", "provider": "openai",
                          "label": "OpenAI", "input": 9.0, "output": 9.0}],
                    {"model-a": rec("model-a", "Model A", ["pricing", "calculator"])})
    if "Old Legacy Model" not in got3:
        fails.append("case3: 台帳に無い過去版の行を消した（消してはいけない）")

    if fails:
        print("FAIL: render_models_json の shown_on ゲート")
        for f in fails:
            print("  -", f)
        return 1
    print("PASS: render_models_json の shown_on ゲート（3ケース）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
