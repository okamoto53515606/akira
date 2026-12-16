# tools.py — Akira / 3AI が使う @tool 群
#
# - サイト公開系: S3への書き込み + CloudFront invalidation
# - 画像生成: Gemini Developer API（google-genai + GEMINI_API_KEY）で gemini-nano-banana-2.1 を呼ぶ
#   ※Vertex AI / Workload Identity ではない（WIはGA4・BigQuery MCP専用。混同しないこと）
# - 予算系: 予算状況の確認
# - 自己改善系: システムプロンプト/skillsの書き換え（翌日起動時に反映）

import hashlib
import json
import logging
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

import boto3
from strands import tool

import budget
import config_store
from settings import (
    AWS_REGION,
    CONFIG_TABLE,
    IMAGE_MODEL_ID,
    JST,
    LLM_DIST_ID,
    LLM_SITE_BUCKET,
    LLM_SITE_URL,
    WORKSPACE_BUCKET,
    WORKSPACE_LOCAL_DIR,
    WORKSPACE_MAX_FILE_BYTES,
    WORKSPACE_MAX_TOTAL_BYTES,
    WORKSPACE_TOOLS_MAX,
)

_invalidation_paths: list[str] = []  # 実行終盤にまとめてinvalidation

# 直前の load_workspace_tools() で「@tool を持っているのに読めなかった」ファイル。
# CLIスクリプト（@tool を持たない）は入れない（2026-11-28）。
_WORKSPACE_TOOL_SKIPS: list[dict] = []

logger = logging.getLogger("akira.tools")

# サイト全体をローカルに展開する作業フォルダ。タスク開始時に run_daily が S3 から全件DLする。
SITE_LOCAL_DIR = os.getenv("SITE_LOCAL_DIR", "/tmp/site")


def _is_skipped_upload_name(name: str) -> bool:
    """公開対象から除外する作業ゴミ（editorの自動バックアップ等）。"""
    return name.endswith(".bak") or name.endswith(".BAK")


def _content_type(path: str) -> str:
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    return {
        "html": "text/html; charset=utf-8",
        "css": "text/css; charset=utf-8",
        "js": "application/javascript; charset=utf-8",
        "json": "application/json; charset=utf-8",
        "xml": "application/xml; charset=utf-8",
        "txt": "text/plain; charset=utf-8",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
        "svg": "image/svg+xml",
        "ico": "image/x-icon",
    }.get(ext, "application/octet-stream")


def _cache_control(path: str) -> str:
    """キャッシュの寿命を**明示**する（2026-11-17 追加）。

    なぜ:
        これまで Cache-Control を付けていなかったため、CloudFront は既定TTL
        （24時間）、ブラウザは「Last-Modified からの推測」でキャッシュしていた。
        その結果、OGカードを差し替えても「古い画像のまま」になった（11-17 指摘）。
        CDNのinvalidationは打てるが、**ブラウザ側は揃わない**。

    方針:
        HTML は短命（5分）＋再検証。画像/CSSは1時間。
        加えて OGカードはURLに `?v=<生成日>` を付ける（og_card.py --wire）ので、
        そもそもURLが変わる。
    """
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if ext == "html":
        return "public, max-age=300, must-revalidate"
    if ext in ("css", "js", "png", "jpg", "jpeg", "webp", "svg", "ico"):
        return "public, max-age=3600"
    if ext == "xml":
        return "public, max-age=600"
    return "public, max-age=300"


# --- 公開データの契約（2026-09-27 追加）--------------------------------------------
# 背景: 計算機の実行時データ /data/models.json（models は配列）を、ワークスペースの
# 料金SOT（models はオブジェクト）で上書きし、/calculator/・/en/calculator/ が
# 全滅した。既存の公開ゲートはこれを検出できなかった:
#   check_site_pages = HTMLのみ（JSONは対象外） / verify_publish = MD5一致のみ
#   verify_price_consistency = HTML本文の退役単価のみ
# 対策: 公開ツール側でデータ契約を検証し、違反するファイルはアップロード自体を拒否する。
# エージェントの判断に依存せず、物理的にサイトへ通らない層を作るのが目的。
DATA_MODELS_KEY = "data/models.json"
MODELS_REQUIRED_FIELDS = ("name", "provider", "label", "input", "output")
MODELS_MIN_ROWS = 10  # 実データは38行。桁違いの縮小（取り違え・切り詰め）を検知する下限
# 計算機の円換算レート（2026-11-22 追加）。
# 背景: 2026-11-15 に計算機の為替入力を「HTMLの固定値」から「data/models.json の
# fx.usd_jpy」へ移したが、render_site は models.json に fx を書いていなかった。
# そのため入力欄が空のまま → f=0 → **参考円換算が全行 ¥0** という静かな故障が
# 7日間続いた（ページはHTTP 200・表も出る・既存ゲートは全部緑）。
# 対策は3段: ①models.json に fx を必ず持たせる（描画側）②契約違反なら公開させない
# ③公開中に欠けていたら決定論的に修復する（repair_calculator_fx）。
CALC_FX_DEFAULT = 155.0  # サイト全体のルール（1ドル=155円固定）。台帳 facts.fx が正
CALC_FX_KEY = "fx"
CALC_FX_FIELD = "usd_jpy"
# 業種別構成（for Law / for Healthcare など）は**料金表と年表にだけ**載せ、
# 計算機には入れない（2026-11-26 の決定）。
# なぜコードに書くか（2026-11-28）:
#   11-26 は決定を文章（lessons / site_plan）に書いただけだった。台帳の
#   `shown_on` には `calculator` が残り、11-28 のランで healthcare 2件が
#   計算機データに混入した（59→61）。しかも描画の `write_back_shown_on` が
#   「計算機に載っている」ことを根拠に `calculator` を**逆流**させ、除外設定
#   そのものを消していた。文章の決定は、データにもゲートにも書かないと効かない。
# 増やすときはここに足す（描画側の除外と二重にする＝片方が壊れても止まる）。
CALC_EXCLUDED_NAME_PATTERNS = ("for law", "for healthcare")
BASELINE_MODELS_PATH = os.path.join(WORKSPACE_LOCAL_DIR, "data", "calculator-models.json")
_SOT_MARKERS = ("schema_note", "stale_price_patterns", "stale_policy")

# --- timeline の整合ゲート（2026-11-14 追加）------------------------------------
# 背景: /timeline/ に新規エントリを末尾追記する運用で日付降順が崩れ、`2026-10` という
# 不正な日付が日英に入り、/en/timeline/ は凍結中に5件欠けたまま公開された。どれも
# HTTP 200 で本文も読めるため、既存の公開ゲート（HTML構造・日付）をすり抜けた。
# 対策: 公開直前に並び順・日付形式・日英のエントリ一致を機械検査し、違反したら
# timeline の2ファイルだけアップロードしない（他のページは止めない）。
TIMELINE_KEYS = ("timeline/index.html", "en/timeline/index.html")
_TL_ART_RE = re.compile(r'<article class="tl-item[^"]*" id="([^"]+)">.*?</article>', re.S)
_TL_DATE_RE = re.compile(r'<div class="tl-date">([0-9-]+)')


def _timeline_integrity_errors(site_dir: str) -> list[str]:
    """timeline の並び順・日付形式・id重複・日英一致を検査する（読取のみ）。"""
    errors: list[str] = []
    parsed: dict[str, dict[str, str]] = {}
    for rel in TIMELINE_KEYS:
        path = os.path.join(site_dir, rel)
        if not os.path.exists(path):
            errors.append("%s: ファイルがありません" % rel)
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                html = fh.read()
        except OSError as e:
            errors.append("%s: 読めません: %s" % (rel, e))
            continue
        entries: dict[str, str] = {}
        for m in _TL_ART_RE.finditer(html):
            aid = m.group(1)
            d = _TL_DATE_RE.search(m.group(0))
            entries[aid] = d.group(1) if d else ""
        if not entries:
            errors.append("%s: エントリを1件も検出できません" % rel)
            continue
        bad = sorted({d for d in entries.values() if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or "")})
        if bad:
            errors.append("%s: YYYY-MM-DD でない日付 %d件: %s" % (rel, len(bad), ", ".join(bad[:5])))
        order = [d for d in entries.values() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or "")]
        if order != sorted(order, reverse=True):
            errors.append("%s: 日付降順ではありません（新しい順に並べてください）" % rel)
        if len(entries) != len(set(entries)):
            errors.append("%s: id が重複しています" % rel)
        parsed[rel] = entries
    if len(parsed) == 2:
        a, b = (set(parsed[k]) for k in TIMELINE_KEYS)
        if a != b:
            only_ja = sorted(a - b)
            only_en = sorted(b - a)
            errors.append("ja と en のエントリが一致しません（ja のみ %d件: %s / en のみ %d件: %s）"
                          % (len(only_ja), ",".join(only_ja[:5]), len(only_en), ",".join(only_en[:5])))
    return errors


def _looks_like_price_sot(payload: dict) -> bool:
    """ワークスペース側の料金SOT（真実データ）の形かどうか。"""
    return any(k in payload for k in _SOT_MARKERS)


def validate_calculator_models(payload: object) -> list[str]:
    """計算機用 data/models.json の契約を検証し、違反理由のリストを返す（空＝合格）。"""
    if not isinstance(payload, dict):
        return ["トップレベルがオブジェクトではありません: %s" % type(payload).__name__]
    errors: list[str] = []
    if _looks_like_price_sot(payload):
        errors.append(
            "料金SOT（ワークスペースの真実データ）を公開しようとしています。"
            "サイトの data/models.json は計算機専用で、models は配列である必要があります"
        )
    models = payload.get("models")
    if isinstance(models, dict):
        errors.append("models がオブジェクトです（計算機は配列を要求）")
        return errors
    if not isinstance(models, list):
        errors.append("models が配列ではありません: %s" % type(models).__name__)
        return errors
    if len(models) < MODELS_MIN_ROWS:
        errors.append("models の行数が少なすぎます: %d < %d" % (len(models), MODELS_MIN_ROWS))
    # fx（円換算レート）は計算機の表示に直結する。欠けると全行が ¥0 になる（2026-11-22）。
    fx = payload.get(CALC_FX_KEY)
    rate = fx.get(CALC_FX_FIELD) if isinstance(fx, dict) else None
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
        errors.append(
            "fx.%s が正の数値ではありません: %r（計算機の参考円換算が全行¥0になる。"
            "台帳 facts.fx から描画すること）" % (CALC_FX_FIELD, rate)
        )
    for i, m in enumerate(models):
        if not isinstance(m, dict):
            errors.append("models[%d] がオブジェクトではありません" % i)
            continue
        missing = [f for f in MODELS_REQUIRED_FIELDS if f not in m]
        if missing:
            errors.append("models[%d] に必須キーがありません: %s" % (i, ",".join(missing)))
        if not isinstance(m.get("provider"), str) or not m.get("provider"):
            errors.append("models[%d].provider が空です" % i)
        # 業種別構成は計算機に入れない（2026-11-26 の決定をここで物理的に止める）。
        _low = str(m.get("name") or "").lower()
        _deny = [p for p in CALC_EXCLUDED_NAME_PATTERNS if p in _low]
        if _deny:
            errors.append(
                "models[%d].name=%r は業種別構成（%s）。料金表・年表にだけ載せ、"
                "計算機には入れない決定（2026-11-26）"
                % (i, m.get("name"), _deny[0])
            )
        for field in ("input", "output"):
            v = m.get(field)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
                errors.append("models[%d].%s が正の数値ではありません: %r" % (i, field, v))
    return errors


def _site_data_errors(key: str, data: bytes) -> list[str]:
    """S3キーに応じたデータ契約を検証する（対象外のキーは空リスト）。"""
    if key != DATA_MODELS_KEY:
        return []
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return ["JSONとして読み込めません: %s" % e]
    return validate_calculator_models(payload)


def _save_models_baseline(data: bytes) -> str | None:
    """契約合格した計算機データをワークスペースへベースラインとして保存する（修復の原資）。

    公開ゲートを通過した内容だけがここに入る＝自動的に「最後に公開した正常版」になる。
    """
    try:
        os.makedirs(os.path.dirname(BASELINE_MODELS_PATH), exist_ok=True)
        tmp = BASELINE_MODELS_PATH + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, BASELINE_MODELS_PATH)
        return BASELINE_MODELS_PATH
    except OSError:
        return None


def _gate_data_file(rel: str, local_path: str) -> tuple[bytes | None, list[str]]:
    """公開直前のデータ契約チェック（data/models.json だけが対象）。

    戻り値: (検査済みのバイト列, 違反リスト)。対象外のキーは (None, [])。

    なぜ（2026-11-28）:
        公開経路が4本ある（`publish_file_to_site` / `site_upload` /
        `repair_calculator_fx` / `publish_and_verify`）のに、契約ゲートと
        ベースライン保存は**最初の3本にしか無かった**。
        11-28 のランは Akira が `publish_and_verify` で data/models.json を
        公開したため、
          ① 壊れた計算機データを止める物理防御の外側を通った
          ② 「最後に公開した正常版」（修復の原資）が 59行・
             `GPT-6.2 Astra for Law` 入りの**旧版のまま**残った
        実測: ベースラインは同日 05:22:46 に公開した59行版とバイト一致。
        つまり次に計算機データが壊れたら、自動復元で Law 行が**復活する**。
    経路ごとに書くと、また1本増えたときに同じ穴が開く。ここに1本化する。
    """
    if rel != DATA_MODELS_KEY:
        return None, []
    try:
        with open(local_path, "rb") as fh:
            body = fh.read()
    except OSError as e:
        return None, ["読み込み失敗: %s" % e]
    return body, _site_data_errors(rel, body)


@tool
def publish_file_to_site(path: str, content: str) -> dict:
    """llm.okamomedia.tokyo のサイトにテキストファイル（HTML/CSS/JS/JSON等）を公開する。

    Args:
        path: サイト内パス（例: "index.html", "pricing/index.html", "assets/style.css"）
        content: ファイルの中身（テキスト）

    Returns:
        dict: status, url
    """
    path = path.lstrip("/")
    body = content.encode("utf-8")
    errors = _site_data_errors(path, body)
    if errors:
        return {
            "status": "rejected",
            "path": path,
            "reason": "データ契約に違反するため公開を拒否しました（サイトを壊す恐れ）",
            "errors": errors,
        }
    s3 = boto3.client("s3", region_name=AWS_REGION)
    s3.put_object(
        Bucket=LLM_SITE_BUCKET,
        Key=path,
        Body=body,
        ContentType=_content_type(path),
        CacheControl=_cache_control(path),
    )
    _invalidation_paths.append(f"/{path}")
    if path == DATA_MODELS_KEY:
        _save_models_baseline(body)  # 正常版を修復の原資として保管
    return {"status": "published", "url": f"{LLM_SITE_URL}/{path}"}


@tool
def get_site_file(path: str) -> str:
    """公開中サイトのファイル内容を取得する（既存ページの確認・更新用）。

    Args:
        path: サイト内パス（例: "index.html"）

    Returns:
        str: ファイル内容。存在しない場合は "NOT_FOUND: <path>"
    """
    s3 = boto3.client("s3", region_name=AWS_REGION)
    try:
        obj = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=path.lstrip("/"))
        return obj["Body"].read().decode("utf-8")
    except s3.exceptions.NoSuchKey:
        return f"NOT_FOUND: {path}"


@tool
def list_site_files(prefix: str = "") -> list[str]:
    """公開中サイトのファイル一覧を取得する。

    Args:
        prefix: 絞り込みプレフィックス（例: "pricing/"）
    """
    s3 = boto3.client("s3", region_name=AWS_REGION)
    keys = []
    kwargs = {"Bucket": LLM_SITE_BUCKET, "Prefix": prefix.lstrip("/")}
    while True:
        resp = s3.list_objects_v2(**kwargs)
        keys += [o["Key"] for o in resp.get("Contents", [])]
        if not resp.get("IsTruncated"):
            return keys
        kwargs["ContinuationToken"] = resp["NextContinuationToken"]


def _resolve_local_path(rel_or_abs: str) -> str:
    """SITE_LOCAL_DIR 配下の絶対パスへ解決する。範囲外や '..' は拒否。"""
    base = os.path.abspath(SITE_LOCAL_DIR)
    p = os.path.abspath(rel_or_abs if os.path.isabs(rel_or_abs) else os.path.join(base, rel_or_abs))
    if p != base and not p.startswith(base + os.sep):
        raise ValueError(f"path は {base} 配下に限定されています: {rel_or_abs}")
    return p


def download_site(dest_dir: str | None = None) -> dict:
    """S3バケットの全ファイルをローカルの dest_dir にダウンロードする（サイト全体の作業用スナップショット）。

    既存の dest_dir は削除して作り直す（ローカルでの編集内容は失われる点に注意）。
    dest_dir 未指定時は SITE_LOCAL_DIR を使う。
    """
    import shutil

    if dest_dir is None:
        dest_dir = SITE_LOCAL_DIR
    dest_dir = os.path.abspath(dest_dir)
    if dest_dir in ("/", "/tmp", "/app", "/usr", "/home"):
        raise ValueError(f"dest_dir が危険なため拒否します: {dest_dir}")
    if os.path.exists(dest_dir):
        shutil.rmtree(dest_dir)
    os.makedirs(dest_dir, exist_ok=True)

    s3 = boto3.client("s3", region_name=AWS_REGION)
    keys = []
    kwargs = {"Bucket": LLM_SITE_BUCKET}
    while True:
        resp = s3.list_objects_v2(**kwargs)
        keys += [o["Key"] for o in resp.get("Contents", [])]
        if not resp.get("IsTruncated"):
            break
        kwargs["ContinuationToken"] = resp["NextContinuationToken"]

    files = [k for k in keys if not k.endswith("/")]
    for key in files:
        local = os.path.join(dest_dir, key)
        os.makedirs(os.path.dirname(local), exist_ok=True)
        s3.download_file(LLM_SITE_BUCKET, key, local)
    return {"status": "downloaded", "dest_dir": dest_dir, "count": len(files), "files": files}


@tool
def site_download(dest_dir: str | None = None) -> dict:
    """サイト全体をローカル作業フォルダに再ダウンロードする（リセット用）。
    既存のローカル編集は失われるため、編集前にリセットしたい場合のみ使うこと。
    """
    return download_site(dest_dir)


def _facts_consistency_errors(site_dir: str) -> list:
    """台帳とサイトの横断整合（GAなのに単価が無い／計算機に無い等）を検査する。

    tools/check_facts_consistency.py を subprocess で呼ぶ（2026-11-15 追加）。
    「Aページにだけ追加してBページは漏れ」が毎回起きるため、公開を止める側に回す。
    """
    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "check_facts_consistency.py")
    if not os.path.exists(script):
        return []
    try:
        r = subprocess.run([sys.executable, script, site_dir, WORKSPACE_LOCAL_DIR],
                           capture_output=True, text=True, timeout=180)
    except Exception:
        return []
    return [l.strip() for l in (r.stdout or "").splitlines()
            if l.strip().startswith("[ERROR]")]


def _page_shape_errors(site_dir: str) -> list:
    """ページの形（コンテナ外・日英の同格・英語ページの和文）を検査する。

    tools/check_page_shape.py を subprocess で呼ぶ。戻り値は [(ページ or "", メッセージ)]。
    2026-11-15 追加: /timeline/ にだけ図を足して /en/timeline/ に無い、
    図がコンテナの外に出てレイアウトが崩れる、という事故が実際に起きた。
    """
    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "check_page_shape.py")
    if not os.path.exists(script):
        return []
    try:
        r = subprocess.run([sys.executable, script, site_dir],
                           capture_output=True, text=True, timeout=180)
    except Exception:
        return []
    out = []
    for raw in (r.stdout or "").splitlines():
        line = raw.strip()
        if not line.startswith("[ERROR]"):
            continue
        m = re.match(r"\[ERROR\]\s+(container-escape|jp-in-en|ja/en-parity)\s+(\S+?):",
                     line)
        if m:
            out.append((m.group(2), line))
    return out


def _section_errors(site_dir: str) -> list:
    """セクション境界と料金表の「持ち主」を検査する（2026-11-17 追加）。

    tools/check_sections.py を subprocess で呼ぶ。戻り値は [(ページ or "", メッセージ)]。
    11-17 に /pricing/ で「Xiaomi の表に Kimi の行、Kimi の表に Meta の行」が入り、
    **どのゲートも通して公開された**。HTML の見た目ではなく、セクションの境界と
    表の持ち主がずれたことが原因。機械で見る（読取のみ・LLMコスト0）。
    """
    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "check_sections.py")
    if not os.path.exists(script):
        return []
    try:
        r = subprocess.run([sys.executable, script, site_dir, WORKSPACE_LOCAL_DIR],
                           capture_output=True, text=True, timeout=180)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for raw in (r.stdout or "").splitlines():
        line = raw.strip()
        if not line.startswith("[ERROR]"):
            continue
        m = re.match(r"\[ERROR\]\s+(section-anchor|pricing-tables)\s+(\S+?):", line)
        out.append((m.group(2) if m else "", line))
    return out


def _css_contract_errors(site_dir: str) -> list:
    """CSS部品が「描画されるための必須プロパティ」を持つか検査する。

    2026-11-15 追加。`/image-api-pricing/` の棒グラフが空だった原因は
    `.bar-fill` が span のまま `display:block` を持たず **height が効かない**こと。
    HTMLは正しかったので、ページの検査では捕まらない。CSSを直接見る。
    """
    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "check_css_contract.py")
    if not os.path.exists(script):
        return []
    try:
        r = subprocess.run([sys.executable, script, site_dir],
                           capture_output=True, text=True, timeout=60)
    except Exception:
        return []
    out = []
    for raw in (r.stdout or "").splitlines():
        line = raw.strip()
        if line.startswith("[ERROR]"):
            out.append(("assets/style.css", line))
    return out


def _site_integrity_errors(site_dir: str) -> list:
    """サイト全体の重複・孤立リンクを検査する（決定論的・読取のみ）。

    tools/check_site_integrity.py を subprocess で呼ぶ。戻り値は
    [(ページ相対パス or "", メッセージ)]。ページが空のものは全体違反（定型文）。
    """
    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "check_site_integrity.py")
    if not os.path.exists(script):
        return []
    try:
        r = subprocess.run([sys.executable, script, site_dir],
                           capture_output=True, text=True, timeout=180)
    except Exception:
        return []
    out = []
    for raw in (r.stdout or "").splitlines():
        line = raw.strip()
        if not line.startswith("[ERROR]"):
            continue
        m = re.match(r"\[ERROR\]\s+(page-dup|orphan|shared-text)\s+(\S+?):\s*(.*)",
                     line)
        if m:
            out.append((m.group(2), line))
        elif line.startswith("[ERROR] boilerplate"):
            out.append(("", line))
    return out


def _record_gate_lesson(title: str, details) -> None:
    """公開ゲートが止めた事実を lessons に自動追記する（自己学習の入口）。

    人が気づかなくても、次回のランが「前回ここで止まった」を読めるようにする。
    失敗しても公開処理は止めない。
    """
    try:
        ddb = boto3.client("dynamodb", region_name=AWS_REGION)
        key = {"pk": {"S": "config"}, "sk": {"S": "lessons"}}
        item = ddb.get_item(TableName=CONFIG_TABLE, Key=key).get("Item") or {}
        cur = (item.get("content") or {}).get("S", "")
        stamp = datetime.now(JST).strftime("%Y-%m-%d %H:%M")
        body = "\n".join("- %s" % d for d in list(details)[:5])
        block = "\n【自動記録 %s 公開ゲート停止】%s\n%s\n" % (stamp, title, body)
        if "【自動記録" in cur and title in cur:
            return  # 同じ原因を何度も積まない
        ddb.update_item(
            TableName=CONFIG_TABLE, Key=key,
            UpdateExpression="SET content = :c, updated_at = :u",
            ExpressionAttributeValues={
                ":c": {"S": cur + block},
                ":u": {"S": datetime.now(JST).isoformat()}})
    except Exception:
        pass


def _bump_sitemap_lastmod(site_dir: str, rels, s3) -> bool:
    """アップロードしたページの sitemap lastmod を今日に揃える（2026-11-15 追加）。

    背景: sitemap の lastmod は render_site が「自分が書いたファイル」だけ更新していた。
    手で直したページ（/pricing/・/multimodal/ 等）は lastmod が古いまま残り、
    11-15 のランで **9 URL が「本文は11-15・lastmodは10-17」** という不整合になった。
    公開した瞬間に lastmod を動かせば、構造的にズレない。
    """
    path = os.path.join(site_dir, "sitemap.xml")
    if not os.path.exists(path):
        return False
    today = datetime.now(JST).strftime("%Y-%m-%d")
    with open(path, encoding="utf-8") as fh:
        s = fh.read()
    orig = s
    for rel in rels:
        if not rel.endswith("index.html") or rel == "sitemap.xml":
            continue
        prefix = "en/" if rel.startswith("en/") else ""
        key = rel[len(prefix):-len("index.html")]
        url = "https://llm.okamomedia.tokyo/%s%s" % (prefix, key)
        if "<loc>%s</loc>" not in s:
            continue
        s = re.sub(r"(<loc>%s</loc>\s*<lastmod>)[0-9-]+(</lastmod>)" % re.escape(url),
                   r"\g<1>%s\g<2>" % today, s)
    if orig == s:
        return False
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(s)
    s3.upload_file(path, LLM_SITE_BUCKET, "sitemap.xml",
                   ExtraArgs={"ContentType": _content_type("sitemap.xml"),
                               "CacheControl": _cache_control("sitemap.xml")})
    _invalidation_paths.append("/sitemap.xml")
    return True


@tool
def _register_site_event(rel: str, base_dir: str, is_new: bool = False) -> str:
    """新しく公開したページを台帳の `site_events` に自動で1件足す（2026-11-15 / 課題141）。

    なぜ:
        トップの「直近の更新」と `/changelog/` は `facts.json` の `site_events` から
        生成される。ページを作っても**イベントを書き忘れる**と、誰も辿れないページに
        なる（11-15 に実際に起きた）。人の手順に頼らず、公開時に機械が足す。

    2026-11-17 の事故と対策（重要）:
        `site_upload(".")` でサイト全体を上げ直したとき、**既存ページまで「本日
        公開」として32件登録され、トップと /changelog/ が同じ日付の“を公開”で
        埋まった**（実際に公開された日と違う＝嘘の履歴）。
        → 登録するのは **S3 に事前に存在しなかったキー（=新規ページ）だけ**にした。
          呼び出し側がアップロード前に `is_new` を判定して渡す。

    戻り値: 追加したキー（足さなかった場合は空文字）。
    """
    if not is_new:
        return ""
    if not rel.endswith("index.html"):
        return ""
    slug = rel[:-len("/index.html")] if rel != "index.html" else ""
    if not slug:
        return ""
    if slug.startswith("en/"):
        slug = slug[3:]
    # 一覧・固定ページ・言語ルートはイベントにしない
    # （en/index.html は slug が "en" になり "en/" 判定をすり抜けていた）
    if slug in ("en", "ja") or slug.split("/")[0] in ("changelog", "glossary", "404"):
        return ""

    def _title(path: str) -> str:
        try:
            html = open(path, encoding="utf-8").read()
        except OSError:
            return ""
        m = re.search(r"<title>(.*?)</title>", html, re.S)
        if not m:
            return ""
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()
        return re.split(r"\s+[—-]\s+LLM Data Hub", t)[0].strip()

    ja_title = _title(os.path.join(base_dir, slug, "index.html"))
    en_title = _title(os.path.join(base_dir, "en", slug, "index.html"))
    if not ja_title and not en_title:
        return ""

    facts_path = os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json")
    try:
        with open(facts_path, encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        return ""
    events = facts.setdefault("site_events", [])
    if any(e.get("key") == slug for e in events):
        return ""   # 登録済み
    today = datetime.now(JST).strftime("%Y-%m-%d")
    events.append({
        "date": today, "kind": "page", "key": slug,
        "ja": "%s（/%s/）を公開" % (ja_title or en_title, slug),
        "en": "Published %s (/en/%s/)" % (en_title or ja_title, slug),
    })
    try:
        with open(facts_path, "w", encoding="utf-8") as fh:
            json.dump(facts, fh, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        return ""
    return slug


def _s3_key_is_new(s3, key: str) -> bool:
    """S3 に無いキーなら True（＝このランで新規に公開されるページ）。

    2026-11-17: サイト全体を上げ直したときに既存ページまで site_events に
    「本日公開」で登録してしまった反省から、**アップロード前に存在したか**で
    判定する。判定できないときは False（履歴に嘘を書くより、足りない方がまし）。
    """
    from botocore.exceptions import ClientError

    try:
        s3.head_object(Bucket=LLM_SITE_BUCKET, Key=key)
        return False
    except ClientError as e:  # noqa: PERF203
        code = str(e.response.get("Error", {}).get("Code", ""))
        return code in ("404", "NoSuchKey", "NotFound")
    except Exception:  # noqa: BLE001
        return False


# --------------------------------------------------------------------------
# 更新の検知と更新履歴への反映（2026-11-19 追加）
#
# 何が起きていたか:
#   2026-11-17 に「サイト全体を上げ直したら既存32ページが“本日公開”で
#   更新履歴を埋めた」事故を直した（`is_new` のときだけ登録）。
#   その副作用で、**既存ページの更新は1件も履歴に載らなくなった**。
#   11-19 は /mai/ と /china-ai/ を直したのに `/changelog/` は無反応。
#   ＝「反映されすぎる」を直したら「反映されない」に振れた（デグレード）。
#
# どう直すか:
#   新規かどうかではなく「**公開物の中身が変わったか**」で判定する。
#   ただし updated-bar / dateModified / ?v= / sitemap lastmod は毎回変わるので、
#   それらを潰した**指紋**を比べる（＝日付だけの更新では履歴に載らない）。
# --------------------------------------------------------------------------
_VOLATILE_PATTERNS = (
    (re.compile(r'<div class="updated-bar"[^>]*>.*?</div>', re.S), ""),
    (re.compile(r'"dateModified"\s*:\s*"[^"]*"'), '"dateModified":""'),
    (re.compile(r"<time[^>]*>.*?</time>", re.S), ""),
    (re.compile(r"\?v=[0-9A-Za-z._-]+"), "?v="),
    (re.compile(r"_cb=\d+"), "_cb="),
    (re.compile(r"<lastmod>[^<]*</lastmod>"), "<lastmod></lastmod>"),
)


def _content_signature(text: str) -> str:
    """中身の指紋。日付・キャッシュ版など**毎回変わる部分を潰してから**ハッシュする。"""
    import hashlib

    t = text
    for pat, rep in _VOLATILE_PATTERNS:
        t = pat.sub(rep, t)
    t = re.sub(r">\s+<", "><", t).strip()
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _page_title(html: str) -> str:
    """更新履歴に載せる短いページ名。

    2026-11-19: `<title>` をそのまま使うと「…【2026年11月版】料金・モデル・API・年表」
    まで入って1行が長くなりすぎる。**サイト名と副題を落として**先頭の名前だけ使う。
    """
    from html import unescape

    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    if not m:
        return ""
    t = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()
    t = re.split(r"\s+[—–|]\s+", t)[0]          # サイト名を落とす
    t = re.split(r"\s*【", t)[0]                 # 「【2026年11月版】…」を落とす
    t = re.split(r"\s*\[", t)[0]                 # 「[November 2026]…」を落とす
    t = t.split(":", 1)[0] if len(t.split(":", 1)[0]) >= 6 else t
    return t.strip()[:48]


def _page_headings(html: str) -> list:
    out = []
    for m in re.finditer(r"<h([23])[^>]*>(.*?)</h\1>", html, re.S):
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(2))).strip()
        if t:
            out.append(t)
    return out


def _date_modified(html: str) -> str:
    m = re.search(r'"dateModified"\s*:\s*"(\d{4}-\d{2}-\d{2})"', html)
    return m.group(1) if m else ""


def _update_event_texts(slug: str, old_html: str, new_html: str) -> tuple:
    """更新イベントの ja/en 文言を作る（見出しの追加が分かればそれを書く）。"""
    title = _page_title(new_html) or slug
    old_h = set(_page_headings(old_html))
    added = [h for h in _page_headings(new_html) if h not in old_h]
    added = [(a if len(a) <= 60 else a[:58] + "…") for a in added][:2]
    if added:
        ja = "%s（/%s/）を更新 — 見出し「%s」を追加" % (title, slug, "」「".join(added))
        en = "Updated %s (/en/%s/): added %s" % (title, slug, "; ".join('"%s"' % a for a in added))
    else:
        ja = "%s（/%s/）を更新 — 本文・数値を最新化" % (title, slug)
        en = "Updated %s (/en/%s/): body and figures refreshed" % (title, slug)
    return ja, en


def _register_site_updates(items: list) -> list:
    """中身が変わった既存ページを `site_events` に「更新」として1件ずつ足す。

    items: [(slug, old_html, new_html)]（ja/en どちらか。両方あれば ja 側を代表にする）

    同じ日に同じページのイベントが既にあれば足さない（手書きの履歴と二重にしない）。
    8ページを超えるときは1件にまとめる（11-17 の「32件で埋まる」事故を繰り返さない）。
    """
    if not items:
        return []
    merged = {}
    for slug, old_html, new_html in items:
        cur = merged.setdefault(slug, {})
        lang = "en" if _is_en_html(new_html) else "ja"
        cur.setdefault(lang, (old_html, new_html))
    facts_path = os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json")
    try:
        with open(facts_path, encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        return []
    events = facts.setdefault("site_events", [])
    today = datetime.now(JST).strftime("%Y-%m-%d")

    def _already(slug: str) -> bool:
        for e in events:
            if e.get("date") != today:
                continue
            if e.get("key") == slug:
                return True
            body = "%s %s" % (e.get("ja", ""), e.get("en", ""))
            if "/%s/" % slug in body:
                return True
        return False

    added = []
    slugs = [s for s in merged if not _already(s)]
    if len(slugs) > 8:
        names = "、".join("/%s/" % s for s in slugs[:6])
        events.append({
            "date": today, "kind": "update", "key": "site-wide-update",
            "ja": "サイト全体を更新（%dページ）: %s ほか" % (len(slugs), names),
            "en": "Site-wide update: %d pages, including %s" % (len(slugs), names),
        })
        added.append("site-wide-update")
        slugs = []
    for slug in slugs:
        langs = merged[slug]
        if "ja" in langs:
            old, new = langs["ja"]
        else:
            old, new = langs["en"]
        ja, en = _update_event_texts(slug, old, new)
        if "en" in langs:      # 英語ページも一緒に上がっていれば、英語文はそちらから作る
            en = _update_event_texts(slug, *langs["en"])[1]
        events.append({"date": today, "kind": "update", "key": slug, "ja": ja, "en": en})
        added.append(slug)
    if not added:
        return []
    try:
        with open(facts_path, "w", encoding="utf-8") as fh:
            json.dump(facts, fh, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        logger.exception("site_events の保存に失敗しました")
        return []
    return added


def _is_en_html(html: str) -> bool:
    """英語ページか（`<html lang="en">` で判定。hreflang は両言語にあるので使わない）。"""
    m = re.search(r"<html[^>]*>", html[:2000])
    return bool(m and re.search(r'lang="en', m.group(0)))


def _audit_gate_errors(base_dir: str, rel: str, new_text: str, old_text: str) -> list:
    """公開ゲート: ページ監査の ERROR のうち**今回の公開で新しく出たもの**だけ返す。

    「新しい劣化だけを止める」のが要点（既存の借金で公開が止まると作業が進まない）。
    ただし R4/R9（見出し・タイトルの年月が古い）は、**日付を新しくした公開**で
    起きているなら意味が変わるので、既存でも止める（11-19 の /mai/ がその型）。
    """
    try:
        import page_audit
    except Exception:  # noqa: BLE001
        return []
    specs_path = os.path.join(WORKSPACE_LOCAL_DIR, "data", "og_specs.json")
    facts_path = os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json")
    try:
        with open(specs_path, encoding="utf-8") as fh:
            specs = json.load(fh)
    except Exception:  # noqa: BLE001
        specs = {}
    try:
        with open(facts_path, encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        facts = {}
    new_findings = page_audit.blocking_errors(rel, new_text, specs, facts)
    if not new_findings:
        return []
    new_codes = {c for c, _ in new_findings}
    old_codes = set()
    if old_text:
        old_codes = page_audit.error_codes(rel, old_text, specs, facts)
    out = []
    for code, msg in new_findings:
        if code not in old_codes:
            out.append("%s: %s" % (code, msg))
        elif code in ("R4", "R9", "R12", "R13", "R14"):
            # 年表の重複・捏造日付・出典なしのリリース日は「既存の借金」でも止める。
            # 事実の誤りを公開し続ける方が高くつく（2026-11-21）。
            if code in ("R12", "R13", "R14"):
                out.append("%s: %s" % (code, msg))
            elif _date_modified(new_text) > (_date_modified(old_text) or ""):
                out.append("%s: %s（日付だけ新しくして中身が古いまま）" % (code, msg))
    return out


STRUCTURE_ALLOW_PATH = os.path.join(WORKSPACE_LOCAL_DIR, "data", "structure_allow.json")


def _structure_gate_errors(rel: str, new_text: str, old_text: str) -> list:
    """公開ゲート: ページ構造の**後退**を止める（2026-11-21 追加）。

    なぜ:
        2026-11-21 の /china-ai/ は「MiniMax が Kimi と同じカードに入っている」
        という指摘に対し、**独立セクションを新設**して直した（カードを別のブロックへ
        移すだけでよかった）。依頼より大きい変更が入り、目次も増えた。
        既存のゲートは文章と表しか見ておらず、**構造の変化**は誰も見ていない。

    見るもの（既存ページの上書き公開のときだけ）:
      * `class="section-title"` が増えた（新しい塊を作った）
      * `class="lab-card"` が減った（カードを別の場所へ逃がした）

    「本当にセクションを増やす必要がある」変更は data/structure_allow.json に
    意図を書いて明示的に許可する（黙って通す道は作らない）。
        例: {"china-ai/index.html": {"sections": 8}}
    """
    if not old_text or not rel.endswith("index.html"):
        return []

    def count(text, cls):
        return len(re.findall(r'class="%s"' % re.escape(cls), text))

    allow = {}
    try:
        with open(STRUCTURE_ALLOW_PATH, encoding="utf-8") as fh:
            allow = ((json.load(fh) or {}).get(rel) or {})
    except Exception:  # noqa: BLE001
        allow = {}

    out = []
    o, n = count(old_text, "section-title"), count(new_text, "section-title")
    limit = allow.get("sections")
    if n > o and (limit is None or n > int(limit)):
        out.append("STRUCTURE: セクションが %d→%d に増えている。不具合の修正は**既存の"
                   "構造の中**を直す（カードの所属を変える等）。新しいセクションが"
                   "必要なら data/structure_allow.json に意図を書いて許可する" % (o, n))
    o, n = count(old_text, "lab-card"), count(new_text, "lab-card")
    floor = allow.get("cards")
    if n < o and (floor is None or n < int(floor)):
        out.append("STRUCTURE: カードが %d→%d に減っている。カードを別のセクションへ"
                   "移していないか（同じグリッド内に残すのが原則）" % (o, n))
    return out


def _render_site_from_ledger(base_dir: str) -> list:
    """台帳（/workspace/data/facts.json）からサイトを描画する（LLMコスト0）。

    2026-11-17 追加・順序の変更:
        描画を「公開の後ろ」でしか呼んでいなかったため、**レビュー通過後に描画で
        料金表の `<tbody>` が入れ替わり、誰も見ていない状態で公開された**
        （Xiaomi の表に Kimi の行が入っていた事故）。
        公開の**前**に描画し、その結果にゲートを当てる（描画→検査→公開）。
    失敗しても公開は止めない（描画できない＝従来どおり手編集のまま公開）。
    """
    import importlib.util

    script = os.path.join(WORKSPACE_LOCAL_DIR, "tools", "render_site.py")
    if not os.path.exists(script):
        return []
    try:
        spec = importlib.util.spec_from_file_location("akira_render_pre", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.run(pathlib.Path(base_dir), pathlib.Path(WORKSPACE_LOCAL_DIR))
    except Exception:  # noqa: BLE001
        logger.exception("公開前の描画に失敗しました（描画なしで公開を続行します）")
        return []


def _ledger_derived_rels(base_dir: str) -> list:
    """台帳から描かれる面（render_site が書き戻す先）の一覧（2026-12-11 追加）。

    なぜ:
        2026-12-11 の実測。Akira は台帳に `gemini-nano-banana-3` を入れ、
        `render_site` が `/timeline/` 日英にエントリを挿した（ローカルでは確認）。
        ところが公開は `site_upload("pricing/")` などの**個別パス**で行われ、
        描画済みの `/timeline/` はアップロード対象外。S3 の timeline は 12-08 の
        まま（`Last-Modified 2026-12-07T20:17Z`）なのに、台帳は `shown_on` に
        timeline を書き、日報も「年表に着地させた」と報告した＝**静かな未公開**。
        2026-11-22 の changelog も同型（描画は冪等で、その呼び出しの差分しか返さない）。

    ここに挙げた面は**台帳の写像**（人がレビューする原稿ではない）なので、S3 と
    中身が違えば一緒に上げてよい。`render_changed` と合わせて使う。
    """
    rels = ["index.html", "en/index.html",
            "changelog/index.html", "en/changelog/index.html",
            "pricing/index.html", "en/pricing/index.html",
            "calculator/index.html", "en/calculator/index.html",
            "timeline/index.html", "en/timeline/index.html",
            "data/models.json", "sitemap.xml"]
    try:
        with open(os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json"),
                  encoding="utf-8") as fh:
            facts = json.load(fh)
        for slug in (facts.get("features") or {}):
            rels += ["%s/index.html" % slug, "en/%s/index.html" % slug]
    except Exception:  # noqa: BLE001
        pass
    return rels


# 2026-12-17: 直近の `_add_unpublished_derived` で「未公開ページへの参照」を
# 理由に見送ったファイル（日報の機械欄に出す）。
_LAST_DERIVED_BLOCKED: list[dict] = []

_SITE_ORIGIN_RE = re.compile(
    r"https?://llm\.okamomedia\.tokyo(?=/|[?#]|$)(/[^\s)\]\"'<>]*)?", re.I)
_HREF_SRC_RE = re.compile(r"""\b(?:href|src)\s*=\s*["']([^"']+)["']""", re.I)
_SITEMAP_LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>", re.I)
_LLMS_URL_RE = re.compile(
    r"https?://llm\.okamomedia\.tokyo(?=/|[?#]|$)(/[^\s)\]\"'<>]*)?", re.I)


def _site_key_for_url(target: str) -> str | None:
    """公開URL/サイト内パスを S3 キーに変換する（対象外は None）。

    例: "/pricing/" → "pricing/index.html" / "/assets/style.css" →
    "assets/style.css" / "https://llm.okamomedia.tokyo/en/" → "en/index.html"。
    外部URL・相対リンク・アンカー・mailto 等は判定対象外（None）。
    """
    t = (target or "").strip()
    if not t or t.startswith(("#", "//", "mailto:", "tel:", "javascript:", "data:")):
        return None
    if t.lower().startswith(("http://", "https://")):
        m = _SITE_ORIGIN_RE.match(t)
        if not m:
            return None
        t = m.group(1) or "/"
    elif not t.startswith("/"):
        return None
    t = re.split(r"[?#]", t, 1)[0]
    if not t.startswith("/"):
        return None
    if t.endswith("/"):
        return t.lstrip("/") + "index.html"
    last = t.rsplit("/", 1)[-1]
    if "." in last:
        return t.lstrip("/")
    return t.lstrip("/") + "/index.html"


def _internal_link_targets(rel: str, text: str) -> list[str]:
    """ファイル種別に応じてサイト内参照（URL/パス）を取り出す。"""
    low = rel.lower()
    if low.endswith(".html"):
        return [m.group(1) for m in _HREF_SRC_RE.finditer(text)]
    if low.endswith("sitemap.xml"):
        return [m.group(1) for m in _SITEMAP_LOC_RE.finditer(text)]
    if low.endswith("llms.txt"):
        return [m.group(0) for m in _LLMS_URL_RE.finditer(text)]
    return []


class _SiteKeyIndex:
    """S3 にある公開キーの集合。一括列挙できれば使い、無理なら head_object。"""

    def __init__(self, s3, initial_keys=None):
        self.s3 = s3
        self.keys = set(initial_keys or ())
        self._listed = False
        self._list_ok = False
        self._cache: dict[str, bool] = {}

    def _list_all(self) -> None:
        if self._listed:
            return
        self._listed = True
        try:
            paginator = self.s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=LLM_SITE_BUCKET):
                for obj in page.get("Contents") or []:
                    key = obj.get("Key")
                    if key:
                        self.keys.add(key)
            self._list_ok = True
        except Exception:  # noqa: BLE001
            self._list_ok = False

    def exists(self, key: str) -> bool:
        if key in self.keys:
            return True
        self._list_all()
        if key in self.keys:
            return True
        if self._list_ok:
            return False
        if key not in self._cache:
            try:
                self.s3.head_object(Bucket=LLM_SITE_BUCKET, Key=key)
                self._cache[key] = True
            except Exception:  # noqa: BLE001
                self._cache[key] = False
        return self._cache[key]


def _dangling_targets(rel: str, path: str, allowed: set[str],
                      index: _SiteKeyIndex) -> list[str]:
    """このファイルが参照するサイト内URLのうち、公開済みでも同時アップロード
    でもないものを返す（＝アップロードすると公開サイトにリンク切れを作る）。"""
    if not rel.lower().endswith((".html", "sitemap.xml", "llms.txt")):
        return []
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
    except Exception:  # noqa: BLE001
        return []
    missing: list[str] = []
    seen = set()
    for raw in _internal_link_targets(rel, text):
        key = _site_key_for_url(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        if key in allowed or index.exists(key):
            continue
        missing.append(key)
    return missing


def _add_unpublished_derived(files: list, base_dir: str, render_changed, s3) -> tuple:
    """描画物のうち S3 と中身が違うものを公開対象へ足す（2026-12-11 追加）。

    2026-12-17 追加のゲート: **未公開ページを参照するファイルは自動公開しない**。
    12-17 はエンジニアが新ページ `/december-2026-pricing/` をローカルに作ったが
    公開前に落ち、後処理の `sync_ledger_derived_pages` が `sitemap.xml`・
    `/pricing/`・`/timeline/`（新ページへのリンク入り）だけを先に上げてしまい、
    公開サイトにリンク切れと 404 の sitemap 項目を作った。参照先が「同じ
    アップロードに含まれる」か「S3 に既にある」ことを確かめてから足す。

    戻り値: (files, added_rels)。ETag が md5 の時だけ比較し、取れない時は
    安全側（＝上げる）に倒す。範囲外の手書き原稿には触らない。
    """
    global _LAST_DERIVED_BLOCKED
    _LAST_DERIVED_BLOCKED = []
    have = {os.path.relpath(f, base_dir).replace(os.sep, "/") for f in files}
    cands = {str(r).replace(os.sep, "/") for r in (render_changed or [])}
    cands |= set(_ledger_derived_rels(base_dir))
    picked = []
    for rel in sorted(cands):
        if rel in have or _is_skipped_upload_name(os.path.basename(rel)):
            continue
        path = os.path.join(base_dir, rel)
        if not os.path.isfile(path):
            continue
        try:
            etag = (s3.head_object(Bucket=LLM_SITE_BUCKET, Key=rel).get("ETag")
                    or "").strip('"')
        except Exception:  # noqa: BLE001
            etag = ""
        if re.fullmatch(r"[0-9a-f]{32}", etag):
            with open(path, "rb") as fh:
                if hashlib.md5(fh.read()).hexdigest() == etag:
                    continue          # 既に同じ内容が公開されている
        picked.append(rel)

    # リンク整合ゲート（fixpoint: 安全な候補を allowed に足しながら判定）
    index = _SiteKeyIndex(s3)
    allowed = set(have)
    added: list[str] = []
    pending = list(picked)
    final_blocked: list[tuple[str, list[str]]] = []
    while pending:
        blocked_now: list[tuple[str, list[str]]] = []
        progress = False
        for rel in pending:
            missing = _dangling_targets(rel, os.path.join(base_dir, rel),
                                        allowed, index)
            if missing:
                blocked_now.append((rel, missing))
            else:
                added.append(rel)
                allowed.add(rel)
                progress = True
        if not progress:
            final_blocked = blocked_now
            break
        pending = [r for r, _ in blocked_now]

    for rel in added:
        files.append(os.path.join(base_dir, rel))
    for rel, missing in final_blocked:
        logger.warning(
            "描画物の自動公開を見送り: %s は未公開の参照先がある（%s）",
            rel, ", ".join(missing[:5]))
    _LAST_DERIVED_BLOCKED = [
        {"rel": rel, "missing": missing[:10]} for rel, missing in final_blocked]
    return files, added


def sync_ledger_derived_pages() -> dict:
    """台帳から描かれる面の「描いたのに公開していない」差分を公開する（2026-12-11）。

    なぜ:
        2026-12-11 の実測。`render_site` は `/timeline/` 日英に
        `gemini-nano-banana-3` のエントリを挿した（ローカルには在った）が、公開は
        `site_upload("pricing/")` などの個別パスで、timeline は上がらなかった。
        S3 の timeline は 12-08 のまま（`Last-Modified 2026-12-07T20:17Z`）。
        台帳は `shown_on` に timeline を書き、日報も「年表に着地させた」と報告した
        ＝**静かな未公開**。LLM の作業内容に依存せず、ランの最後に決定論で揃える。

    `site_upload` 側（`_add_unpublished_derived`）と同じ判定を使う。手書き原稿は
    対象外（台帳の写像だけ）。未公開ページを参照する面は見送り、理由を返す
    （2026-12-17 追加）。日報用に結果を返す。
    """
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    if not os.path.isdir(base_dir):
        return {"status": "skipped", "reason": "site dir が無い"}
    try:
        render_changed = _render_site_from_ledger(base_dir)
    except Exception:  # noqa: BLE001
        logger.exception("描画物の公開漏れ確認: 描画に失敗（続行）")
        render_changed = []
    try:
        s3 = boto3.client("s3", region_name=AWS_REGION)
        files, added = _add_unpublished_derived([], base_dir, render_changed, s3)
    except Exception as e:  # noqa: BLE001
        logger.exception("描画物の公開漏れ確認に失敗しました（続行）")
        return {"status": "failed", "reason": type(e).__name__}
    blocked = list(_LAST_DERIVED_BLOCKED)
    uploaded = []
    for f in files:
        rel = os.path.relpath(f, base_dir).replace(os.sep, "/")
        try:
            s3.upload_file(f, LLM_SITE_BUCKET, rel,
                           ExtraArgs={"ContentType": _content_type(rel),
                                      "CacheControl": _cache_control(rel)})
            _invalidation_paths.append("/" + rel)
            uploaded.append(rel)
        except Exception:  # noqa: BLE001
            logger.exception("描画物の公開漏れ確認: アップロード失敗 %s", rel)
    if any(r.endswith(".html") for r in uploaded):
        # HTML はパス指定の invalidation では落ちない（viewer-request が
        # /x/ → /x/index.html に書き換える。2026-09-27・11-17 の罠）
        _invalidation_paths.append("/*")
    status = "published" if uploaded else ("blocked" if blocked else "noop")
    return {"status": status, "uploaded": uploaded, "rendered": render_changed,
            "blocked": blocked}


def _render_and_publish_entrypoints(base_dir: str, s3) -> list:
    """新規ページ登録の直後に、トップ・更新履歴・sitemap を作り直して公開する。

    なぜ（2026-11-15 の実測）:
        手順は「render_site → site_upload」なので、`site_upload` が
        `site_events` を登録した時点では**すでに描画が終わっている**。
        そのため新しいページは台帳には載るのに、**トップと /changelog/ には
        翌ランまで出ない**（okamo「毎回俺が手でHTMLを直してる」の正体）。
        登録したら**その場で描き直して公開する**。

    戻り値: 公開したキーの一覧。
    """
    changed = _render_site_from_ledger(base_dir)

    # 生成物のうち「入り口」になるものだけ公開する（ページ本体は既に上がっている）
    targets = ["index.html", "en/index.html", "changelog/index.html",
               "en/changelog/index.html", "sitemap.xml", "data/changelog.json"]
    published = []
    for rel in targets:
        f = os.path.join(base_dir, rel)
        if not os.path.exists(f):
            continue
        try:
            s3.upload_file(f, LLM_SITE_BUCKET, rel,
                           ExtraArgs={"ContentType": _content_type(rel),
                                       "CacheControl": _cache_control(rel)})
            _invalidation_paths.append("/" + rel)
            published.append(rel)
        except Exception:  # noqa: BLE001
            continue
    # 変化が無いならアップロードもしない（無駄な invalidation を避ける）
    if not changed:
        return []
    # HTMLはパス指定の invalidation では落ちない（viewer-request が
    # /x/ → /x/index.html に書き換えるため。2026-09-27・11-17 と同じ罠）。
    # 入り口を作り直したときは必ずワイルドカードで落とす。
    if any(rel.endswith(".html") for rel in published):
        _invalidation_paths.append("/*")
    return published


@tool
def site_upload(local_path: str, site_prefix: str = "") -> dict:
    """ローカル作業フォルダ（SITE_LOCAL_DIR）内のファイル/フォルダをS3に一括アップロードする。

    publish_file_to_site と違い全文を文字列で渡す必要がなく、ローカルで編集した
    ファイルやフォルダをまとめて公開できる。Content-Type判定とCloudFront invalidationは
    自動処理される。レビュー完了後の一括公開に使うこと。

    /timeline/ と /en/timeline/ を含むアップロードでは、先に整合ゲート（並び順・
    日付形式・日英のエントリ一致）を機械検査し、違反があればその2ファイルだけ
    アップロードしない（2026-11-14: 追記で降順が崩れ、ENだけ5件欠けたまま公開された）。

    Args:
        local_path: SITE_LOCAL_DIR からの相対パス（例: "pricing/" でフォルダ全体、
                    "." でサイト全体）。絶対パスは SITE_LOCAL_DIR 配下のみ許可
        site_prefix: S3キーの先頭に付けるプレフィックス（通常は不要）
    """
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    src = _resolve_local_path(local_path)
    if not os.path.exists(src):
        return {"status": "failed", "reason": f"存在しません: {local_path}"}

    # --- 公開前に台帳から描画する（2026-11-17 追加）---
    # 2026-11-17 05:33 の事故: レビュー通過後に（この site_upload の後半で）描画が
    # 走り、料金表の <tbody> が位置ずれで入れ替わった。それがそのまま公開された。
    # レビューは「描画前のファイル」を見ていたので、誰も気づけない構造だった。
    # 描画→ゲート→公開の順に固定し、**公開する実物**にゲートを当てる。
    render_changed = _render_site_from_ledger(base_dir)
    s3 = boto3.client("s3", region_name=AWS_REGION)

    if os.path.isfile(src):
        if _is_skipped_upload_name(os.path.basename(src)):
            return {"status": "skipped", "reason": f"除外対象: {os.path.basename(src)}"}
        files = [src]
    else:
        files = []
        for root, _dirs, names in os.walk(src):
            for name in names:
                if _is_skipped_upload_name(name):
                    continue
                files.append(os.path.join(root, name))

    # 2026-12-11: **描画物の未公開を残さない**。`local_path` の外に描かれた面
    # （例: site_upload("pricing/") の陰で render が挿した /timeline/）は、
    # これが無いと S3 に届かない。台帳の写像だけを対象にする（手書き原稿は触らない）。
    files, auto_published = _add_unpublished_derived(
        files, base_dir, render_changed, s3)

    # --- 公開ゲート: timeline の整合（決定論的・LLMコスト0）---
    timeline_errors = []
    target_rels = {os.path.relpath(f, base_dir).replace(os.sep, "/") for f in files}
    if target_rels & set(TIMELINE_KEYS):
        timeline_errors = _timeline_integrity_errors(base_dir)

    # --- 公開ゲート: 重複・孤立リンク（2026-11-15 追加）---
    # 同じ文章の重複と「どこからもリンクされないページ」は、人が気づくまで残る。
    integrity_errors = []
    shape_errors = []
    if any(r.endswith("index.html") for r in target_rels):
        integrity_errors = _site_integrity_errors(base_dir)
        shape_errors = _page_shape_errors(base_dir)
    facts_errors = []
    if any(r.endswith(("index.html", "models.json")) for r in target_rels):
        facts_errors = _facts_consistency_errors(base_dir)
    section_errors = []
    if any(r.endswith("index.html") for r in target_rels):
        section_errors = _section_errors(base_dir)
    css_errors = []
    if any(r.endswith(("index.html", "style.css")) for r in target_rels):
        css_errors = _css_contract_errors(base_dir)

    uploaded, rejected, registered = [], [], []
    updated_pages = []          # (slug, old_html, new_html) — 中身が変わった既存ページ
    for f in files:
        rel = os.path.relpath(f, base_dir).replace(os.sep, "/")
        key = rel if not site_prefix else f"{site_prefix.strip('/')}/{rel}"
        if timeline_errors and rel in TIMELINE_KEYS:
            rejected.append({"key": key, "errors": timeline_errors})
            continue
        if integrity_errors and rel.endswith("index.html"):
            hits = [msg for page, msg in integrity_errors
                    if page == rel or page == ""]
            if hits:
                rejected.append({"key": key, "errors": hits})
                continue
        if facts_errors and (rel.endswith("index.html") or rel == DATA_MODELS_KEY):
            rejected.append({"key": key, "errors": facts_errors})
            continue
        if shape_errors and rel.endswith("index.html"):
            # 日英の同格違反は ja 側の名前で出るので、en 側の公開も止める
            pair = rel[3:] if rel.startswith("en/") else "en/" + rel
            hits = [msg for page, msg in shape_errors
                    if page in (rel, pair, "")]
            if hits:
                rejected.append({"key": key, "errors": hits})
                continue
        if section_errors and rel.endswith("index.html"):
            # セクション境界・料金表の取り違え（2026-11-17）。日英は対で見る。
            pair = rel[3:] if rel.startswith("en/") else "en/" + rel
            hits = [msg for page, msg in section_errors
                    if page in (rel, pair, "")]
            if hits:
                rejected.append({"key": key, "errors": hits})
                continue
        # CSS部品の契約（描画されるための必須プロパティ）はサイト全体の話なので、
        # style.css だけでなく index.html の公開時にも一緒に止める。
        if css_errors and (rel == "assets/style.css" or rel.endswith("index.html")):
            rejected.append({"key": key, "errors": [msg for _, msg in css_errors]})
            continue
        # 新規ページ判定は「アップロード前」に取る（上書き後は常に既存になる）
        is_new = _s3_key_is_new(s3, key)
        # --- 公開ゲート: ページ監査（2026-11-19 追加）---
        # 「中身は古いのに日付だけ新しい」「新しい情報が本文の段落にしかない」
        # 「キービジュアルが古い」は既存の7ゲートを全部通っていた。
        # アップロード**前**に、公開する実物に対して検査する。
        old_html = ""
        if rel.endswith("index.html"):
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    new_html = fh.read()
            except OSError:
                new_html = ""
            if not is_new:
                try:
                    old_html = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=key)[
                        "Body"].read().decode("utf-8", "replace")
                except Exception:  # noqa: BLE001
                    old_html = ""
            gate_hits = _audit_gate_errors(base_dir, rel, new_html, old_html) if new_html else []
            if not gate_hits and new_html and old_html:
                # 構造の後退（セクション増・カード減）も同じ場所で止める
                gate_hits = _structure_gate_errors(rel, new_html, old_html)
            # 2026-11-29: プレースホルダは全ページ、orphan は新規ページだけ。
            if new_html:
                gate_hits = list(gate_hits) + _placeholder_gate_errors(new_html)
                if is_new:
                    gate_hits += _orphan_gate_errors(base_dir, rel)
            if gate_hits:
                rejected.append({"key": key, "errors": gate_hits})
                continue
        if key == DATA_MODELS_KEY:
            try:
                with open(f, "rb") as fh:
                    body = fh.read()
            except OSError as e:
                rejected.append({"key": key, "errors": ["読み込み失敗: %s" % e]})
                continue
            errors = _site_data_errors(key, body)
            if errors:
                rejected.append({"key": key, "errors": errors})
                continue
            s3.put_object(Bucket=LLM_SITE_BUCKET, Key=key, Body=body,
                          ContentType=_content_type(key),
                          CacheControl=_cache_control(key))
            _save_models_baseline(body)
        else:
            s3.upload_file(f, LLM_SITE_BUCKET, key,
                           ExtraArgs={"ContentType": _content_type(key),
                                      "CacheControl": _cache_control(key)})
        _invalidation_paths.append("/" + key)
        uploaded.append(key)
        # 新規ページなら site_events を自動登録（課題141）
        try:
            reg = _register_site_event(rel, base_dir, is_new=is_new)
            if reg:
                registered.append(reg)
        except Exception:  # noqa: BLE001
            pass
        # 既存ページは「中身が変わったか」で更新履歴に載せる（2026-11-19）
        if rel.endswith("index.html") and not is_new:
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    new_html = fh.read()
                if old_html and _content_signature(old_html) != _content_signature(new_html):
                    slug = rel[:-len("/index.html")]
                    if slug.startswith("en/"):
                        slug = slug[3:]
                    if slug and slug.split("/")[0] not in ("changelog", "glossary"):
                        updated_pages.append((slug, old_html, new_html))
            except Exception:  # noqa: BLE001
                pass
    # 公開したページの sitemap lastmod を揃える（render_site の出力に限らない）
    sitemap_bumped = bool(uploaded and _bump_sitemap_lastmod(base_dir, uploaded, s3))
    # 中身が変わった既存ページを更新履歴に足す（重複は関数側で弾く）
    try:
        registered += _register_site_updates(updated_pages)
    except Exception:  # noqa: BLE001
        logger.exception("更新履歴の自動登録に失敗しました")
    # 新規・更新を登録したなら、トップ・更新履歴を作り直して即公開する
    rendered = []
    if registered:
        rendered = _render_and_publish_entrypoints(base_dir, s3)
    # 触ったページは**次のランで必ず監査**する（2026-11-19）
    try:
        import page_audit

        page_audit.note_changed([r for r in uploaded if r.endswith("index.html")])
    except Exception:  # noqa: BLE001
        pass

    result: dict = {"status": "published", "count": len(uploaded), "uploaded": uploaded}
    if auto_published:
        # 依頼された範囲の外だが、台帳の描画物として S3 と差があったので一緒に上げた
        result["auto_published_derived"] = auto_published
    if render_changed:
        result["rendered_before_publish"] = render_changed
    if registered:
        result["site_events_added"] = registered   # トップ/更新履歴に自動で載る
    if updated_pages:
        result["updated_pages"] = sorted({s for s, _, _ in updated_pages})
    if rendered:
        result["entrypoints_refreshed"] = rendered
    if sitemap_bumped:
        result["sitemap"] = "lastmod updated"
    if rejected:
        result["status"] = "published_partial" if uploaded else "rejected"
        result["reason"] = ("契約・整合ゲートに違反するファイルはアップロードしませんでした"
                            "（公開済みサイトは壊れていません）")
        result["rejected"] = rejected
        _record_gate_lesson("整合ゲートで公開を止めた",
                            [r.get("errors", [""])[0] for r in rejected])
    return result


@tool
def list_local_files(rel_path: str = "") -> dict:
    """ローカル作業フォルダ（SITE_LOCAL_DIR）内のファイル一覧を返す（list_site_files のローカル版）。

    Args:
        rel_path: SITE_LOCAL_DIR からの相対パス（例: "pricing/"。空で全体）
    """
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    base = _resolve_local_path(rel_path)
    if not os.path.isdir(base):
        return {"status": "failed", "reason": f"ディレクトリではありません: {rel_path}"}
    files = []
    for root, _dirs, names in os.walk(base):
        for name in names:
            if _is_skipped_upload_name(name):
                continue
            rel = os.path.relpath(os.path.join(root, name), base_dir).replace(os.sep, "/")
            files.append(rel)
    files.sort()
    return {"status": "ok", "path": rel_path or "/", "count": len(files), "files": files}


@tool
def read_site_file(path: str, mode: str = "view", pattern: str = "",
                   start_line: int = 0, end_line: int = 0,
                   max_chars: int = 6000) -> str:
    """ローカルのサイト作業コピー（SITE_LOCAL_DIR）から本文を読む（2026-12-01 追加）。

    なぜ:
        `file_read` は cwd（/app）基準で動くため、`list_local_files` が返す
        相対パス（pricing/index.html）をそのまま渡すと読めない。さらに 2026-12-01、
        Akira が依頼文に `/tmp/site/pricing/index.html・/tmp/site/en/pricing/index.html`
        と**「・」で2本並べて**書き、GPT税理士がその文字列を1つのパスとして
        `file_read` に渡して失敗し、「対象ファイルを確認できませんでした」のまま
        レビューを終えた（＝レビューが空振りした）。パスの解釈をここで1本化する。

    受け付ける形:
        ・SITE_LOCAL_DIR からの相対パス（例: pricing/index.html）
        ・SITE_LOCAL_DIR 配下の絶対パス（例: /tmp/site/pricing/index.html）
        ・複数（カンマ・読点「、」・中黒「・」・セミコロン・改行で区切る）

    Args:
        path: 読むファイル（複数可）
        mode: view=全文（max_chars で切る） / search=pattern に一致する行 /
              lines=start_line〜end_line（1始まり・最大200行）
        pattern: search のときの正規表現（大文字小文字は区別しない）
        start_line: lines の開始行（1始まり）
        end_line: lines の終了行（0 なら start_line+80）
        max_chars: view の上限文字数

    Returns:
        プレーンテキスト（見つからないファイルは `NOT FOUND: <解決した絶対パス>` と理由）。
    """
    try:
        paths = _split_site_paths(path)
    except ValueError as e:
        return str(e)
    if not paths:
        return "path が空です（例: pricing/index.html）"
    mode = (mode or "view").strip().lower()
    if mode not in ("view", "search", "lines"):
        return "mode は view / search / lines のどれかです（%r）" % mode
    if mode == "search" and not pattern:
        return "mode=search には pattern が必要です"

    out = []
    for rel in paths:
        try:
            full = _resolve_local_path(rel)
        except ValueError as e:
            out.append("NOT FOUND: %s（%s）" % (rel, e))
            continue
        if not os.path.isfile(full):
            out.append("NOT FOUND: %s（SITE_LOCAL_DIR=%s 配下に無い）"
                       % (full, os.path.abspath(SITE_LOCAL_DIR)))
            continue
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as e:
            out.append("READ ERROR: %s（%s）" % (full, e))
            continue
        lines = text.splitlines()
        head = "=== %s（%d行 / %d文字）===" % (rel, len(lines), len(text))
        if mode == "view":
            body = text[:max_chars]
            if len(text) > max_chars:
                body += ("\n…（残り %d 文字は省略。mode=lines か mode=search で"
                         "必要な範囲だけ読む）" % (len(text) - max_chars))
        elif mode == "lines":
            s = max(1, int(start_line or 1))
            e = int(end_line or 0) or (s + 80)
            e = min(e, s + 200, len(lines))
            body = "\n".join("%5d: %s" % (i, lines[i - 1]) for i in range(s, e + 1))
            body = body[:max_chars]
        else:
            try:
                rx = re.compile(pattern, re.I)
            except re.error as ex:
                out.append("正規表現が不正です（%s）: %s" % (pattern, ex))
                continue
            hit = ["%5d: %s" % (i, ln) for i, ln in enumerate(lines, 1) if rx.search(ln)]
            if not hit:
                body = "（一致なし: %s / %d行を走査）" % (pattern, len(lines))
            else:
                body = "\n".join(hit[:80])[:max_chars]
                if len(hit) > 80:
                    body += "\n…（他 %d 行が一致）" % (len(hit) - 80)
        out.append(head + "\n" + body)
    return "\n\n".join(out)


def _split_site_paths(path: str) -> list:
    """パス文字列を1本ずつに分ける（カンマ・読点・中黒・セミコロン・改行）。

    「・」を区切りに入れているのは実測（2026-12-01 の依頼文）による。パスに
    含まれ得ない文字だけを区切りにする（`-` やスペースはパスに現れるので使わない）。
    """
    raw = str(path or "")
    parts = re.split(r"[,;\u3001\u30fb\uff0c\uff1b\n\r]+", raw)
    out = []
    for p in parts:
        p = p.strip().strip("`\"'「」（）()").strip()
        if p:
            out.append(p)
    return out


@tool
def grep_workspace(pattern: str, rel_dir: str = ".", glob: str = "*.py",
                   max_hits: int = 60, ignore_case: bool = True) -> str:
    """`/workspace`（AIの作業場）配下を正規表現で検索する（2026-12-08 追加）。

    なぜ:
        12-08 のランで Akira が `/workspace/tools/*.py` と `data/og_specs.json` を
        調べようとして `file_read(mode="search")` を10回以上叩き、毎回
        `Search pattern cannot be empty` で空振りした。strands の file_read は
        引数名が `search_pattern` で、`pattern` で渡すと**空文字として扱われ**
        「パターンが空」という無関係なエラーになる（しかも単一ファイル検索では
        結果が返らないことがある）。`read_site_file` は SITE_LOCAL_DIR 専用なので
        /workspace を検索できない。**作業場を検索する手段が無かった**のが実態。

    使いどころ:
        `/workspace/tools/` のゲート実装を読む、`data/facts.json` の該当行を探す、
        `notes/` の前回メモを探す。site（/tmp/site）は `read_site_file` を使う。

    Args:
        pattern: 正規表現（例: `v-today|generated`）。`pattern` という名前で受ける。
        rel_dir: `/workspace` からの相対ディレクトリ（既定 "." ＝全体）。
        glob: 対象ファイル名のパターン（既定 "*.py"。"*.json" や "*" も可）。
        max_hits: 返す一致行の上限（既定60）。
        ignore_case: 大文字小文字を無視する（既定 True）。

    Returns:
        `path:line: 行` の一覧。0件なら「一致なし（走査したファイル数 N）」を明示する
        （範囲を書かない「0件」は嘘になる）。
    """
    import fnmatch as _fnmatch
    import glob as _glob  # noqa: F401  （fnmatch を明示 import するためだけに残す）

    base = os.path.abspath(os.path.join(WORKSPACE_LOCAL_DIR, rel_dir or "."))
    ws_root = os.path.abspath(WORKSPACE_LOCAL_DIR)
    if not (base == ws_root or base.startswith(ws_root + os.sep)):
        return "拒否: %s は %s の外です" % (base, ws_root)
    if not os.path.isdir(base):
        return "ディレクトリではありません: %s" % base
    try:
        rx = re.compile(pattern or "", re.I if ignore_case else 0)
    except re.error as e:
        return "正規表現が不正です（%s）: %s" % (pattern, e)
    if not (pattern or "").strip():
        return "pattern が空です（例: grep_workspace(\"v-today|generated\")）"

    skip_dirs = {"__pycache__", "cache", "trace", ".git", ".venv"}
    files = []
    for root, dirs, names in os.walk(base):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for n in names:
            if _fnmatch.fnmatch(n, glob or "*"):
                files.append(os.path.join(root, n))
    hits, scanned = [], 0
    for f in sorted(files):
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                scanned += 1
                for i, line in enumerate(fh, 1):
                    if rx.search(line):
                        rel = os.path.relpath(f, ws_root).replace(os.sep, "/")
                        hits.append("%s:%d: %s" % (rel, i, line.rstrip()[:300]))
                        if len(hits) >= max(0, int(max_hits)):
                            break
        except OSError:
            continue
        if len(hits) >= max(0, int(max_hits)):
            hits.append("…（上限 %d 件で打ち切り。glob か rel_dir で絞れ）" % max_hits)
            break
    head = "検索: %s / %s 配下 %s（走査 %d ファイル・一致 %d 行）" % (
        pattern, rel_dir or ".", glob or "*", scanned, len(hits))
    if not hits:
        return head + "\n一致なし（走査した範囲は上記のとおり。範囲外は見ていない）"
    return head + "\n" + "\n".join(hits)


def _invalidation_enabled() -> bool:
    """CDN の invalidation を打つか（**既定は打たない**・2026-12-02）。

    HTMLは max-age=300・画像は3600で自然に更新され、無効化パスは月1,000までしか
    無料でない（超過 $0.005/パス）。2026-11 は日報と合わせて3,334パスを使い
    月$11.73 を払っていた。即時反映が要るランだけ `AKIRA_FORCE_INVALIDATE=1`。
    """
    return os.getenv("AKIRA_FORCE_INVALIDATE", "").strip().lower() in (
        "1", "true", "yes", "on")


def flush_invalidations(force: bool = False, reason: str = "") -> str:
    """溜めたパスをまとめてCloudFront invalidationする（Runtime側から呼ぶ）。

    既定では**打たない**（`_invalidation_enabled` 参照）。打たない場合も溜めた
    パスは捨てる（次のランに持ち越すと、無関係なパスをまとめて消してしまう）。
    戻り値: "ok" / "skipped"（打たなかった）/ "noop"（対象なし）。
    """
    if not _invalidation_paths:
        return "noop"
    requested = len(set(_invalidation_paths))
    if not (force or _invalidation_enabled()):
        _invalidation_paths.clear()
        logger.info("CDN invalidation を省略（%d パス・max-age で追随）%s",
                    requested, (" " + reason) if reason else "")
        return "skipped"
    cf = boto3.client("cloudfront", region_name=AWS_REGION)
    paths = list(set(_invalidation_paths))[:30]
    if requested > 15:
        paths = ["/*"]  # 多い場合はワイルドカード1本の方が安い
    cf.create_invalidation(
        DistributionId=LLM_DIST_ID,
        InvalidationBatch={
            "Paths": {"Quantity": len(paths), "Items": paths},
            "CallerReference": f"akira-{int(time.time())}",
        },
    )
    _invalidation_paths.clear()
    logger.info("CDN invalidation: %d パス %s", len(paths), reason)
    return "ok"


# --- 公開サイトの契約チェックと決定論的修復（2026-09-27 追加）------------------------
# 「静かな故障」（HTTPは200を返すが中身が壊れている）を毎朝の自動検査で拾う。
# ローカルのコピーではなく**公開中の現物**を見るのが要点（今回の事故はローカル・公開の
# 両方が同じ壊れ方をしていたため、ローカル検査だけでは検出できない）。
CONTRACT_GTAG = "G-MTH8T0ECG2"
CONTRACT_CALC_PAGES = ("calculator/index.html", "en/calculator/index.html")
CONTRACT_MAIN_PAGES = (
    "index.html", "pricing/index.html", "calculator/index.html",
    "en/index.html", "en/calculator/index.html", "en/pricing/index.html",
    "timeline/index.html", "china-ai/index.html", "multimodal/index.html",
    "glossary/index.html", "en/glossary/index.html",
)
# トップの「直近の更新」ブロック（render_site.render_home がここだけを書き換える）
TOPCL_BEGIN = "<!-- topcl:begin -->"
TOPCL_END = "<!-- topcl:end -->"


def _top_latest_event_date(html: str) -> str:
    """トップの「直近の更新」に並ぶ日付のうち最新を返す（無ければ空）。"""
    i, j = html.find(TOPCL_BEGIN), html.find(TOPCL_END)
    if i < 0 or j < i:
        return ""
    dates = re.findall(r'<span class="cl-date">(\d{4}-\d{2}-\d{2})</span>',
                       html[i:j])
    return max(dates) if dates else ""


def _ledger_latest_event_date(facts: dict) -> str:
    """台帳から「更新履歴の最新日」を求める（render_site.changelog_events と同じ入力）。"""
    dates = []
    for r in (facts.get("models") or {}).values():
        if not isinstance(r, dict):
            continue
        if r.get("released"):
            dates.append(str(r["released"]))
        for e in (r.get("events") or []):
            if isinstance(e, dict) and e.get("date"):
                dates.append(str(e["date"]))
    for e in (facts.get("site_events") or []):
        if isinstance(e, dict) and e.get("date"):
            dates.append(str(e["date"]))
    dates = [d for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)]
    return max(dates) if dates else ""


def _http_get(url: str, timeout: int = 20) -> tuple[int, bytes, str]:
    req = urllib.request.Request(
        url, headers={"User-Agent": "llm-data-hub-contract/1.0", "Cache-Control": "no-cache"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), ""
    except urllib.error.HTTPError as e:
        return e.code, b"", str(e)
    except Exception as e:  # noqa: BLE001
        return 0, b"", str(e)


def _url_to_key(path: str) -> str:
    rel = path.strip().lstrip("/").rstrip("/")
    return rel + "/index.html" if rel else "index.html"


# --- 計算機の為替（円換算）契約と決定論的修復（2026-11-22 追加）------------------
# 2026-11-15 に計算機の為替入力を「HTMLの固定値 155」から「data/models.json の
# fx.usd_jpy」へ移したが、描画側（render_models_json）が fx を書いていなかった。
# 入力欄が空 → f=0 → **参考円換算が全行 ¥0**。ページはHTTP 200・表も出る・
# 7ゲートも全部緑なので、誰も気づけないまま7日間続いた。
# 対策は3段で持つ:
#   ① 計算機データの契約に fx を必須にする（上で実装。公開ゲートで止まる）
#   ② 計算機ページの為替入力に「正の初期値」を必須にする（下の C2 で検査）
#   ③ 公開中に欠けていたら機械で入れ直す（この repair_calculator_fx。LLM判断なし）
_FX_INPUT_RE = re.compile(r'(id="fx-rate"[^>]*?\bvalue=")([^"]*)(")')


def _fx_rate_from_facts(default: float = CALC_FX_DEFAULT) -> float:
    """台帳 facts.fx.usd_jpy を返す（読めなければサイト既定の155）。"""
    try:
        with open(os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json"),
                  encoding="utf-8") as fh:
            facts = json.load(fh)
        rate = (facts.get(CALC_FX_KEY) or {}).get(CALC_FX_FIELD)
        if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate > 0:
            return float(rate)
    except Exception:  # noqa: BLE001
        pass
    return float(default)


def _with_calc_fx(payload: dict, rate: float) -> bool:
    """models.json の payload に fx を入れる（変更があったら True）。"""
    fx = payload.get(CALC_FX_KEY)
    if isinstance(fx, dict) and fx.get(CALC_FX_FIELD) == rate:
        return False
    payload[CALC_FX_KEY] = {CALC_FX_FIELD: rate,
                            "source": "facts.fx（サイト全体で固定）"}
    return True


def _calc_fx_default(html: str):
    """計算機ページの為替入力の初期値（未設定・0 なら None）。"""
    m = _FX_INPUT_RE.search(html)
    if not m:
        return None
    try:
        v = float(m.group(2))
    except ValueError:
        return None
    return v if v > 0 else None


def _patch_calc_fx_default(html: str, rate: float) -> str:
    """為替入力の初期値を rate にする（空・0 のときだけ書き換える＝冪等）。"""
    if _calc_fx_default(html):
        return html
    if _FX_INPUT_RE.search(html):
        return _FX_INPUT_RE.sub(
            lambda m: "%s%g%s" % (m.group(1), rate, m.group(3)), html, count=1)
    return html


@tool
def repair_calculator_fx(rate: float = 0.0, dry_run: bool = False) -> dict:
    """計算機の円換算レートを台帳（facts.fx）から公開物へ入れ直す（決定論的・LLMコスト0）。

    なぜ:
        2026-11-15〜11-22、/calculator/ と /en/calculator/ の「参考円換算」が
        **全行 ¥0** だった。data/models.json に fx が無く、為替入力が空のまま
        計算されていたため。ページは 200 を返し表も出るので、既存ゲートでは
        検出できなかった。毎朝の契約チェック → この関数で自動修復する。

    何をするか:
        1. data/models.json（ローカル優先。無ければ公開中の現物）に
           `fx: {usd_jpy: <台帳の値>}` を入れて公開する（契約検証を通してから）
        2. /calculator/・/en/calculator/ の為替入力の初期値が空/0なら 155 を入れる
        3. invalidation（HTMLは `/*`）

    Args:
        rate: 明示したいレート（0 なら台帳 facts.fx.usd_jpy → 無ければ155）
        dry_run: True なら判定だけして書き込まない
    """
    if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate > 0:
        fx = float(rate)
    else:
        fx = _fx_rate_from_facts()
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    changes: list[str] = []
    skipped: list[str] = []

    # (1) data/models.json に fx を入れる
    local_models = os.path.join(base_dir, DATA_MODELS_KEY)
    payload = None
    if os.path.exists(local_models):
        try:
            with open(local_models, encoding="utf-8") as fh:
                payload = json.load(fh)
        except Exception as e:  # noqa: BLE001
            logger.warning("ローカルの計算機データを読めません（公開中の現物を使います）: %s", e)
            payload = None
    if payload is None:
        try:
            payload = json.loads(
                s3.get_object(Bucket=LLM_SITE_BUCKET, Key=DATA_MODELS_KEY)[
                    "Body"].read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            return {"status": "failed", "rate": fx,
                    "reason": "計算機データを取得できません: %s" % e}
    if _with_calc_fx(payload, fx):
        body = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")
        errors = _site_data_errors(DATA_MODELS_KEY, body)
        if errors:
            return {"status": "failed", "rate": fx,
                    "reason": "修復後の計算機データが契約違反です（公開しません）",
                    "errors": errors}
        if not dry_run:
            try:
                if os.path.exists(local_models):
                    with open(local_models, "wb") as fh:
                        fh.write(body)
                s3.put_object(Bucket=LLM_SITE_BUCKET, Key=DATA_MODELS_KEY, Body=body,
                              ContentType=_content_type(DATA_MODELS_KEY),
                              CacheControl=_cache_control(DATA_MODELS_KEY))
                _invalidation_paths.append("/" + DATA_MODELS_KEY)
                _save_models_baseline(body)
            except Exception as e:  # noqa: BLE001
                return {"status": "failed", "rate": fx,
                        "reason": "計算機データの書き戻しに失敗: %s" % e}
        changes.append(DATA_MODELS_KEY)
    else:
        skipped.append(DATA_MODELS_KEY)

    # (2) 計算機ページの為替入力の初期値
    html_changed = False
    for rel in CONTRACT_CALC_PAGES:
        local = os.path.join(base_dir, rel)
        text = None
        if os.path.exists(local):
            try:
                with open(local, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                text = None
        if text is None:
            try:
                text = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=rel)[
                    "Body"].read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                skipped.append(rel)
                continue
        new = _patch_calc_fx_default(text, fx)
        if new == text:
            skipped.append(rel)
            continue
        if not dry_run:
            try:
                if os.path.exists(local):
                    with open(local, "w", encoding="utf-8") as fh:
                        fh.write(new)
                body = new.encode("utf-8")
                s3.put_object(Bucket=LLM_SITE_BUCKET, Key=rel, Body=body,
                              ContentType=_content_type(rel),
                              CacheControl=_cache_control(rel))
                _invalidation_paths.append("/" + rel)
            except Exception as e:  # noqa: BLE001
                logger.exception("計算機ページの修復に失敗: %s", e)
                skipped.append(rel)
                continue
        changes.append(rel)
        html_changed = True
    if html_changed and not dry_run:
        # viewer-request が /x/ → /x/index.html に書き換えるため、パス指定の
        # invalidation ではブラウザ/CDNの実URLが落ちない（既知の罠）。`/*` を使う。
        _invalidation_paths.append("/*")
    if changes and not dry_run:
        try:
            flush_invalidations()
        except Exception as e:  # noqa: BLE001
            logger.error("invalidation に失敗（修復自体は完了）: %s", e)
            return {"status": "repaired_invalidation_failed", "rate": fx,
                    "changes": changes, "skipped": skipped, "error": str(e)}
    return {
        "status": "dry_run" if (dry_run and changes) else ("repaired" if changes else "skipped"),
        "rate": fx,
        "changes": changes,
        "skipped": skipped,
        "reason": ("計算機の参考円換算レートが欠けていたので入れ直しました"
                   if changes else "計算機のレートは既に入っています（修復不要）"),
    }


def _sitemap_loc_keys(xml: bytes) -> set[str]:
    import re

    return {
        _url_to_key(loc.split("llm.okamomedia.tokyo", 1)[-1])
        for loc in re.findall(r"<loc>([^<]+)</loc>", xml.decode("utf-8", "replace"))
    }


def _published_html_keys() -> set[str]:
    s3 = boto3.client("s3", region_name=AWS_REGION)
    keys: list[str] = []
    kwargs: dict = {"Bucket": LLM_SITE_BUCKET}
    while True:
        resp = s3.list_objects_v2(**kwargs)
        keys += [o["Key"] for o in resp.get("Contents", [])]
        if not resp.get("IsTruncated"):
            break
        kwargs["ContinuationToken"] = resp["NextContinuationToken"]
    return {k for k in keys if k.endswith(".html")}


def check_published_contracts() -> dict:
    """公開中サイトの契約を検査する（読取のみ・LLMコスト0）。"""
    violations: list[str] = []

    # C1. 計算機データ（公開中の現物）
    status, body, err = _http_get(f"{LLM_SITE_URL}/{DATA_MODELS_KEY}")
    if status != 200:
        violations.append("%s: HTTP %s で取得できません %s" % (DATA_MODELS_KEY, status, err))
    else:
        try:
            payload = json.loads(body.decode("utf-8"))
            violations += ["%s: %s" % (DATA_MODELS_KEY, e)
                           for e in validate_calculator_models(payload)]
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            violations.append("%s: JSONとして読めません: %s" % (DATA_MODELS_KEY, e))

    # C2. 計算機ページの必須要素（JSの配線が生きているか）
    for rel in CONTRACT_CALC_PAGES:
        status, body, err = _http_get(f"{LLM_SITE_URL}/{rel}")
        if status != 200:
            violations.append("%s: HTTP %s で取得できません %s" % (rel, status, err))
            continue
        text = body.decode("utf-8", "replace")
        if DATA_MODELS_KEY not in text:
            violations.append("%s: 計算機データ(%s)の読み込みが消えている" % (rel, DATA_MODELS_KEY))
        if CONTRACT_GTAG not in text:
            violations.append("%s: GA4タグが無い" % rel)
        # C2b. 為替入力の初期値（2026-11-22）。空だと計算機は ¥0 を並べるのに
        #      HTTP 200・表ありで「正常」に見える（7日間これで見逃した）。
        if _calc_fx_default(text) is None:
            violations.append(
                "%s: 為替レート(#fx-rate)の初期値が空/0（参考円換算が全行¥0になる）"
                " → repair_calculator_fx() で修復" % rel)

    # C3. sitemap と公開実体の一致
    status, body, err = _http_get(f"{LLM_SITE_URL}/sitemap.xml")
    if status != 200:
        violations.append("sitemap.xml: HTTP %s で取得できません %s" % (status, err))
    else:
        locs = _sitemap_loc_keys(body)
        keys = _published_html_keys() - {"404.html"}
        for p in sorted(locs - keys)[:10]:
            violations.append("sitemap.xml: %s の実体が公開されていません" % p)
        for p in sorted(keys - locs)[:10]:
            violations.append("sitemap.xml: %s がsitemapに載っていません" % p)

    # C4. 主要ページの疎通とGA4
    for rel in CONTRACT_MAIN_PAGES:
        status, body, err = _http_get(f"{LLM_SITE_URL}/{rel}")
        if status != 200:
            violations.append("%s: HTTP %s で取得できません %s" % (rel, status, err))
            continue
        if CONTRACT_GTAG not in body.decode("utf-8", "replace"):
            violations.append("%s: GA4タグが無い" % rel)

    # C5. 台帳の GA モデルが**公開中の**計算機データに居るか（2026-11-21 追加）
    #     11-21、Gemini 4 Neon は /timeline/ と /pricing/ に出ているのに
    #     /calculator/ だけ古いままだった（render は models.json を更新したが
    #     公開ツールが HTML しか上げていなかった）。ローカルの描画結果を見る
    #     既存ゲートでは捕まらないので、**公開中の現物**を台帳と突き合わせる。
    violations += _published_calculator_gaps()

    # C8. 公開中の計算機データの**値**が台帳と合っているか（2026-12-01 追加）
    #     C5 は名前の有無しか見ない。11-30 で終わった導入価格が 12-01 の公開
    #     計算機に残っていて、日報は「違反 0 件」と言っていた。
    violations += _published_calculator_price_drift()

    # C7. ローカルの描画結果と公開中の計算機データがずれていないか（2026-11-27 追加）
    #     11-26 の課題199: /tmp/site の models.json が61件・公開は59件。C1/C5 は
    #     「公開中の現物」しか見ないので、**描いて公開し忘れた**状態は緑のままだった。
    violations += _local_vs_published_models_gap()

    # C6. トップの「直近の更新」が台帳の最新イベントと一致するか（2026-11-22 追加）
    #     /changelog/ を新しい site_events から描き直しても、トップの
    #     「直近の更新」ブロックは render_home が別に描く。片方だけ公開すると
    #     「更新履歴は11-22・トップは11-21」という食い違いが残る。
    violations += _published_home_gaps()

    return {
        "violations": violations,
        "summary": "公開契約チェック: 違反 %d 件" % len(violations),
        "ok": not violations,
    }


def _published_calculator_gaps() -> list:
    """公開中の data/models.json に無い「台帳のGAモデル」を返す。

    台帳（/workspace/data/facts.json）と公開中の現物を突き合わせる。台帳が
    読めないときは何も言わない（誤検知で日次を止めない）。
    """
    import unicodedata

    def _n(text: str) -> str:
        return unicodedata.normalize("NFKC", str(text)).lower().replace(" ", "")

    try:
        with open(os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json"),
                  encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        return []
    status, body, _err = _http_get(f"{LLM_SITE_URL}/{DATA_MODELS_KEY}")
    if status != 200:
        return []          # 取得失敗は C1 が報告する
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    have = _n(" ".join(str(m.get("name", "")) for m in payload.get("models", [])
                       if isinstance(m, dict)))
    gaps = []
    for mid, r in sorted((facts.get("models") or {}).items()):
        if (r.get("status") or "") != "ga":
            continue
        price = r.get("price") or {}
        if price.get("input") is None or price.get("output") is None:
            continue       # 単価が無いのは C1 側（ga-without-price）の担当
        # 業種別構成は計算機に入れない決定（2026-11-26）。C1（validate_calculator_models）
        # が公開を拒否するので、ここで「無い」と叫ぶと**永久に直せない違反**になる
        # （2026-11-28 追加）。
        if any(_n(p) in _n("%s %s" % (price.get("name") or "", mid))
               for p in CALC_EXCLUDED_NAME_PATTERNS):
            continue
        # 台帳の名前は「Claude Fable 5.2 / Mythos 5.2」のように別名を含むことが
        # あり、計算機側は price.name（"Claude Fable 5.2"）で登録されている。
        # スラッシュ区切りの別名・price.name・id のどれかで一致すれば OK。
        cands = [price.get("name") or ""]
        for k in ("ja", "en"):
            cands += [x.strip() for x in str((r.get("names") or {}).get(k) or "").split("/")]
        cands += [mid]
        if any(_n(c) and _n(c) in have for c in cands):
            continue
        gaps.append("%s: 台帳はGAだが公開中の計算機データに無い"
                    "（render で models.json が変わったのに公開されていない疑い）"
                    " → publish_and_verify で描画し直して公開する" % mid)
    return gaps[:10]


def _published_calculator_price_drift() -> list:
    """公開中の計算機データの**単価**が台帳より古くないか（2026-12-01 追加）。

    なぜ:
        11-30 で終わった導入価格（Gemini 4 Argon/Carbon $2/$10、GPT-5.6 Sol $4/$20）が
        12-01 のランでも /data/models.json に残っていた。料金表（HTML）は台帳から
        描き直されて $4/$20 になっていたのに、計算機のデータは「無いモデルを足す」
        だけの実装だったため既存行が 11-30 のまま固定されていた。
        C1（スキーマ）も C5（台帳の GA が公開中にあるか）も**名前の有無**しか
        見ていないので、値が違っても全部緑だった。

    規則は `render_site.calc_price_targets` と同じ。次は判定しない:
      ・計算機に同じ名前の行が2本以上ある（DeepSeek のオフピーク/ピーク行）
      ・台帳に同じ名前で違う単価が2つ以上ある（どちらが正か決められない）
      ・台帳の shown_on に calculator が無い（計算機に出さない決定）
    """
    import unicodedata

    def _n(text) -> str:
        return unicodedata.normalize("NFKC", str(text)).lower().replace(" ", "")

    try:
        with open(os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json"),
                  encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        return []
    status, body, _err = _http_get(f"{LLM_SITE_URL}/{DATA_MODELS_KEY}")
    if status != 200:
        return []                     # 取得失敗は C1 が報告する
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    rows = [m for m in (payload.get("models") or []) if isinstance(m, dict)]
    by_name: dict = {}
    for mid, r in sorted((facts.get("models") or {}).items()):
        if not isinstance(r, dict):
            continue
        p = r.get("price") or {}
        if p.get("input") is None or p.get("output") is None:
            continue
        if "shown_on" in r and "calculator" not in (r.get("shown_on") or []):
            continue
        name = p.get("name") or ((r.get("names") or {}).get("ja") or "")
        if _n(name):
            by_name.setdefault(_n(name), []).append(p)
    rows_by_name: dict = {}
    for i, row in enumerate(rows):
        rows_by_name.setdefault(_n(row.get("name") or ""), []).append(i)
    out = []
    for key, cands in by_name.items():
        idx = rows_by_name.get(key) or []
        if len(idx) != 1:
            continue
        vals = {(float(p["input"]), float(p["output"])) for p in cands}
        if len(vals) != 1:
            continue
        row = rows[idx[0]]
        want = vals.pop()
        try:
            got = (float(row.get("input")), float(row.get("output")))
        except (TypeError, ValueError):
            continue
        if got != want:
            out.append("%s: %s の単価 $%s/$%s が台帳 $%s/$%s と違う"
                       "（料金改定・導入価格の終了が計算機に届いていない）"
                       " → publish_and_verify で data/models.json を描き直して公開する"
                       % (DATA_MODELS_KEY, row.get("name"), got[0], got[1], want[0], want[1]))
    return out[:10]


def _local_vs_published_models_gap() -> list:
    """ローカルの描画結果と公開中の計算機データの差を返す（2026-11-27 追加）。

    なぜ:
        11-26 の日報（課題199）は「/tmp/site の data/models.json が61件、公開は
        59件。計算機が2モデル遅れている可能性がある。**契約チェックは通っている
        から、表が欠けても誰も叫ばない**」と書いた。C1（スキーマ）も C5（台帳の
        GA モデルが公開中にあるか）も**公開中の現物しか見ない**ので、描画したのに
        公開し忘れた状態は検出できない。ここで初めて「ローカル vs 公開」を見る。

    ローカルが無い（site_download 前）・公開が取れない場合は何も言わない
    （C1 側が報告する。誤検知で日次を止めない）。
    """
    import unicodedata

    def _n(text) -> str:
        return unicodedata.normalize("NFKC", str(text)).lower().replace(" ", "")

    path = os.path.join(SITE_LOCAL_DIR, DATA_MODELS_KEY)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            local = json.load(fh)
    except Exception:  # noqa: BLE001
        return ["%s: ローカルのファイルがJSONとして読めない（描画が壊れている疑い）"
                % DATA_MODELS_KEY]
    status, body, _err = _http_get(f"{LLM_SITE_URL}/{DATA_MODELS_KEY}")
    if status != 200:
        return []                     # 取得失敗は C1 が報告する
    try:
        live = json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    local_rows = [m for m in (local.get("models") or []) if isinstance(m, dict)]
    live_names = {_n(m.get("name", "")) for m in (live.get("models") or [])
                  if isinstance(m, dict)}
    missing = [m.get("name", "?") for m in local_rows if _n(m.get("name", "")) not in live_names]
    if not missing:
        return []
    return ["%s: ローカルに %d 行・公開は %d 行。ローカルにしか無いモデル: %s"
            "（描画したのに公開していない）→ publish_and_verify で "
            "data/models.json も公開する"
            % (DATA_MODELS_KEY, len(local_rows), len(live_names),
               ", ".join(missing[:6]))]


def _published_home_gaps() -> list:
    """トップの「直近の更新」が台帳より古いままなら指摘する（2026-11-22 追加）。

    なぜ:
        /changelog/ を新しい site_events から描き直しても、トップの
        「直近の更新」は `render_home` が別に描く。11-22 は更新履歴だけ直して
        トップを公開し忘れ、「更新履歴は11-22・トップは11-21」という
        食い違いが残った（どちらも HTTP 200 で日付以外は正常に見える）。
    """
    try:
        with open(os.path.join(WORKSPACE_LOCAL_DIR, "data", "facts.json"),
                  encoding="utf-8") as fh:
            facts = json.load(fh)
    except Exception:  # noqa: BLE001
        return []
    latest = _ledger_latest_event_date(facts)
    if not latest:
        return []
    gaps = []
    for url_rel, label in (("", "index.html"), ("en/", "en/index.html")):
        status, body, _err = _http_get(LLM_SITE_URL.rstrip("/") + "/" + url_rel)
        if status != 200:
            continue            # 疎通は C4 が報告する
        top = _top_latest_event_date(body.decode("utf-8", "replace"))
        if top and top < latest:
            gaps.append("%s: トップの「直近の更新」が %s のまま（台帳の最新は %s）"
                        " → refresh_entrypoints() で描き直して公開する"
                        % (label, top, latest))
    return gaps


def _restore_published_data_file(key: str = DATA_MODELS_KEY, dry_run: bool = False) -> dict:
    """公開中の計算機データを、契約合格済みベースラインから復元する（許可キー限定）。"""
    key = key.strip("/")
    if key != DATA_MODELS_KEY:
        return {"status": "rejected", "reason": "復元できるのは %s のみです" % DATA_MODELS_KEY}
    if not os.path.exists(BASELINE_MODELS_PATH):
        return {"status": "failed",
                "reason": "ベースラインが無いため復元できません: %s" % BASELINE_MODELS_PATH}
    with open(BASELINE_MODELS_PATH, "rb") as fh:
        baseline = fh.read()
    base_errors = _site_data_errors(key, baseline)
    if base_errors:
        return {"status": "failed", "reason": "ベースライン自体が契約違反です（要調査）",
                "errors": base_errors}

    s3 = boto3.client("s3", region_name=AWS_REGION)
    try:
        live = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=key)["Body"].read()
        live_errors = _site_data_errors(key, live)
    except Exception as e:  # noqa: BLE001
        live_errors = ["公開中のファイルを取得できません: %s" % e]
    if not live_errors:
        return {"status": "skipped", "reason": "公開中のデータは契約を満たしています（復元不要）"}
    if dry_run:
        return {"status": "dry_run", "reason": "復元が必要", "live_errors": live_errors}

    s3.put_object(Bucket=LLM_SITE_BUCKET, Key=key, Body=baseline,
                  ContentType=_content_type(key), CacheControl=_cache_control(key))
    _invalidation_paths.append("/" + key)
    flush_invalidations()
    return {"status": "restored", "key": key, "bytes": len(baseline),
            "live_errors": live_errors, "baseline": BASELINE_MODELS_PATH}


@tool
def verify_published_contracts() -> str:
    """公開中サイトの契約（計算機データのスキーマ・計算機ページの配線・sitemap整合・主要ページの疎通）を検査する。

    毎朝のランで自動実行され、日報にも結果が出る。公開後や異常時の単体確認にも使える。
    """
    res = check_published_contracts()
    lines = [res["summary"]]
    if res["violations"]:
        lines += ["  - %s" % v for v in res["violations"][:30]]
        if DATA_MODELS_KEY in " ".join(res["violations"]):
            lines.append("  → restore_published_data_file() で計算機データを復元できる"
                         "（ベースラインが正常な場合のみ）")
    else:
        lines.append("  公開サイトは契約を満たしています")
    return "\n".join(lines)


@tool
def restore_published_data_file(key: str = DATA_MODELS_KEY, dry_run: bool = False) -> dict:
    """公開中の計算機データが壊れている場合、ワークスペースのベースラインから復元する。

    許可キーは data/models.json のみ。ベースラインが契約検証に通らない場合は復元しない
    （誤った内容で上書きしないため）。料金内容の更新はエンジニアの通常作業で行う。

    Args:
        key: 復元対象（data/models.json のみ許可）
        dry_run: True なら判定だけして書き込まない
    """
    return _restore_published_data_file(key, dry_run)


@tool
def refresh_entrypoints(dry_run: bool = False) -> dict:
    """トップ・/changelog/・sitemap を台帳から描き直して公開する（決定論的・LLMコスト0）。

    なぜ:
        2026-11-22、/changelog/ だけを新しい site_events から直して、
        トップの「直近の更新」を公開し忘れた（11-21のまま残った）。
        どちらも同じ台帳（`changelog_events`）から描くので、**まとめて作り直す**。

    何をするか:
        1. render_site（workspace の tools/render_site.py）を実行
        2. 変わったら index.html・en/index.html・/changelog/ 日英・sitemap.xml・
           data/changelog.json を公開（HTMLを含むので invalidation は `/*`）

    Args:
        dry_run: True なら描画だけして公開しない
    """
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    if dry_run:
        try:
            return {"status": "dry_run", "rendered": _render_site_from_ledger(base_dir)}
        except Exception as e:  # noqa: BLE001
            return {"status": "failed", "reason": "描画に失敗: %s" % e}
    s3 = boto3.client("s3", region_name=AWS_REGION)
    try:
        published = _render_and_publish_entrypoints(base_dir, s3)
    except Exception as e:  # noqa: BLE001
        return {"status": "failed", "reason": "描画・公開に失敗: %s" % e}
    try:
        flush_invalidations()
    except Exception as e:  # noqa: BLE001
        logger.error("invalidation に失敗（公開は完了）: %s", e)
        return {"status": "refreshed_invalidation_failed", "published": published,
                "error": str(e)}
    return {
        "status": "refreshed" if published else "skipped",
        "published": published,
        "reason": ("トップ・更新履歴・sitemap を台帳から作り直しました"
                   if published else "台帳と一致しているため変更なし"),
    }


@tool
def get_budget_status() -> dict:
    """当月のLLM費用と予算残額を確認する。"""
    return budget.check_budget()


@tool
def update_akira_config(key: str, content: str, note: str = "") -> dict:
    """Akira自身の設定（教訓/skills/サイト計画）を書き換える。
    翌日のFargate起動時から反映される。

    Args:
        key: "lessons"（過去の自分からの教訓。システムプロンプト末尾に合成される。
             古い教訓の整理・削除も可）/ "skill#<名前>" / "site_plan" のいずれか。
             システムプロンプトの既定部分はコード管理のため書き換え不可
        content: 新しい内容（全文）
        note: 変更理由のメモ
    """
    if key not in ("lessons", "site_plan") and not key.startswith("skill#"):
        return {
            "status": "rejected",
            "reason": "keyは lessons / site_plan / skill#<名前> のみ。既定のシステムプロンプトは書き換え不可",
        }
    limit = 4000 if key == "lessons" else 8000
    if len(content) > limit:
        return {
            "status": "rejected",
            "reason": ("%sは%d文字以内（現在%d字）。古い記録は archive に退避し、"
                       "要点だけ残して整理すること。規則は prompts.py の SITE_RULES に"
                       "あるので site_plan に再掲しない。"
                       % (key, limit, len(content))),
        }
    config_store.save_config(key, content, note)
    return {"status": "saved", "key": key, "effective": "翌日起動時から"}


@tool
def get_site_plan() -> str:
    """サイト運営計画（site_plan）を読む。作業の優先順位・予定タスク・過去の指摘事項はこれに従う。

    作業開始時に確認し、完了したら update_akira_config(key="site_plan") で対応状況を更新する。
    """
    return config_store.load_config("site_plan") or "（site_planは未設定）"


# =====================================================================
# GCP Workload Identity（AWS→GCPキーレス連携）
# GA4/BigQuery MCPが使う（main.py _wi_env()経由）。画像生成はGemini Developer APIに
# 切替済みのため、ここではWI構成ファイルの生成のみを行う
# =====================================================================
def _write_gcp_wi_config_file() -> str:
    """WI構成テンプレートからregion_url/urlを除いたADC設定ファイルを生成する（環境変数は一切変更しない）。

    【2026-07-09 検証済み】ECS FargateはEC2版IMDS(169.254.169.254)に到達できないため、
    credential_source.url/region_url/imdsv2_session_token_url経由の自動取得は使えない
    （実機テストで get_account_summaries / list_dataset_ids の呼び出しがいずれも
    `dial tcp 169.254.169.254:80: connect: invalid argument` で失敗することを確認済み）。
    そのためboto3で取得した凍結クレデンシャルをAWS_ACCESS_KEY_ID等としてenv経由で
    明示的に渡す方式（IMDSを一切使わない）にしている。安易にIMDSv2方式へ戻さないこと。
    """
    template_path = os.getenv("GCP_WORKLOAD_IDENTITY_TEMPLATE")
    if not template_path:
        raise RuntimeError("GCP_WORKLOAD_IDENTITY_TEMPLATE が未設定です。")

    with open(template_path) as f:
        config = json.load(f)
    for field in ("region_url", "url"):
        config.get("credential_source", {}).pop(field, None)

    config_file = os.path.abspath("gcp-workload-config.json")
    with open(config_file, "w") as f:
        json.dump(config, f, indent=2)
    return config_file


# =====================================================================
# 画像生成（Gemini Developer API / GEMINI_API_KEY）
# =====================================================================
@tool
def generate_and_publish_image(purpose: str, site_path: str) -> dict:
    """画像を生成してサイトに公開する（Gemini子育てママ用ツール）。

    Args:
        purpose: 画像の目的・内容（例: "LLM料金比較ページのOGP画像。サイト名 LLM Data Hub を含む"）
        site_path: 公開先パス（例: "assets/ogp-pricing.png"）

    Returns:
        dict: status, url
    """
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY が未設定です。")

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"])
    resp = client.models.generate_content(
        model=IMAGE_MODEL_ID,
        contents=f"次の目的のWeb用画像を1枚生成してください。\n目的: {purpose}",
        config=config,
    )

    image_bytes, mime = None, "image/png"
    for part in resp.candidates[0].content.parts:
        if getattr(part, "inline_data", None) and part.inline_data.data:
            image_bytes = part.inline_data.data
            mime = part.inline_data.mime_type or mime
    if not image_bytes:
        return {"status": "failed", "reason": "画像データが返却されませんでした"}

    site_path = site_path.lstrip("/")
    s3 = boto3.client("s3", region_name=AWS_REGION)
    s3.put_object(Bucket=LLM_SITE_BUCKET, Key=site_path, Body=image_bytes,
                  ContentType=mime, CacheControl=_cache_control(site_path))
    _invalidation_paths.append(f"/{site_path}")

    budget.record_usage(IMAGE_MODEL_ID, 0, 0, images=1, purpose=f"image: {purpose[:100]}")
    return {"status": "published", "url": f"{LLM_SITE_URL}/{site_path}"}


# =====================================================================
# スクリーンショット取得（ApiFlash）+ 画像読み取り
# =====================================================================
def _cache_bust(url: str) -> str:
    """URLに `_cb=<epoch ms>` を足す。**ブラウザ・外部サービスのキャッシュ用**。

    注意（2026-12-02 実測）:
        このサイトのディストリビューションは Managed-CachingOptimized で
        `QueryStringBehavior=none`（クエリ文字列はキャッシュキーに入らない）ため、
        `?v=`/`_cb=` では **CloudFront のキャッシュを跨げない**。実測でも
        `?_cb=111 / 222 / 333` はすべて同じエントリの `x-cache: Hit` を返し、
        `Cache-Control: no-cache` 要求ヘッダも無視された（age が据え置き）。
        効くのは「ブラウザで開き直す」「SNSのクローラに別URLと見せる」場合だけ。
        CDNのTTLを待たずに最新を見たいときは `_fresh_url()` を使う。

    http(s) 以外（file: など）はそのまま返す。
    """
    try:
        from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

        p = urlsplit(url)
        if p.scheme not in ("http", "https"):
            return url
        q = dict(parse_qsl(p.query, keep_blank_values=True))
        q["_cb"] = str(int(time.time() * 1000))
        return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), p.fragment))
    except Exception:  # noqa: BLE001
        return url


def _fresh_url(url: str) -> tuple:
    """CDNのTTLを待たずに「今」のオブジェクトを見るためのURLを返す（2026-12-02）。

    なぜ:
        クエリ文字列はキャッシュキーに入っていない（QueryStringBehavior=none）ので、
        `?v=`/`_cb=` では **CloudFront を跨げない**（実測）。TTLを待たずに最新を
        見るには「別のキー」にするしかないため、S3上に一時コピーを作ってそのURLを
        返す。新キーは必ずキャッシュミスになるので、max-age に関係なく最新が返る。

    戻り値: (URL, 後始末するS3キー or None)。呼び出し側は使い終わったら
            `_drop_preview(key)` を呼ぶこと。自サイト以外のURLは従来どおり
            `_cache_bust` を付けて返す（後始末なし）。
    """
    from urllib.parse import urlsplit

    try:
        p = urlsplit(url)
        site_host = LLM_SITE_URL.split("://", 1)[-1].strip("/")
        if p.netloc != site_host:
            return _cache_bust(url), None
        path = p.path or "/"
        seg = path.rsplit("/", 1)[-1]
        if "." not in seg:                      # /pricing → /pricing/index.html
            path = path.rstrip("/") + "/index.html"
        key = path.lstrip("/")
        s3 = boto3.client("s3", region_name=AWS_REGION)
        head = s3.head_object(Bucket=LLM_SITE_BUCKET, Key=key)
        preview_key = "_preview/%d-%s/%s" % (
            int(time.time() * 1000), os.urandom(4).hex(), key)
        s3.copy_object(
            Bucket=LLM_SITE_BUCKET,
            Key=preview_key,
            CopySource={"Bucket": LLM_SITE_BUCKET, "Key": key},
            MetadataDirective="REPLACE",
            ContentType=head.get("ContentType", "text/html; charset=utf-8"),
            CacheControl="public, max-age=60",
        )
        return "%s/%s" % (LLM_SITE_URL.rstrip("/"), preview_key), preview_key
    except Exception:  # noqa: BLE001
        logger.debug("プレビュー用のコピーを作れませんでした: %s", url, exc_info=True)
        return _cache_bust(url), None


def _drop_preview(key: str) -> None:
    """`_fresh_url` が作った一時コピーを消す（失敗しても本処理は止めない）。"""
    try:
        boto3.client("s3", region_name=AWS_REGION).delete_object(
            Bucket=LLM_SITE_BUCKET, Key=key)
    except Exception:  # noqa: BLE001
        logger.debug("プレビュー用コピーを消せませんでした: %s", key, exc_info=True)


@tool
def take_screenshot(url: str, site_path: str = "", wait_until: str = "page_loaded",
                    width: int = 1280, height: int = 720, fresh: bool = True) -> dict:
    """指定URLのスクリーンショットをApiFlashで取得し、ローカルに保存する。
    戻り値の path を image_reader ツールに渡すとLLMが画像を視認できる。
    UXチェックやデザイン確認などの「見た目を判断する」用途に使う。

    site_path を指定した場合のみS3にも公開する（指定なしならローカルパスのみ返す）。
    無料枠（月100枚まで）で運用中。エラー時は "FREE_TIER_EXHAUSTED" の可能性あり。

    Args:
        url: スクリーンショット対象のURL（必須）
        site_path: サイト保存先パス（例: "okamo/2026-07-06_openai.png"）。
                   指定した場合のみS3公開される。未指定ならローカルのみ
        wait_until: ページ読み込み待機条件。デフォルト "page_loaded"
        width: ビューポート幅（デフォルト1280）
        height: ビューポート高さ（デフォルト720）
        fresh: 最新の「今」を撮るか（既定True）。True のときS3に一時コピーを作り、
               その新キーを撮る（`?v=` はCloudFrontのキャッシュキーに入らないため
               効かない）。False は素のURL＋`_cb`。

    Returns:
        dict: path（ローカルファイルパス。image_readerに渡す）。
              site_path指定時は url（公開URL）も含む。失敗時は reason
    """
    import tempfile
    import urllib.request
    import urllib.parse

    access_key = os.getenv("APIFLASH_ACCESS_KEY", "")
    if not access_key:
        return {"status": "failed", "reason": "APIFLASH_ACCESS_KEY が未設定です"}

    # クエリ文字列はキャッシュキーに入らない（QueryStringBehavior=none）ため
    # `?v=`/`_cb=` ではCDNを跨げない。S3に一時コピーを作り、その新キーを撮る。
    target, preview_key = (_fresh_url(url) if fresh else (_cache_bust(url), None))
    params = {
        "access_key": access_key,
        "url": target,
        "wait_until": wait_until,
        "width": str(width),
        "height": str(height),
        "format": "png",
    }
    api_url = "https://api.apiflash.com/v1/urltoimage?" + urllib.parse.urlencode(params)

    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "Akira/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            image_bytes = resp.read()

        if len(image_bytes) < 200:
            try:
                err = json.loads(image_bytes.decode("utf-8"))
                return {"status": "failed", "reason": f"ApiFlash error: {err}"}
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

        # ローカル一時ファイルに保存（image_reader に渡す用）
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(image_bytes)
            local_path = f.name

        result: dict = {"status": "published", "path": local_path}

        # S3公開は site_path 指定時のみ
        if site_path:
            site_path = site_path.lstrip("/")
            s3 = boto3.client("s3", region_name=AWS_REGION)
            s3.put_object(Bucket=LLM_SITE_BUCKET, Key=site_path, Body=image_bytes,
                          ContentType="image/png",
                          CacheControl=_cache_control(site_path))
            _invalidation_paths.append(f"/{site_path}")
            result["url"] = f"{LLM_SITE_URL}/{site_path}"

        return result

    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:500]
        hint = ""
        if e.code == 402 or "quota" in body.lower():
            hint = "（無料枠上限の可能性があります）"
        return {"status": "failed", "reason": f"ApiFlash HTTP {e.code}: {body}{hint}"}
    except Exception as e:
        return {"status": "failed", "reason": str(e)}
    finally:
        # プレビュー用の一時コピーは必ず消す（_preview/ を溜めない）
        if preview_key:
            _drop_preview(preview_key)


@tool
def fetch_image_from_url(image_url: str, fresh: bool = True) -> dict:
    """URLから画像を取得し、Converse API形式（生バイナリ）で返す。
    image_reader はローカルファイルのみ対応のため、Web上の画像はURLから
    直接ダウンロードして一時ファイルに保存し、image_reader に渡す。
    image_reader が PIL でフォーマット検出と変換を行う。
    対応フォーマット: PNG, JPEG, GIF, WebP

    Args:
        image_url: 画像のURL（必須）
        fresh: 最新を取るか（既定True）。True のときS3に一時コピーを作り、その新キー
               から取得する（`_cb` はCloudFrontのキャッシュキーに入らないため効かない）。

    Returns:
        dict: LLM視認可能な画像データ（image_reader の生の戻り値）
    """
    import tempfile
    import requests
    from strands_tools import image_reader as _image_reader_module
    _image_reader = _image_reader_module.image_reader

    # 画像は max-age=3600 なので、CDNのTTLを待つと1時間古いものが見える。
    # 一時コピーの新キーから取る（取得が終わった時点で消してよい）。
    target, preview_key = (_fresh_url(image_url) if fresh
                           else (_cache_bust(image_url), None))
    content_type = ""
    try:
        response = requests.get(target, timeout=30)
        response.raise_for_status()
    finally:
        if preview_key:
            _drop_preview(preview_key)
    content_type = response.headers.get("Content-Type", "image/png").split(";")[0].strip()

    ext_map = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/gif": ".gif",
        "image/webp": ".webp",
    }
    ext = ext_map.get(content_type, ".png")

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
        f.write(response.content)
        tmp_path = f.name

    try:
        result = _image_reader({"toolUseId": "tmp", "input": {"image_path": tmp_path}})
    finally:
        os.unlink(tmp_path)

    return result


# =====================================================================
# 永続ワークスペース（Fargateの使い捨てFSをS3と同期して翌日に持ち越す）
# - restore_workspace(): タスク開始時に S3→ローカル全件復元（run_daily から呼ぶ）
# - save_workspace():    タスク終了時にローカル→S3保存（例外/タイムアウト時も finally で呼ぶ）
# - load_workspace_tools(): /workspace/tools/*.py の TOOL 変数を自作ツールとして自動登録
#
# 設計メモ:
# - バケットは非公開の akira-workspace（公開サイト用バケットはCloudFront経由で丸見えのため使わない）
# - 保存は upsert-only（リモート側の削除はしない）。誤って rm -rf してもS3の前回分は消えない
# - 除外: __pycache__/.git/node_modules/.venv、*.pyc、隠しファイル、editorの .bak
# =====================================================================
_WORKSPACE_EXCLUDE_DIRS = {"__pycache__", ".git", "node_modules", ".venv", ".uv-cache",
                            "trace"}   # trace は trace_store が直接 S3 へ書く（2026-12-06）


def _is_workspace_excluded(name: str) -> bool:
    """ワークスペースの同期から除外する作業ゴミ判定。"""
    return (
        name in _WORKSPACE_EXCLUDE_DIRS
        or name.startswith(".")
        or name.endswith((".pyc", ".pyo"))
        or _is_skipped_upload_name(name)
    )


def _collect_workspace_files(base_dir: str) -> list[dict]:
    """ワークスペース配下の同期対象ファイルを列挙する（除外適用済み）。

    Returns: [{"abs": 絶対パス, "rel": 相対パス, "size": バイト, "mtime": 更新時刻}]
    """
    out = []
    for root, dirs, names in os.walk(base_dir):
        dirs[:] = [d for d in dirs if not _is_workspace_excluded(d)]
        for name in names:
            if _is_workspace_excluded(name):
                continue
            abs_path = os.path.join(root, name)
            try:
                st = os.stat(abs_path)
            except OSError:
                continue
            out.append({
                "abs": abs_path,
                "rel": os.path.relpath(abs_path, base_dir).replace(os.sep, "/"),
                "size": st.st_size,
                "mtime": st.st_mtime,
            })
    return out


def restore_workspace() -> dict:
    """S3のワークスペースをローカルに全件復元する（タスク開始時に呼ぶ）。

    バケット未作成・空でもエラーにせず失敗ステータスを返す（日次運用を止めない）。

    2026-12-06: `trace/` を除外した。trace_store が S3 へ直接書く（保存は
        workspace 同期ではない）ので、復元する必要がない。除外前は
        6,590件中 5,989件が trace で、**順次ダウンロードに30分以上**かかり、
        作業デッドライン（60分）を起動だけで削っていた（手動ランが40分停止した）。
    """
    base_dir = os.path.abspath(WORKSPACE_LOCAL_DIR)
    os.makedirs(base_dir, exist_ok=True)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    keys: list[str] = []
    kwargs: dict = {"Bucket": WORKSPACE_BUCKET}
    try:
        while True:
            resp = s3.list_objects_v2(**kwargs)
            keys += [o["Key"] for o in resp.get("Contents", [])]
            if not resp.get("IsTruncated"):
                break
            kwargs["ContinuationToken"] = resp["NextContinuationToken"]
    except s3.exceptions.NoSuchBucket:
        return {"status": "failed", "reason": f"バケット未作成: {WORKSPACE_BUCKET}"}
    except boto3.exceptions.Boto3Error as e:
        return {"status": "failed", "reason": f"S3 list 失敗: {e}"}

    restored = []
    for key in keys:
        parts = key.split("/")
        if any(_is_workspace_excluded(p) for p in parts) or key.endswith("/"):
            continue
        local = os.path.join(base_dir, key)
        os.makedirs(os.path.dirname(local), exist_ok=True)
        s3.download_file(WORKSPACE_BUCKET, key, local)
        restored.append(key)
    return {"status": "restored", "dest_dir": base_dir, "count": len(restored)}


def save_workspace() -> dict:
    """ローカルワークスペースをS3へ保存する（タスク終了時に finally で呼ぶ）。

    - 新しいファイルから優先してアップロードし、合計上限（WORKSPACE_MAX_TOTAL_BYTES）を
      超えた分は保存せず報告する（1ファイル上限 WORKSPACE_MAX_FILE_BYTES も同様）
    - upsert-only: S3上の既存ファイルを削除しない（誤削除に強い。不要になったら
      エンジニアに明示的に報告してもらう運用）
    """
    base_dir = os.path.abspath(WORKSPACE_LOCAL_DIR)
    if not os.path.isdir(base_dir):
        return {"status": "skipped", "reason": "ローカルワークスペースが存在しません"}

    files = _collect_workspace_files(base_dir)
    if not files:
        return {"status": "skipped", "reason": "保存対象なし"}

    oversized = [f["rel"] for f in files if f["size"] > WORKSPACE_MAX_FILE_BYTES]
    files = [f for f in files if f["size"] <= WORKSPACE_MAX_FILE_BYTES]
    files.sort(key=lambda f: f["mtime"], reverse=True)  # 新しいものを優先

    s3 = boto3.client("s3", region_name=AWS_REGION)
    uploaded, total, capped = [], 0, []
    try:
        for f in files:
            if total + f["size"] > WORKSPACE_MAX_TOTAL_BYTES:
                capped.append(f["rel"])
                continue
            s3.upload_file(f["abs"], WORKSPACE_BUCKET, f["rel"])
            total += f["size"]
            uploaded.append(f["rel"])
    except boto3.exceptions.Boto3Error as e:
        return {"status": "failed", "reason": f"S3 upload 失敗: {e}", "uploaded": uploaded}
    result = {"status": "saved", "count": len(uploaded), "total_bytes": total, "uploaded": uploaded}
    if oversized:
        result["skipped_oversized"] = oversized
    if capped:
        result["skipped_total_cap"] = capped
    return result


# --- ワークスペースのバックアップ整理（2026-09-27 追加）------------------------------
# notes/backup-* は日付つきスナップショット。放っておくと増え続け「どれが正か」が
# 分からなくなる（2026-09-27時点で notes/backup-* は89ファイル・1.79MB、バケット全体では
# 旧バージョンが634件）。古い世代だけを消す道具を用意する。
# 削除対象は notes/backup で始まる日付つきキーのみ。IAM の DeleteObject も
# arn:aws:s3:::akira-workspace/notes/backup* に限定してある
# （backup- と backup_ の両方。notes/ 全体や他プレフィックスは対象外）。
# backup-* だと backup_ 世代が AccessDenied になり、整理全体が例外で落ちる。
# （ワークスペース全体は upsert-only のまま＝「消えない」安全設計は維持。
#  2026-09-27の計算機事故はこの設計に救われた）。
# 安全弁: 日付が読めないキーには触らない／最新世代は必ず残す／keep_days は最低3日。
WORKSPACE_BACKUP_PREFIX = "notes/backup"
BACKUP_KEEP_DAYS_MIN = 3
_BACKUP_DATE_RE = re.compile(r"backup[-_](\d{4})-?(\d{2})-?(\d{2})")


def _backup_generation(key: str) -> tuple[str, str] | None:
    """バックアップのキーから (世代キー, 日付YYYY-MM-DD) を返す。判定できなければ None。

    対応する命名: notes/backup-2026-09-15/<file> / notes/backup_20260925/<file> /
    notes/backup_20260927_index.html（単体ファイル形式）
    """
    if not key.startswith(WORKSPACE_BACKUP_PREFIX):
        return None
    m = _BACKUP_DATE_RE.search(key)
    if not m:
        return None
    try:
        iso = date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None
    return key[: m.end()], iso


def _rotate_workspace_backups(keep_days: int = 7, dry_run: bool = False) -> dict:
    """notes/backup-* の古い世代を削除する（最新世代は必ず残す）。"""
    keep_days = max(BACKUP_KEEP_DAYS_MIN, int(keep_days))
    s3 = boto3.client("s3", region_name=AWS_REGION)
    keys: list[str] = []
    kwargs: dict = {"Bucket": WORKSPACE_BUCKET, "Prefix": WORKSPACE_BACKUP_PREFIX}
    while True:
        resp = s3.list_objects_v2(**kwargs)
        keys += [o["Key"] for o in resp.get("Contents", [])]
        if not resp.get("IsTruncated"):
            break
        kwargs["ContinuationToken"] = resp["NextContinuationToken"]

    gens: dict[str, str] = {}
    for key in keys:
        got = _backup_generation(key)
        if not got:
            continue
        gen, iso = got
        if gen not in gens or iso > gens[gen]:
            gens[gen] = iso
    if not gens:
        return {"status": "skipped", "reason": "日付つきバックアップなし",
                "kept_generations": [], "deleted_count": 0}

    newest = max(gens.values())
    newest_gens = {g for g, d in gens.items() if d == newest}
    cutoff = (date.fromisoformat(newest) - timedelta(days=keep_days)).isoformat()
    to_delete = [g for g, d in gens.items()
                 if d < cutoff and g not in newest_gens]  # 最新世代は無条件で残す
    kept = sorted(g for g in gens if g not in to_delete)

    if dry_run:
        return {"status": "dry_run", "newest": newest, "cutoff": cutoff,
                "kept_generations": kept, "delete_generations": sorted(to_delete),
                "delete_files": sum(1 for k in keys
                                    if any(k.startswith(g) for g in to_delete))}

    deleted: list[str] = []
    for gen in to_delete:
        for key in [k for k in keys if k.startswith(gen)]:
            if not key.startswith(WORKSPACE_BACKUP_PREFIX):  # 二重の安全弁
                continue
            s3.delete_object(Bucket=WORKSPACE_BUCKET, Key=key)
            deleted.append(key)
    return {"status": "rotated", "newest": newest, "cutoff": cutoff,
            "deleted_count": len(deleted), "deleted_generations": sorted(to_delete),
            "kept_generations": kept, "deleted": deleted[:20]}


@tool
def rotate_workspace_backups(keep_days: int = 7, dry_run: bool = False) -> dict:
    """バックアップ（notes/backup-*）の古い世代を削除してワークスペースを整理する。

    最新世代より keep_days 日より古い世代だけを削除する。最新世代と日付が読めない
    キーには触らない。削除できるのは notes/backup で始まるキーのみ
    （backup- と backup_。IAM も notes/backup* に限定済み）。

    Args:
        keep_days: 残す日数（最低3日。既定7日）
        dry_run: True なら削除せず対象だけ報告する
    """
    return _rotate_workspace_backups(keep_days, dry_run)


def load_workspace_tools() -> list:
    """/workspace/tools/*.py を自作ツールとしてロードする。

    各ファイルは `from strands import tool` の @tool を付けた関数を
    モジュール変数 TOOL に代入して定義する（1ファイル1ツール）。
    - 1ファイルでもimportに失敗したらスキップして続行（1個の壊れたツールで
      日次実行全体を止めない）
    - 同名ツールの重複・上限件数（WORKSPACE_TOOLS_MAX）もガード

    「静かに落ちる」を止める（2026-11-28）:
        `tools/` には**ツールではないCLIスクリプト**が同居している
        （check_page_shape.py / check_sections.py / check_css_contract.py /
        check_site_integrity.py。self_check が subprocess で叩く）。従来は
        これらにも「@tool を付けた TOOL 変数が定義されていません」と出ていた。
        毎朝4件×2回、意味のない警告が並ぶと **本物のスキップが埋もれる**
        （2026-11-15 は site_upload の @tool が1行消えているのを人間が見落とし、
        「ツールが無い→boto3でバケット名を総当たり」の高コスト経路に逃避した）。
        → @tool を1つも持たないファイルは**スクリプトとして静かに飛ばし**、
          @tool はあるのに解決できない／import に失敗した**本物の異常だけ**
          WARNING を出して `workspace_tool_skips()` に残す（ミッションに載せる）。
    """
    import glob
    import importlib.util
    import sys

    _WORKSPACE_TOOL_SKIPS.clear()
    tools_dir = os.path.join(os.path.abspath(WORKSPACE_LOCAL_DIR), "tools")
    if not os.path.isdir(tools_dir):
        return []

    loaded: list = []
    seen_names: set[str] = set()
    for path in sorted(glob.glob(os.path.join(tools_dir, "*.py"))):
        if len(loaded) >= WORKSPACE_TOOLS_MAX:
            break
        stem = os.path.basename(path)[:-3]
        if stem.startswith("_"):
            continue  # _XXX.py は「まだ未完成」の合図として無視
        try:
            modname = f"akira_ws_tool_{stem}"
            spec = importlib.util.spec_from_file_location(modname, path)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[modname] = module
            spec.loader.exec_module(module)
            candidate = getattr(module, "TOOL", None)
            decorated = [
                v for v in vars(module).values()
                if hasattr(v, "tool_spec") and getattr(v, "tool_name", None)
            ]
            if candidate is None:
                # TOOL代入の書き忘れ対策: @tool 付き関数が1個だけならそれを TOOL とみなす
                # （複数ある場合は曖昧なのでスキップ。変数名からは意図が読めないため）
                if len(decorated) == 1:
                    candidate = decorated[0]
            if candidate is None or not hasattr(candidate, "tool_spec"):
                if not decorated:
                    # @tool を持たない＝ツールではなくCLIスクリプト。
                    # self_check / site_upload が subprocess で叩く想定なので静かに飛ばす。
                    continue
                raise ValueError(
                    "@tool が %d 個あり TOOL を決められません（1ファイル1ツール。"
                    "`TOOL = <関数名>` を書く）" % len(decorated))
            tool_name = getattr(candidate, "tool_name", stem)
            if tool_name in seen_names:
                continue  # 同名は先勝ち
            seen_names.add(tool_name)
            loaded.append(candidate)
        except Exception as e:
            name = os.path.basename(path)
            _WORKSPACE_TOOL_SKIPS.append({"file": name, "reason": str(e)})
            logger.warning("[workspace] ツールのロードをスキップ: %s: %s", name, e)
    return loaded


def workspace_tool_skips() -> list:
    """直前の `load_workspace_tools()` で**本当に落ちた**ツールの一覧。

    CLIスクリプト（@tool を持たないファイル）は含めない。
    """
    return list(_WORKSPACE_TOOL_SKIPS)


@tool
def list_workspace_files(rel_path: str = "") -> dict:
    """永続ワークスペース（翌日も残る持ち越し作業場）内のファイル一覧を返す。

    /workspace はタスク終了時にS3へ保存され、翌朝の起動時に自動復元される。
    前日までの cache/（一次情報スナップショット）・parts/（再利用素材）・
    drafts/（持ち越し原稿）・notes/（メモ）を探すのに使う。
    内容は file_read に絶対パス（例: /workspace/cache/pricing.md）で渡して読む。

    Args:
        rel_path: ワークスペースからの相対パス（例: "cache/"。空で全体）
    """
    base_dir = os.path.abspath(WORKSPACE_LOCAL_DIR)
    base = os.path.abspath(os.path.join(base_dir, rel_path.lstrip("/")))
    if base != base_dir and not base.startswith(base_dir + os.sep):
        return {"status": "failed", "reason": f"パスは {base_dir} 配下に限定されています: {rel_path}"}
    if not os.path.isdir(base):
        return {"status": "failed", "reason": f"ディレクトリが存在しません: {rel_path}"}
    files = []
    for root, _dirs, names in os.walk(base):
        for name in names:
            if _is_workspace_excluded(name):
                continue
            p = os.path.join(root, name)
            try:
                files.append({
                    "path": os.path.relpath(p, base_dir).replace(os.sep, "/"),
                    "size": os.path.getsize(p),
                })
            except OSError:
                continue
    files.sort(key=lambda f: f["path"])
    return {"status": "ok", "path": rel_path or "/", "count": len(files), "files": files}


# ---------------------------------------------------------------------------
# 公開と検証を1呼び出しにまとめる（2026-11-21 追加）
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 公開ゲートの追加分（2026-11-29）
#
# ① 内部プレースホルダの露出
#     11-29 のランは `/gemini-3-5-flash-lite/` のキービジュアルに
#     `?v=__QA__`（自分で置いた「あとで直す」の印）を**そのまま公開**した。
#     既存のゲートは単価・日付・構造しか見ていないので、こういう「作業用の
#     目印」は素通りする。目印は禁止する（後で直す前提の公開を許さない）。
# ② 新規ページの orphan（どこからもリンクされていない）
#     同じランで新2ページを公開したが、本文の内部リンクが0本だった。
#     `self_check` の site_integrity は ERROR 2 を出していたが、**公開の
#     ゲートには入っていなかった**ので、そのまま世に出た。新規ページだけ
#     公開前に止める（既存ページの借金は止めない）。
PLACEHOLDER_PATTERNS = (
    (r"__QA__", "内部プレースホルダ __QA__"),
    (r"\?v=__", "?v= に未確定の版（__）"),
    (r"\{\{[^}]{0,40}\}\}", "テンプレートの未展開 {{…}}"),
    (r"\{\{[^<]{0,40}$", "テンプレートの未展開 {{"),
    (r"\bTODO:", "TODO: の残置"),
    (r"\bFIXME\b", "FIXME の残置"),
    (r"lorem ipsum", "ダミー文（lorem ipsum）"),
)


def _placeholder_gate_errors(new_html: str) -> list:
    """公開HTMLに「作業用の目印」が残っていないか。"""
    hits = []
    for pat, label in PLACEHOLDER_PATTERNS:
        if re.search(pat, new_html, re.I if "lorem" in pat else 0):
            hits.append("PLACEHOLDER: %s が残っている。公開する前に確定値へ直す" % label)
    return hits


def _slug_of(rel: str) -> str:
    """`foo/index.html` → `foo`、`index.html` → ""。"""
    return rel[:-len("/index.html")] if rel.endswith("/index.html") else ""


def _orphan_gate_errors(base_dir: str, rel: str) -> list:
    """新規ページが他のページからリンクされているか（公開前に見る）。

    導線の作り方（ツールが走査する形）は check_site_integrity.py と同じ:
    `<a href>` の値から `?` `#` を落とし、`/x/` → `x/index.html` に正規化して
    比較する。sitemap.xml / llms.txt / OG は**導線に数えない**（読者は辿れない）。
    """
    slug = _slug_of(rel)
    if not slug:
        return []          # トップ自身は対象外
    base = os.path.abspath(base_dir)
    href_re = re.compile(r'href="([^"]+)"')
    for root, _dirs, files in os.walk(base):
        if "index.html" not in files:
            continue
        page = os.path.join(root, "index.html")
        page_rel = os.path.relpath(page, base).replace(os.sep, "/")
        if page_rel == rel:
            continue
        try:
            with open(page, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for href in href_re.findall(text):
            if href.startswith(("http", "#", "mailto:", "tel:", "javascript:")):
                continue
            path = href.split("#")[0].split("?")[0]
            if not path:
                continue
            if path.startswith("/"):
                key = path.lstrip("/")
            else:
                parent = os.path.dirname(page_rel)
                key = os.path.normpath(os.path.join(parent, path)).replace(os.sep, "/")
            if not key.endswith("/"):
                key += "/"
            if key == slug + "/":
                return []
    return ["ORPHAN: /%s/ へ他のページからリンクが1本も無い。料金表や一覧の"
            "該当行から導線を張ってから公開する（sitemap/OG/llms.txt は導線に"
            "数えない）" % slug]


# ---------------------------------------------------------------------------
# 公開対象の決定（HTML と それ以外）
# 2026-11-21: publish_and_verify が **HTML しか上げていなかった** ため、
# render が data/models.json を更新しても計算機だけ古いままだった
# （Gemini 4 Neon が /timeline/ /pricing/ には出るのに /calculator/ に無い）。
# 描画が変えたファイルは、HTML でなくても公開対象にする。
def _publish_targets(base_dir: str, rendered: list, paths: str = "") -> tuple:
    """(HTMLのリスト, HTML以外のリスト) を返す。重複は除く。"""
    html_targets: list[str] = []
    other_targets: list[str] = []

    def _add(rel: str) -> None:
        rel = rel.replace(os.sep, "/")
        (html_targets if rel.endswith(".html") else other_targets).append(rel)

    for rel in rendered or []:
        _add(rel)
    base = os.path.abspath(base_dir)
    for p in [x.strip() for x in (paths or "").split(",") if x.strip()]:
        # パスは base_dir 配下に限定する（SITE_LOCAL_DIR 固定にしない。テストや
        # 別ディレクトリへの描画でも同じ関数を使えるようにするため）
        f = os.path.abspath(p if os.path.isabs(p) else os.path.join(base, p.lstrip("/")))
        if f != base and not f.startswith(base + os.sep):
            raise ValueError("パスは %s 配下に限定されています: %s" % (base, p))
        if os.path.isdir(f):
            for root, _dirs, files in os.walk(f):
                for name in files:
                    if _is_skipped_upload_name(name):
                        continue
                    _add(os.path.relpath(os.path.join(root, name), base))
        else:
            if _is_skipped_upload_name(os.path.basename(f)):
                continue
            _add(os.path.relpath(f, base))

    def _uniq(items: list[str]) -> list[str]:
        seen, out = set(), []
        for t in items:
            if t.endswith("index.html"):
                if t in seen:
                    continue
                seen.add(t)
            elif t in seen:
                continue
            else:
                seen.add(t)
            out.append(t)
        return out

    return _uniq(html_targets), _uniq(other_targets)


def _same_as_s3(s3, key: str, local_path: str) -> bool:
    """S3 の現物とローカルが同一か（上げ直す必要が無いかの判定）。"""
    import hashlib

    try:
        head = s3.head_object(Bucket=LLM_SITE_BUCKET, Key=key)
    except Exception:  # noqa: BLE001
        return False
    try:
        if head.get("ContentLength") != os.path.getsize(local_path):
            return False
        etag = str(head.get("ETag", "")).strip('"')
        if "-" in etag:            # マルチパートは md5 ではない
            return False
        with open(local_path, "rb") as fh:
            return hashlib.md5(fh.read()).hexdigest() == etag
    except Exception:  # noqa: BLE001
        return False


def _url_for_rel(rel: str) -> str:
    """S3キー → 公開URL（index.html はディレクトリURLに寄せる）。"""
    if rel.endswith("index.html"):
        return LLM_SITE_URL.rstrip("/") + "/" + rel[: -len("index.html")]
    return LLM_SITE_URL.rstrip("/") + "/" + rel


def _verify_published(s3, base_dir: str, published: list) -> dict:
    """公開物の照合。**真実はS3**で見る（CDNのTTL待ちを「失敗」と数えない）。

    2026-12-02: 以前は公開URLを `?_cb=<epoch>` 付きで取り、ローカルと比べていた。
    しかしキャッシュポリシーが QueryStringBehavior=none でクエリはキャッシュキーに
    入らないため `_cb` はCDNを跨げない（実測: 別々の `_cb` が同じ `x-cache: Hit`、
    `Cache-Control: no-cache` も無視）。TTL300秒に対して待ちは最大45秒だったので、
    invalidation を打たないと**必ず mismatch（=公開できていないと誤認）**になった。

    返すもの:
        checked: 照合した件数
        mismatch: **S3の中身がローカルと違う**（本物の異常）
        pending: S3は正しいがCDNがまだ旧版（TTL待ち。失敗ではない）
        cdn_fresh: CDNも最新だった件数
    """
    import hashlib

    out: dict = {"checked": 0, "mismatch": [], "pending": [], "cdn_fresh": 0}
    for rel in published:
        out["checked"] += 1
        try:
            with open(os.path.join(base_dir, rel), "rb") as fh:
                want = hashlib.sha256(fh.read()).hexdigest()
            obj = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=rel)
            got = hashlib.sha256(obj["Body"].read()).hexdigest()
        except Exception as e:  # noqa: BLE001
            out["mismatch"].append({"path": "/" + rel,
                                    "note": "S3から読めない: %s" % str(e)[:120]})
            continue
        if got != want:
            out["mismatch"].append({"path": "/" + rel,
                                    "note": "S3の中身がローカルと違う"})
            continue
        # CDNは「まだ旧版か」だけ見る（TTL待ちは失敗ではない）
        try:
            req = urllib.request.Request(_url_for_rel(rel), method="HEAD")
            with urllib.request.urlopen(req, timeout=10) as resp:
                cdn_etag = (resp.headers.get("ETag") or "").strip('"')
                s3_etag = str(obj.get("ETag") or "").strip('"')
                if cdn_etag and cdn_etag == s3_etag:
                    out["cdn_fresh"] += 1
                else:
                    out["pending"].append({
                        "path": "/" + rel,
                        "note": "S3は最新・CDNは旧版（TTL待ち 最大300秒）"})
        except Exception as e:  # noqa: BLE001
            out["pending"].append({"path": "/" + rel,
                                   "note": "CDN確認できず: %s" % str(e)[:80]})
    return out


@tool
def publish_and_verify(paths: str = "", live: bool = True,
                       invalidate: bool = False) -> dict:
    """描画 → ゲート → 公開 → **S3での実物照合**（＋CDNの追随確認）を1回でやる。

    なぜ:
        2026-11-21 の実測で、エンジニアは1回の依頼で **83回**ツールを叩いていた。
        その大半は `render_site → check_* → site_upload → purge_cdn → verify_publish
        → 再確認` の**同じ手順の繰り返し**で、しかも「残り呼び出し数」を理由に
        依頼項目を自分で削っていた（2番が丸ごと落ちた）。
        手順が決まっているものは1つのツールに畳んで、判断の余地を減らす。

    何をするか:
        1. 台帳（data/facts.json）から timeline/pricing/changelog/トップを描画
        2. 公開する各HTMLに**公開ゲート**（ページ監査・構造の後退・決定論ゲート）を当てる
        3. 通ったものだけ S3 へアップロード（Cache-Control 付き）
        4. CloudFront の invalidation は**既定では打たない**（max-age で追随するため。
           打つのは invalidate=True のときだけ・`/*` 1パス）
        5. **S3の中身**がローカルと同一かを照合（CDNのTTL待ちは pending で失敗にしない）
        6. 結果を trace に残す

    Args:
        paths: 追加で公開したいパス（"china-ai/" や "pricing/index.html " をカンマ区切り）。
               空なら「描画で変わったファイル」だけを対象にする
        live: 公開後に S3 と CDN を照合するか（既定 true）
        invalidate: CDNを即時に消すか（既定 false）。true でも `/*` の1パスだけ
    """
    base_dir = os.path.abspath(SITE_LOCAL_DIR)
    s3 = boto3.client("s3", region_name=AWS_REGION)
    result: dict = {"rendered": [], "published": [], "rejected": [],
                    "live": {"checked": 0, "mismatch": [], "pending": []}}

    # 1. 描画（失敗しても公開は続ける）
    try:
        result["rendered"] = _render_site_from_ledger(base_dir)
    except Exception:  # noqa: BLE001
        logger.exception("描画に失敗（描画なしで続行）")

    # 2. 対象の決定（HTML はゲート、それ以外はデータ・アセットとして公開）
    try:
        uniq, other_news = _publish_targets(base_dir, result["rendered"], paths)
    except Exception as e:  # noqa: BLE001
        result["rejected"].append({"path": paths, "errors": ["パスが不正: %s" % e]})
        uniq, other_news = [], []

    # 3. ゲート（公開前の実物に対して）
    ok_targets = []
    prior: dict = {}          # rel -> {"old_html": str, "is_new": bool}（履歴登録に使う）
    for rel in uniq:
        f = os.path.join(base_dir, rel)
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                new_html = fh.read()
        except OSError:
            continue
        key = rel
        old_html = ""
        is_new = _s3_key_is_new(s3, key)
        if not is_new:
            try:
                old_html = s3.get_object(Bucket=LLM_SITE_BUCKET, Key=key)[
                    "Body"].read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                old_html = ""
        hits = _audit_gate_errors(base_dir, rel, new_html, old_html)
        if not hits and old_html:
            hits = _structure_gate_errors(rel, new_html, old_html)
        # 2026-11-29: プレースホルダは全ページ、orphan は新規ページだけ。
        hits = list(hits) + _placeholder_gate_errors(new_html)
        if is_new:
            hits += _orphan_gate_errors(base_dir, rel)
        if hits:
            result["rejected"].append({"key": rel, "errors": hits})
            continue
        prior[rel] = {"old_html": old_html, "is_new": is_new}
        ok_targets.append(rel)

    # 4. アップロード
    for rel in ok_targets:
        try:
            body, gate_errors = _gate_data_file(rel, os.path.join(base_dir, rel))
            if gate_errors:
                result["rejected"].append({"key": rel, "errors": gate_errors})
                continue
            if body is not None:
                s3.put_object(Bucket=LLM_SITE_BUCKET, Key=rel, Body=body,
                              ContentType=_content_type(rel),
                              CacheControl=_cache_control(rel))
                _save_models_baseline(body)
            else:
                s3.upload_file(os.path.join(base_dir, rel), LLM_SITE_BUCKET, rel,
                               ExtraArgs={"ContentType": _content_type(rel),
                                          "CacheControl": _cache_control(rel)})
            _invalidation_paths.append("/" + rel)
            result["published"].append(rel)
        except Exception as e:  # noqa: BLE001
            result["rejected"].append({"key": rel, "errors": ["upload: %s" % e]})

    # 4-b. HTML以外（data/*.json・sitemap.xml・llms.txt・style.css・画像）
    #      2026-11-21: ここが抜けていて、render が data/models.json を
    #      更新しても計算機だけ古いままだった。中身が同じなら上げない。
    if other_news:
        facts_hits = _facts_consistency_errors(base_dir) if any(
            r.endswith("models.json") for r in other_news) else []
        for rel in other_news:
            if rel.endswith("models.json") and facts_hits:
                result["rejected"].append({"key": rel, "errors": facts_hits[:6]})
                continue
            try:
                local = os.path.join(base_dir, rel)
                if _same_as_s3(s3, rel, local):
                    continue
            except Exception:  # noqa: BLE001
                continue
            if not os.path.exists(local):
                continue
            body, gate_errors = _gate_data_file(rel, local)
            if gate_errors:
                result["rejected"].append({"key": rel, "errors": gate_errors[:6]})
                continue
            try:
                if body is not None:
                    s3.put_object(Bucket=LLM_SITE_BUCKET, Key=rel, Body=body,
                                  ContentType=_content_type(rel),
                                  CacheControl=_cache_control(rel))
                else:
                    s3.upload_file(local, LLM_SITE_BUCKET, rel,
                                   ExtraArgs={"ContentType": _content_type(rel),
                                              "CacheControl": _cache_control(rel)})
                _invalidation_paths.append("/" + rel)
                result["published"].append(rel)
                if body is not None:
                    # 修復の原資を必ず最新の公開版に更新する（2026-11-28）
                    _save_models_baseline(body)
            except Exception as e:  # noqa: BLE001
                result["rejected"].append({"key": rel, "errors": ["upload: %s" % e]})

    # 4-c. 更新履歴（site_events）への登録と入り口の再公開（2026-11-22 追加）
    #      2026-11-21 に「儀式を1呼び出しに畳む」ため publish_and_verify を入れたが、
    #      site_upload がやっていた **中身が変わった既存ページを site_events に足す**
    #      処理が移されていなかった。そのため 11-22 のランは /pricing/ や
    #      /deepseek-v4-1-flash/ を更新したのに /changelog/ が 11-21 のまま＝
    #      「今日の更新が0件」になった（sitemap lastmod だけ 11-22 に進んで、
    #      中身が変わっていないことを誰も検出できなかった）。
    #      ここで site_upload と同じ登録・再描画を必ず通す。
    registered: list[str] = []
    updated_pages = []          # (slug, old_html, new_html)
    for rel in result["published"]:
        if not rel.endswith("index.html"):
            continue
        info = prior.get(rel) or {}
        try:
            if info.get("is_new"):
                reg = _register_site_event(rel, base_dir, is_new=True)
                if reg:
                    registered.append(reg)
                continue
            old_html = info.get("old_html") or ""
            if not old_html:
                continue
            with open(os.path.join(base_dir, rel), encoding="utf-8",
                      errors="replace") as fh:
                new_html = fh.read()
            if _content_signature(old_html) == _content_signature(new_html):
                continue
            slug = rel[: -len("/index.html")]
            if slug.startswith("en/"):
                slug = slug[3:]
            if slug and slug.split("/")[0] not in ("changelog", "glossary"):
                updated_pages.append((slug, old_html, new_html))
        except Exception:  # noqa: BLE001
            logger.exception("更新履歴の判定に失敗しました: %s", rel)
    try:
        registered += _register_site_updates(updated_pages)
    except Exception:  # noqa: BLE001
        logger.exception("更新履歴の自動登録に失敗しました")
    if registered:
        result["site_events_added"] = registered
        try:
            refreshed = _render_and_publish_entrypoints(base_dir, s3)
            if refreshed:
                result["entrypoints_refreshed"] = refreshed
                result["published"] += [r for r in refreshed
                                        if r not in result["published"]]
        except Exception:  # noqa: BLE001
            logger.exception("トップ・更新履歴の再描画に失敗しました")
    # 手で直したページも sitemap lastmod を公開時に揃える（site_upload と同じ）
    try:
        if result["published"] and _bump_sitemap_lastmod(
                base_dir, [r for r in result["published"] if r.endswith("index.html")], s3):
            result["sitemap"] = "lastmod updated"
            if "sitemap.xml" not in result["published"]:
                result["published"].append("sitemap.xml")
    except Exception:  # noqa: BLE001
        logger.exception("sitemap lastmod の更新に失敗しました（続行します）")

    # 5. invalidation（既定では打たない。打っても `/*` の1パスだけ）
    #    CDNの無効化パスは月1,000までしか無料でない（2026-12-02）。HTMLは max-age=300・
    #    画像は3600で自然に更新されるので既定は省略し、`invalidate=True` で即時反映する。
    #    ※ここで落ちても公開自体は終わっているので、例外は握って結果に載せる
    #      （2026-11-21: LLM_DIST_ID が空の環境で InvalidAction になりツールごと
    #       例外で落ちた。失敗は「失敗」と返すのが正しい）。
    if result["published"]:
        if len(result["published"]) > 15 or result.get("entrypoints_refreshed"):
            _invalidation_paths.append("/*")
        try:
            result["invalidation"] = flush_invalidations(
                force=invalidate, reason="publish_and_verify")
        except Exception as e:  # noqa: BLE001
            result["invalidation"] = "%s: %s" % (type(e).__name__, str(e)[:160])
            logger.error("invalidation に失敗（公開は完了）: %s", e)

    # 6. 実物照合（**真実はS3**。CDNのTTL待ちは pending であって失敗ではない）
    if live and result["published"]:
        result["live"] = _verify_published(s3, base_dir, result["published"])

    result["status"] = "ok" if not result["rejected"] and not result["live"]["mismatch"] else "partial"
    result["hint"] = ("published が空なら『変わっていない』か『ゲートで止まった』。"
                      "rejected の errors を読んで直す。mismatch は**S3とローカルが違う**"
                      "＝公開物が別物（ローカルのパスを確認）。pending はCDNのTTL待ち"
                      "（最大300秒）で失敗ではない。")
    try:
        import trace_store

        tr = trace_store.current()
        if tr:
            tr.event("publish", published=result["published"],
                     rejected=[r["key"] for r in result["rejected"]],
                     live_mismatch=len(result["live"]["mismatch"]))
            if result["rejected"]:
                tr.event("gate.result", ok=False, rejected=result["rejected"][:5])
    except Exception:  # noqa: BLE001
        pass
    return result


TOOL_publish_and_verify = publish_and_verify
