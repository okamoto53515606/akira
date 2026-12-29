"""2026-12-29 の回帰テスト — Claudeエンジニアを Sonnet 5.6 へ（単価は 5.5 と同額）。

okamo 依頼:
    「claude-sonnet-5-5 は sonnet 5.6 に変更したい（タスク定義は変えた。5.5 はもう使わない）。
     5.6 でも料金おなじかな？」

公式 pricing（platform.claude.com/docs/en/about-claude/pricing・2026-12-29 取得）:
    Claude Sonnet 5.6: 入力 $2 / MTok・出力 $10 / MTok・5m cache write $2.50・
    1h $4・cache hit $0.10（0.05x）。**Sonnet 5.5 と同額**。

このテストが見るもの:
    ① CLAUDE_MODEL_ID の既定値が claude-sonnet-5-6（env が無い環境で退役モデルに落ちない）
    ② claude-sonnet-5-6 が予算テーブルにある（未登録だと DEFAULT 10/50 で5倍に化ける）
    ③ 単価が Sonnet 5.5 と同じ $2/$10
    ④ 予算計上がその単価で行われる（DEFAULT に落ちていない）
    ⑤ 使わなくなった claude-sonnet-5-5 は料金表から消えている
    ⑥ ドキュメント・コメントに 5-5 の残骸が無い（README / main / budget）

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import budget  # noqa: E402
import settings  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


def _src(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- ① 既定値
print("[1] CLAUDE_MODEL_ID の既定値")
src = _src("settings.py")
check("既定値は claude-sonnet-5-6（env 無しでも 5.5 に落ちない）",
      'os.getenv("CLAUDE_MODEL_ID", "claude-sonnet-5-6")' in src)
check("既定値は退役した claude-sonnet-5-5 ではない",
      'os.getenv("CLAUDE_MODEL_ID", "claude-sonnet-5-5")' not in src)
check("この環境の CLAUDE_MODEL_ID も 5-6（env 未設定なら既定値）",
      settings.CLAUDE_MODEL_ID.endswith("claude-sonnet-5-6"),
      settings.CLAUDE_MODEL_ID)

# ---------------------------------------------------------------- ② 単価表
print("[2] 予算テーブル")
price = settings.MODEL_PRICING_USD.get("claude-sonnet-5-6")
check("claude-sonnet-5-6 が単価表にある", price is not None,
      str(sorted(settings.MODEL_PRICING_USD)))
check("単価は Sonnet 5.5 と同じ $2/$10", price == (2.0, 10.0), str(price))
check("claude-sonnet-5-5 は単価表から外した（もう使わない）",
      "claude-sonnet-5-5" not in settings.MODEL_PRICING_USD,
      str(sorted(settings.MODEL_PRICING_USD)))
check("Akira本体（Fable 5.2）の単価は触っていない",
      settings.MODEL_PRICING_USD.get("claude-fable-5-2") == (8.0, 40.0))

# ---------------------------------------------------------------- ③ 予算計上
print("[3] 予算計上")
cost = budget.estimate_cost_jpy("claude-sonnet-5-6", 1_000_000, 1_000_000)
expected = (2.0 + 10.0) * settings.USD_JPY
unknown = budget.estimate_cost_jpy("no-such-model", 1_000_000, 1_000_000)
check("$2/$10 で計上される（1M in + 1M out = 12 USD）",
      abs(cost - expected) < 0.01, f"{cost} != {expected}")
check("DEFAULT(10/50) に落ちていない（未知モデルの 1/5）",
      abs(cost * 5 - unknown) < 0.01, f"cost={cost} unknown={unknown}")
check("Sonnet 5.5 の ID は未知モデル扱いになる（誤って旧単価で引けない）",
      settings.MODEL_PRICING_USD.get("claude-sonnet-5-5") is None)

# ---------------------------------------------------------------- ④ コメント/README
print("[4] 残骸チェック")
check("README のモデル表が claude-sonnet-5-6",
      "| Claudeエンジニア | `claude-sonnet-5-6`" in _src("README.md"))
check("README に claude-sonnet-5-5 が残っていない",
      "claude-sonnet-5-5" not in _src("README.md"))
check("main.py の節約モードのコメントが 5-6",
      "claude-sonnet-5-6" in _src("main.py") and "claude-sonnet-5-5" not in _src("main.py"))
check("budget.py に 5-5 が残っていない", "claude-sonnet-5-5" not in _src("budget.py"))

print()
print(f"PASS {len(PASS)} / FAIL {len(FAIL)}")
if FAIL:
    print("FAILED:", FAIL)
    sys.exit(1)
print("ALL PASS")
