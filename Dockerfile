# Akira — Fargate batch container
# Python 3.12 + Node.js (Brave Search MCP) + uv (analytics-mcp を uvx で実行)

FROM python:3.12-slim

# Node.js 22.x (npx for Brave Search MCP stdio)
# libcairo2: OGカードの SVG→PNG ラスタライズ（cairosvg）に必要（2026-12-05）
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl libcairo2 && \
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && \
    apt-get install -y --no-install-recommends nodejs && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# uv / uvx (GA4 analytics-mcp 用)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# MCP Toolbox (BigQuery MCP 用)
RUN curl -fL https://storage.googleapis.com/genai-toolbox/v0.10.0/linux/amd64/toolbox -o /usr/local/bin/toolbox && \
    chmod +x /usr/local/bin/toolbox

# 日本語フォントを**焼き込む**（2026-11-15）。
# slim イメージにはフォントが1つも無く、OG画像スクリプトが毎回 Noto を
# ネットから落として凌いでいた（実行のたび9.1MB・URLが死ぬと全滅）。
# ここで1回だけ入れておけば、実行時はネットワークに出ない。
# ライセンス: Noto は SIL OFL 1.1（同梱・再配布可）。
# 2026-12-05: OGカードは **SVG 原本 → cairosvg で PNG**。cairo/fontconfig は
# /tmp を走査しないため、og_card._prepare_fontconfig() が fonts.conf を書いて
# FONTCONFIG_FILE を差す（コンテナ側で追加設定は不要）。
RUN mkdir -p /tmp/ogfonts && \
    curl -fsSL https://raw.githubusercontent.com/googlefonts/noto-cjk/main/Sans/SubsetOTF/JP/NotoSansJP-Bold.otf \
      -o /tmp/ogfonts/NotoSansJP-Bold.otf && \
    curl -fsSL https://raw.githubusercontent.com/googlefonts/noto-cjk/main/Sans/SubsetOTF/JP/NotoSansJP-Regular.otf \
      -o /tmp/ogfonts/NotoSansJP-Regular.otf && \
    ls -l /tmp/ogfonts

WORKDIR /app

# 依存インストール（uv.lock で再現性を担保）
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# アプリケーションコード
COPY main.py settings.py budget.py config_store.py tools.py prompts.py report.py trace_store.py ./
# 出力の伏字（2026-11-28 追加）
COPY output_guard.py redact_rules.py ./
# ページ監査（page_audit）とOGカード生成（og_card）: 2026-11-17 追加
COPY page_audit.py og_card.py platform_watch.py ./
# 日報の共通CSS・favicon・apple-touch-icon（2026-11-21 追加）
COPY report_assets/ ./report_assets/
COPY gcp-workload-config-template.json ./

# 全モジュールのimport検品（2026-09-27 追加）。
# prompts.py は f-string で書かれているため、プロンプト本文に { } を書くと置換フィールドと
# 解釈されて **import時に ValueError** になり、タスクが起動直後にクラッシュする
# （2026-09-27に実際に踏みかけた。import tools だけの検品では見逃す）。
# ここで落とせば「壊れたイメージをビルド・push する」事故を防げる。
# ※ ENV PATH の設定より前に置いているため、venv の python を絶対パスで呼ぶ
RUN /app/.venv/bin/python -c "import budget, config_store, prompts, report, settings, tools, main, page_audit, og_card, trace_store, platform_watch"
# 出力の伏字（2026-11-28 追加）。trace_store.redact を使うので一緒に検品する。
# 伏字の定義本体（redact_rules）もコンテナに必要（trace_store が import する）。
RUN /app/.venv/bin/python -c "import redact_rules, output_guard; print('redact ok')"

# npx の Brave Search MCP と Firecrawl MCP を事前キャッシュ
RUN npx -y @brave/brave-search-mcp-server --help 2>/dev/null || true
RUN npx -y firecrawl-mcp --help 2>/dev/null || true

# 2026-11-28: 標準出力をブロックバッファしない。
# 既定のままだと strands の callback（"Tool #N:" や独白）が最後にまとめて
# 吐かれ、CloudWatch 上で**日報公開より後に独白が並ぶ**（時系列が読めない）。
# 同日は更に stdout のバッファが満杯で
# `BlockingIOError: [Errno 11] write could not complete without blocking` が
# logging.emit の中で起き、ワークスペース保存の行が1件**失われた**。

ENV PATH="/app/.venv/bin:$PATH" \
    GCP_WORKLOAD_IDENTITY_TEMPLATE="/app/gcp-workload-config-template.json" \
    BYPASS_TOOL_CONSENT=true \
    PYTHONUNBUFFERED=1

# APIキーは実行時にSecrets Managerから取得（イメージに含めない）
ENTRYPOINT ["python", "main.py"]
