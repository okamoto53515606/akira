"""2026-12-06(b) の回帰テスト — Gemini子育てママの頭脳を Qwen Cloud へ切替。

okamo 依頼:
    「Gemini側にも実績不振（S10のOCR誤読、指摘の空振り）はあるので、Qwen切替を。
     画像生成は今のままNano BananaでOK（実質使っていない）。予算テーブル定義も含めて。
     QWEN_CLOUD_API_KEY は Secrets Manager に入れる。GEMINI_API_KEY は消さない。」

このテストが見るもの:
  ① Qwen の単価が予算テーブルに入っている（未登録だと DEFAULT 10/50 で数十倍に化ける）
  ② 予算計上が Qwen の単価で行われる（Gemini の単価で計上していない）
  ③ strands の OpenAIModel に base_url / model_id / thinking無効化 / max_tokens が載る
  ④ ask_gemini_mother が「実際に載ったモデルID」を予算計上に渡す（配線）
  ⑤ Qwen の初期化に失敗したら Gemini で続行する（日次ランを落とさない）
  ⑥ 画像生成は Gemini（Nano Banana）のまま触っていない
  ⑦ `sk-ws-` 形式のキーが伏字の対象になっている

ネットワーク・AWS・LLM は使わない。
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import budget  # noqa: E402
import main  # noqa: E402
import prompts  # noqa: E402
import redact_rules  # noqa: E402
import settings  # noqa: E402
import tools  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS " if cond else "  FAIL ") + name +
          (("  <- " + detail) if (detail and not cond) else ""))


def _src(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------- ① 単価表
print("[1] 予算テーブル")
price = settings.MODEL_PRICING_USD.get("qwen4-35b-a3b")
check("qwen4-35b-a3b が単価表にある", price is not None, str(list(settings.MODEL_PRICING_USD)))
check("単価が $0.06/$0.36", price == (0.06, 0.36), str(price))
check("Gemini の単価も残っている（画像/フォールバック用）",
      settings.MODEL_PRICING_USD.get("gemini-3.8-flash") is not None)
check("画像モデル（Nano Banana 2.1）の単価も残っている",
      settings.MODEL_PRICING_USD.get("gemini-nano-banana-2.1") is not None)

# ---------------------------------------------------------------- ② 予算計上
print("[2] 予算計上")
qwen_cost = budget.estimate_cost_jpy("qwen4-35b-a3b", 1_000_000, 0)
gem_cost = budget.estimate_cost_jpy("gemini-3.8-flash", 1_000_000, 0)
unknown_cost = budget.estimate_cost_jpy("no-such-model", 1_000_000, 0)
expected_qwen = 0.06 * settings.USD_JPY
check("Qwen は $0.06/1M で計上される",
      abs(qwen_cost - expected_qwen) < 0.01, f"{qwen_cost} != {expected_qwen}")
check("DEFAULT(10/50) に落ちていない", qwen_cost < unknown_cost / 10,
      f"qwen={qwen_cost} unknown={unknown_cost}")
check("Gemini より安い（切替の意味がある）", qwen_cost < gem_cost,
      f"qwen={qwen_cost} gemini={gem_cost}")

# ---------------------------------------------------------------- ③ モデル生成
print("[3] Qwen モデルの生成")
os.environ["QWEN_CLOUD_API_KEY"] = "sk-ws-DUMMY-DUMMY-DUMMY-DUMMY"
main.QWEN_ENABLE_THINKING = False
main.QWEN_MAX_TOKENS = 8192
model = main._create_qwen_model()
from strands.models.openai import OpenAIModel  # noqa: E402

check("OpenAIModel（OpenAI互換）で作られる", isinstance(model, OpenAIModel), type(model).__name__)
check("model_id が qwen4-35b-a3b", model.config["model_id"] == "qwen4-35b-a3b",
      str(model.config["model_id"]))
resolved = model._resolve_client_args()
check("base_url が OpenAI互換エンドポイント",
      "/compatible-mode/v1" in str(resolved.get("base_url")), str(resolved.get("base_url")))
check("Region は Singapore（無料枠が付く唯一のリージョン）",
      "ap-southeast-1" in settings.QWEN_BASE_URL, settings.QWEN_BASE_URL)
params = model.config["params"]
check("max_tokens を渡している", params.get("max_tokens") == 8192, str(params))
check("thinking を無効化している（既定ONのため必須）",
      params.get("extra_body", {}).get("enable_thinking") is False, str(params))

# ---------------------------------------------------------------- ④ 配線
print("[4] 配線")
main_src = _src("main.py")
ask_block = main_src.split("def ask_gemini_mother", 1)[1].split("def ", 1)[0]
check("ask_gemini_mother が実効モデルIDで記録する",
      "_gemini_agent_model_id()" in ask_block and "GEMINI_MODEL_ID," not in ask_block,
      ask_block[:200])
check("_create_models が切替関数を通す",
      '"gemini": _create_gemini_or_qwen_model()' in main_src)
check("Akira本体/エンジニアのモデル生成は変えていない",
      "models[\"gemini\"]" in main_src and "AKIRA_USE_DEEPSEEK" in main_src)
llm_test_block = main_src.split("def run_llm_test", 1)[1].split("def main", 1)[0]
check("--test-llm が Secrets を読んでから実モデルを確かめる",
      "load_secrets_into_env()" in llm_test_block
      and "_create_gemini_or_qwen_model()" in llm_test_block, llm_test_block[:200])
check("--test-llm のフラグが argparse にある",
      "\"--test-llm\"" in main_src and "args.test_llm" in main_src)

# ---------------------------------------------------------------- ⑤ フォールバック
print("[5] フォールバック（設定ミスで日次ランを落とさない）")
from strands.models.gemini import GeminiModel  # noqa: E402

saved = os.environ.get("QWEN_CLOUD_API_KEY")
os.environ["QWEN_CLOUD_API_KEY"] = ""
main.GEMINI_USE_QWEN = True
main._created_gemini_agent_model_id = None
os.environ.setdefault("GEMINI_API_KEY", "dummy-gemini-key")
fb = main._create_gemini_or_qwen_model()
check("キー未設定なら GeminiModel に落ちる", isinstance(fb, GeminiModel), type(fb).__name__)
check("予算計上も実際に載ったモデル（Gemini）になる",
      main._gemini_agent_model_id() == settings.GEMINI_MODEL_ID,
      main._gemini_agent_model_id())
if saved is not None:
    os.environ["QWEN_CLOUD_API_KEY"] = saved
main.GEMINI_USE_QWEN = settings.GEMINI_USE_QWEN
main._created_gemini_agent_model_id = settings.QWEN_MODEL_ID

# ---------------------------------------------------------------- ⑥ 画像生成
print("[6] 画像生成は Gemini のまま")
check("IMAGE_MODEL_ID は Nano Banana",
      settings.IMAGE_MODEL_ID == "gemini-nano-banana-2.1", settings.IMAGE_MODEL_ID)
tools_src = _src("tools.py")
img_block = tools_src.split("def generate_and_publish_image", 1)[1][:2500]
check("画像生成は google-genai + IMAGE_MODEL_ID のまま",
      "IMAGE_MODEL_ID" in img_block and "genai" in img_block)
check("画像生成に Qwen が混ざっていない",
      "qwen" not in img_block.lower() and "QWEN" not in img_block)
import inspect  # noqa: E402

check("GEMINI_API_KEY を消していない（Secrets の必須キーのまま）",
      "GEMINI_API_KEY" in inspect.getsource(settings.load_secrets_into_env)
      and "GEMINI_API_KEY" in _src("tools.py"))

# ---------------------------------------------------------------- ⑦ 伏字
print("[7] 伏字")
dummy_key = "sk-ws-" + "A" * 24
check("sk-ws- 形式のキーが伏字になる",
      dummy_key not in redact_rules.redact("key=" + dummy_key), redact_rules.redact("key=" + dummy_key))

# ---------------------------------------------------------------- ⑧ プロンプト
print("[8] プロンプト")
check("人格名は維持（依頼・ログ・受領書の互換）",
      "Gemini子育てママ" in prompts.GEMINI_MOTHER_PROMPT)
check("Qwen で動いていることを本人に伝えている",
      "qwen4-35b-a3b" in prompts.GEMINI_MOTHER_PROMPT)
check("S10（OGカードのOCR判定をしない）が残っている",
      "S10" in prompts.GEMINI_MOTHER_PROMPT and "読み取って判定してはいけない" in prompts.GEMINI_MOTHER_PROMPT)

print()
print("=" * 60)
print(f"PASS {len(PASS)} / FAIL {len(FAIL)}")
if FAIL:
    print("FAILED:", FAIL)
    sys.exit(1)
