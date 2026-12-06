"""OGカード台帳（data/og_specs.json）の回帰テスト — 2026-12-06 / OG-SPEC-LEDGER-1206。

なぜ要るか:
    11-17、キービジュアルだけ古いまま公開する事故が起きた。カードは
    `og_specs.json` → SVG → PNG → HTML の `?v=` の4段でできており、
    **どこか1段がずれてもページは普通に 200 を返す**。だから機械で突き合わせる
    （`tools/audit_og_cards.py`）。
    ただし監査そのものが壊れると「ERROR 0」が出続けて誰も気づけない。
    そこで**監査にわざと壊した台帳を食わせて、ちゃんと ERROR を出すこと**まで
    ここで固定する（ガードのガード）。

実行:
    pytest -q tests/test_regression_og_spec.py
    # 台帳を1ページだけ壊して FAIL することを実測する:
    #   python3 - <<'P'  (省略)  → 本日 12-06 の実測ログは notes/ に保存
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

try:                       # pytest が無い環境（Fargate の素の venv）でも走る
    import pytest
except ImportError:        # pragma: no cover
    pytest = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AUDIT = ROOT / "tools" / "audit_og_cards.py"
SITE = Path(os.environ.get("SITE_LOCAL_DIR") or "/tmp/site")
WS = Path(os.environ.get("WORKSPACE_DIR") or "/workspace")
SPECS = WS / "data" / "og_specs.json"

READY = AUDIT.exists() and SPECS.exists() and SITE.is_dir()
if pytest is not None:
    pytestmark = pytest.mark.skipif(
        not READY,
        reason="audit_og_cards.py / og_specs.json / ローカルサイトのどれかが無い",
    )


def _run(specs_path: Path) -> tuple:
    """台帳を差し替えて監査を1回走らせる（サイトと facts は実物）。"""
    cmd = [sys.executable, str(AUDIT), "--site", str(SITE),
           "--workspace", str(WS), "--specs", str(specs_path)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _broken(mutate) -> Path:
    """実物の台帳を1ページだけ壊した一時コピーを作る。"""
    data = json.loads(SPECS.read_text(encoding="utf-8"))
    mutate(data["pages"])
    tmp = Path(tempfile.mkdtemp(prefix="ogspec_")) / "og_specs.json"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return tmp


# ------------------------------------------------------------------ 1. 実物
def test_real_ledger_is_clean():
    """実物の台帳が本文・facts・PNG と一致している（ERROR 0）。

    ここが FAIL したら、**公開されているカードのどれかが台帳か本文とずれている**。
    金額の捏造・日付の焼き込み・?v= の取り残しが入っていないか監査の内訳を見る。
    """
    rc, out = _run(SPECS)
    assert "ERROR: 0" in out, "監査 ERROR > 0:\n" + out[-2000:]
    assert rc == 0, out[-2000:]


# ------------------------------------------------------------------ 2. 検出力
def test_detects_invented_amount():
    """存在しない金額を書いたら ERROR（money-html）で落ちる。"""
    def mutate(pages):
        pages["china-ai/index.html"].setdefault("facts", []).append(
            "$9.99/M input: GLM-5.4 is listed at this price")
    rc, out = _run(_broken(mutate))
    assert rc != 0
    assert "money-html" in out, out[-2000:]


def test_detects_invented_model_name():
    """存在しないモデル名を書いたら ERROR（name-html）で落ちる。"""
    def mutate(pages):
        pages["china-ai/index.html"].setdefault("facts", []).append(
            "GLM-5.9 Ultra: $0.10 / $0.40（per 1M）")
    rc, out = _run(_broken(mutate))
    assert rc != 0
    assert "name-html" in out, out[-2000:]


def test_detects_burned_date():
    """カードに日付・年月を焼いたら ERROR（date-burn）で落ちる。

    12-01 の okamo 判断: 画像は SNS 側のキャッシュに残るので、
    日付を焼くと取り直されなかったときに古い日付が読者に見える。
    """
    for bad in ("2026-12-06 更新", "2026年12月版", "November 2026"):
        def mutate(pages, bad=bad):
            pages["pricing/index.html"].setdefault("facts", []).append(
                bad + ": pricing table summary")
        rc, out = _run(_broken(mutate))
        assert rc != 0, bad
        assert "date-burn" in out, (bad, out[-2000:])


def test_detects_ja_en_pair_gap():
    """日英で片方だけ直したら ERROR（ja-en-pair）で落ちる。"""
    def mutate(pages):
        pages["en/china-ai/index.html"]["facts"] = [
            f for f in pages["en/china-ai/index.html"]["facts"]
            if "Qwen4-Max" not in f]
    rc, out = _run(_broken(mutate))
    assert rc != 0
    assert "ja-en-pair" in out, out[-2000:]


# ------------------------------------------------------------------ 素の実行
def _main() -> int:
    """pytest が無くても `python3 tests/test_regression_og_spec.py` で回せる。"""
    if not READY:
        print("SKIP: 監査スクリプト・台帳・ローカルサイトのどれかが無い")
        return 0
    tests = [(n, o) for n, o in sorted(globals().items())
             if n.startswith("test_") and callable(o)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
        except AssertionError as e:
            failed += 1
            print("FAIL %s\n     %s" % (name, str(e).replace("\n", "\n     ")[:1500]))
        else:
            print("PASS %s" % name)
    print("\n%d passed / %d failed" % (len(tests) - failed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(_main())
