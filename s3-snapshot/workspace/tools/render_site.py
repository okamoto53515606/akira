"""事実台帳（data/facts.json）からサイトの構造物を生成する（決定論的・LLMコスト0）。

背景（2026-11-14）:
    /timeline/ は「新規エントリを末尾に追記する」運用だったため日付降順が崩れ、
    /en/timeline/ は凍結中に5件が欠落した。原因は「並び順と日英同期を人の手順に
    任せていた」こと。ここでは台帳を唯一の入力にして、並び順・日英同期・計算機データ・
    更新履歴を機械で決める。

生成するもの:
    1. /timeline/ と /en/timeline/ のエントリ順（released 降順。ja/en で同一順）
    2. /data/models.json（計算機用。既存の並びを保ち、台帳の値へ追随させ、
       台帳にあって無いものを先頭に追加）
    3. /data/changelog.json と /changelog/ ・ /en/changelog/
    4. sitemap.xml の lastmod / llms.txt の Updated

方針:
    - 文章（title/desc）はまだHTML側にある。ここが並べ替えるだけで、書き換えない。
    - 何度実行しても結果が変わらない（冪等）。変化が無ければファイルを書かない。

使い方:
    python3 render_site.py                     # SITE_LOCAL_DIR or /tmp/site、WORKSPACE_DIR or /workspace
    python3 render_site.py --check             # 変更があるかだけ表示（書き込まない）
    python3 render_site.py --site /path --workspace /path
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

from strands import tool

DEFAULT_SITE = os.environ.get("SITE_LOCAL_DIR", "") or "/tmp/site"
DEFAULT_WS = os.environ.get("WORKSPACE_DIR", "") or "/workspace"
FACTS_REL = "data/facts.json"
LAST_SHOWN_ON_UPDATED: list = []       # 直近の run で shown_on が変わったモデルid
JST = timezone(timedelta(hours=9))
# 2026-11-17: コンテナは UTC なので date.today() だと JST 05:00 のランで
# 「1日前」の日付が焼かれる（課題155）。サイトは日本時間で運用するので JST 固定。
TODAY = datetime.now(JST).date().isoformat()


def _date_text(lang: str) -> str:
    # 2026-11-17: TODAY と同じく JST 基準（コンテナは UTC）
    d = datetime.now(JST).date()
    return "%d年%d月%d日" % (d.year, d.month, d.day) if lang == "ja" else d.isoformat()

ART_RE = re.compile(r'<article class="tl-item[^"]*" id="([^"]+)">.*?</article>\n?', re.S)
# 見出し・説明文の書き戻し用（本文を取り出すので group が要る）
ART_BODY_RE = re.compile(r'(<article class="tl-item[^"]*" id="([^"]+)">)(.*?)(</article>)', re.S)
DIVIDER_RE = re.compile(r'<div class="year-divider">[^<]*</div>\n?')


# --------------------------------------------------------------------------- 台帳
def load_facts(ws: Path) -> dict:
    p = ws / FACTS_REL
    if not p.exists():
        raise SystemExit("facts.json not found: %s" % p)
    return json.loads(p.read_text(encoding="utf-8"))


def ordered_records(facts: dict):
    """released 降順。日付が無いものは末尾（同日内は id 昇順で安定）。"""
    recs = list(facts.get("models", {}).values())
    return sorted(recs, key=lambda r: (r.get("released") or "0000-00-00", r.get("id", "")), reverse=True)


# --------------------------------------------------------------------------- 1. timeline
def render_timeline_prose(site: Path, rel: str, lang: str, facts: dict) -> list:
    """見出しと説明文を台帳から書き戻す（2026-11-15 / R5）。

    これが無いと、同じ文章が ja/en の2つのHTMLに直書きされたままになり、
    「片方だけ直して片方が漏れる」事故が構造的に消えない（§8.5.3）。
    台帳が正で、HTMLは成果物。手でHTMLを直しても次回の描画で戻る。

    戻り値は「書き換えた記事のid」のリスト（0件なら往復で壊れていない証拠）。
    """
    path = site / rel
    html = path.read_text(encoding="utf-8")
    changed = []

    def patch(m):
        aid, body = m.group(2), m.group(3)
        rec = None
        for r in facts.get("models", {}).values():
            t = r.get("timeline") or {}
            if t.get("ja_id") == aid or t.get("en_id") == aid:
                rec = r
                break
        if rec is None:
            return m.group(0)
        t = rec.get("timeline") or {}
        want_title = (t.get("title_%s" % lang) or "").strip()
        want_desc = (t.get("desc_%s" % lang) or "").strip()
        new_body = body
        if want_title:
            tm = re.search(r'(<h2[^>]*class="tl-title"[^>]*>)(.*?)(</h2>)', new_body, re.S)
            if tm:
                new_body = (new_body[:tm.start(2)] + escape(want_title)
                            + new_body[tm.end(2):])
        if want_desc:
            dm = re.search(r'(<p class="tl-desc">)(.*?)(</p>)', new_body, re.S)
            if dm:
                new_body = new_body[:dm.start(2)] + want_desc + new_body[dm.end(2):]
        if new_body != body:
            changed.append(aid)
        return m.group(1) + new_body + m.group(4)

    out = ART_BODY_RE.sub(patch, html)
    if changed:
        path.write_text(out, encoding="utf-8")
    return changed


def render_timeline(site: Path, rel: str, lang: str, order_ids) -> bool:
    """エントリを released 降順に並べ直す。ja/en で同一順になるよう (日付, id) で決める。

    order_ids は台帳の並び（ログ用）。実際の整列はHTMLの日付を正とする。
    台帳に無い id（手で足された等）も落とさず一緒に並べる。
    """
    path = site / rel
    html = path.read_text(encoding="utf-8")
    start_tag = '<div class="tl-wrap">'
    i = html.index(start_tag) + len(start_tag)
    matches = list(ART_RE.finditer(html, i))
    if not matches:
        return False
    arts = {}
    for m in matches:
        arts[m.group(1)] = m.group(0).rstrip("\n")
    head, tail = html[:i], html[matches[-1].end():]

    def dt(aid):
        m = re.search(r'<div class="tl-date">([0-9-]+)', arts[aid])
        return m.group(1) if m else "0000-00-00"

    ordered = sorted(arts, key=lambda a: (dt(a), a), reverse=True)
    out, cur = [], None
    for aid in ordered:
        y = dt(aid)[:4]
        if y != cur:
            out.append('<div class="year-divider">%s</div>' % ("%s年" % y if lang == "ja" else y))
            cur = y
        out.append(arts[aid])
    new = head + "\n" + "\n".join(out) + "\n" + tail.lstrip("\n")
    if new == html:
        return False
    path.write_text(new, encoding="utf-8")
    return True


# --------------------------------------------------------------------------- 2. 計算機
# --------------------------------------------------------------------- 1b. 料金表
TABLE_RE = re.compile(r"<table[^>]*>.*?</table>", re.S)
TBODY_RE = re.compile(r"(<tbody[^>]*>)(.*?)(</tbody>)", re.S)
# セクションの見出しアンカー（<section aria-labelledby="kimi-h">）
SECTION_RE = re.compile(r'<section\b[^>]*aria-labelledby="([^"]+)"[^>]*>', re.I)
# 表の1行目が「誰の表か」を判定するためのセル
MODEL_CELL_RE = re.compile(r'<td class="model-name">(.*?)</td>', re.S)
H2_RE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S)

# render_pricing が書き込みを見送った理由（run() がログに出す）
PRICING_ERRORS: list[str] = []
PRICING_REPAIRED: list[str] = []  # 台帳に合わせて直した表


def _model_name_of(row_html: str) -> str:
    """`<tr>…</tr>` から model-name セルの文字列だけを取り出す（比較用）。"""
    m = MODEL_CELL_RE.search(row_html or "")
    if not m:
        return ""
    txt = re.sub(r"<[^>]+>", " ", m.group(1))
    return re.sub(r"\s+", " ", txt).strip()


def _section_title(seg: str) -> str:
    """セクション内の最初の <h2> の文字列（タグ除去・空白正規化）。"""
    m = H2_RE.search(seg or "")
    if not m:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()


def _first_row_name(tbody_html: str) -> str:
    if "</tr>" not in tbody_html:
        return ""
    return _model_name_of(tbody_html.split("</tr>")[0] + "</tr>")


def _pricing_table_spans(html: str) -> dict:
    """`aria-labelledby` の id → そのセクション内の最初の <table> の (start, end, seg)。

    2026-11-17 追加。以前は「ページの i 番目の表」で書き戻していたため、
    途中に表を1つ挿しただけで以降が全部ずれた（Xiaomi の表に Kimi の行が入った）。
    セクションの id を手掛かりにすれば、表が増えても位置がずれない。
    """
    marks = list(SECTION_RE.finditer(html))
    spans: dict = {}
    for n, m in enumerate(marks):
        anchor = m.group(1)
        seg_end = marks[n + 1].start() if n + 1 < len(marks) else len(html)
        seg = html[m.start():seg_end]
        t = TABLE_RE.search(seg)
        if not t:
            continue
        spans.setdefault(anchor, (m.start() + t.start(), m.start() + t.end(), seg))
    return spans


ALLOWED_STATE = {
    "現行": "cur", "旧版": "old", "終了": "retired",
    "限定提供": "limited", "プレビュー": "preview",
    "Current": "cur", "Legacy": "old", "Retired": "retired",
    "Limited access": "limited", "Preview": "preview",
}


def _stcell_violations(tables) -> list:
    """状態列が5値（cur/old/retired/limited/preview）だけか検査する（2026-11-21）。

    提供中・最新・GA・提供終了予定のような語を状態列に戻すと、ここで止まる。
    表示と台帳の state フィールドが食い違う場合も止める。
    """
    out = []
    for t in tables:
        a = t.get("anchor") or "?"
        for i, r in enumerate(t.get("rows") or []):
            for lang in ("ja", "en"):
                h = r.get(lang) or ""
                m = re.search(r'<td class="st-cell[^"]*">(.*?)</td>', h, re.S)
                if not m:
                    out.append("%s row%d %s: 状態セルが無い" % (a, i, lang))
                    continue
                v = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1))).strip()
                if v not in ALLOWED_STATE:
                    out.append("%s row%d %s: 状態列の語が5値以外（%r）" % (a, i, lang, v))
                elif r.get("state") and r["state"] != ALLOWED_STATE[v]:
                    out.append("%s row%d %s: state と表示が不一致（%r / %r）"
                               % (a, i, lang, r["state"], v))
    return out


def render_pricing(site: Path, rel: str, lang: str, facts: dict) -> int:
    """`/pricing/` の各表の <tbody> を台帳から書き戻す（R6）。

    台帳の `pricing_tables[i].rows[j][lang]` は `<tr>…</tr>` ごとの生HTML。
    日英が同じレコードに並んでいるので、片方だけ直す事故が起きない。

    2026-11-17 の事故と対策（重要）:
        旧実装は `pricing_tables[i]["index"]` を「ページの i 番目の <table>」と
        みなしていた。担当AIが Xiaomi の表を**途中に挿し込んだ**ため、以降の表が
        1つずつずれ、**Xiaomi の表に Kimi の行、Kimi の表に Meta の行**が入った
        状態で公開された（人が見るまで気づかない）。
        → 以降は **`anchor`（セクションの id）で表を特定**し、書き込みの前後で
          「1行目のモデル名が台帳と一致するか」を検証する。一致しなければ**その表
          は書かずに理由を残す**（fail-closed。誤った表を黙って上書きしない）。

    戻り値は書き換えた表の数。見送った理由は PRICING_ERRORS に入る。
    """
    tables = facts.get("pricing_tables") or []
    PRICING_ERRORS.clear()
    PRICING_REPAIRED.clear()
    if not tables:
        return 0
    _bad_states = _stcell_violations(tables)
    if _bad_states:
        PRICING_ERRORS.extend(_bad_states)
        return 0
    path = site / rel
    if not path.exists():
        return 0
    html = path.read_text(encoding="utf-8")
    original = html

    anchors = [t.get("anchor") or "" for t in tables]
    if not all(anchors):
        PRICING_ERRORS.append(
            "%s: anchor の無い pricing_tables がある（位置指定 index は廃止）" % rel)
        return 0
    if len(anchors) != len(set(anchors)):
        PRICING_ERRORS.append("%s: 台帳 pricing_tables の anchor が重複" % rel)
        return 0

    spans = _pricing_table_spans(html)
    n_tables_before = len(TABLE_RE.findall(html))
    planned = []            # (tbody_start, tbody_end, 新しい中身, anchor)
    for spec in tables:
        anchor = spec["anchor"]
        rows = [r.get(lang) for r in spec.get("rows", [])]
        if not rows or any(r is None for r in rows):
            continue
        hit = spans.get(anchor)
        if not hit:
            PRICING_ERRORS.append(
                "%s: #%s のセクション（表）が見つからない" % (rel, anchor))
            continue
        tstart, tend, seg = hit
        if ('id="%s"' % anchor) not in seg:
            PRICING_ERRORS.append(
                '%s: #%s のセクション内に id="%s" が無い（セクション境界が壊れて'
                "いる）" % (rel, anchor, anchor))
            continue
        m = TBODY_RE.search(html[tstart:tend])
        if not m:
            PRICING_ERRORS.append("%s: #%s の <tbody> が無い" % (rel, anchor))
            continue
        # 同一性は「セクション見出し」で確認する（anchor だけだと、同じ id の
        # セクションが別の場所に増えたときに気づけない）。
        want_title = (spec.get("title") or {}).get(lang)
        got_title = _section_title(seg)
        if want_title and got_title and \
                re.sub(r"\s+", " ", want_title).strip() != got_title:
            PRICING_ERRORS.append(
                "%s: #%s の見出しが台帳と違う（ページ=%r / 台帳=%r）。"
                "セクション境界がずれている可能性があるため書き込みません"
                % (rel, anchor, got_title, want_title))
            continue
        cur_first = _first_row_name(m.group(2))
        want_first = _model_name_of(rows[0])
        if cur_first and want_first and cur_first != want_first:
            # 表の中身が台帳とずれている＝台帳が正。ここは「直す」のが仕事。
            PRICING_REPAIRED.append("%s #%s: 1行目を台帳に合わせる（%r → %r）"
                                    % (rel, anchor, cur_first, want_first))
        planned.append((tstart + m.start(2), tstart + m.end(2),
                        "\n" + "\n".join(rows) + "\n", anchor))

    # 後ろから置換すれば offset がずれない
    for b, e, body, _anchor in sorted(planned, reverse=True):
        html = html[:b] + body + html[e:]

    if html == original:
        return 0

    # 検算: 表の数が変わっていないこと／書いた表の1行目が台帳どおりであること
    if len(TABLE_RE.findall(html)) != n_tables_before:
        PRICING_ERRORS.append(
            "%s: 書き込みで表の数が変わった（%d→%d）。中止"
            % (rel, n_tables_before, len(TABLE_RE.findall(html))))
        return 0
    spans_after = _pricing_table_spans(html)
    for spec in tables:
        anchor = spec["anchor"]
        rows = [r.get(lang) for r in spec.get("rows", [])]
        if not rows or any(r is None for r in rows):
            continue
        hit = spans_after.get(anchor)
        if not hit:
            continue
        m = TBODY_RE.search(html[hit[0]:hit[1]])
        if not m:
            continue
        got = _first_row_name(m.group(2))
        want = _model_name_of(rows[0])
        if got != want:
            PRICING_ERRORS.append(
                "%s: 書き込み後の検算で #%s が台帳と不一致（%r != %r）。中止"
                % (rel, anchor, got, want))
            return 0

    path.write_text(html, encoding="utf-8")
    return len(planned)


PROVIDER_SLUGS = ("anthropic", "openai", "google", "deepseek")


def provider_slug(value) -> str:
    """provider を計算機の slug に揃える（表示名 "Anthropic" -> "anthropic"）。

    2026-11-21: 台帳の price.provider に表示名が入り、data/models.json だけ
    大文字始まりになって公開契約チェックが「台帳はGAだが計算機に無い」と
    誤判定した。既存行も含めて slug に寄せる。未知の provider（"Meta" /
    "alibaba" など）は表示色のクラスが変わるため触らない。
    """
    v = str(value or "").strip()
    if not v:
        return "other"
    low = v.lower()
    return low if low in PROVIDER_SLUGS else v


def _calculator_gate(facts: dict) -> dict:
    """台帳の shown_on から「計算機に出してよいモデル名」の可否表を作る（2026-11-28）。

    決定事項: 業種別構成（for Healthcare / for Law 等）は台帳に独立IDで持つが、
    計算機には**入れない**。可否は shown_on が唯一の正で、"calculator" が無ければ
    models.json に入れない（追加も、既存行の残留も同じ規則で落とす）。

    shown_on を書いていない記録だけは従来どおり許可する（新しい台帳項目を足した
    初回の描画で、計算機に入らないまま固定される事故を避ける）。ただし警告を出す。
    """
    gate = {}
    for r in (facts.get("models") or {}).values():
        if not isinstance(r, dict) or not r.get("price"):
            continue
        if "shown_on" in r:
            allow = "calculator" in (r.get("shown_on") or [])
        else:
            allow = True
            print("  !! %s: shown_on 未設定のため計算機に入れる（意図的なら台帳に書く）"
                  % (r.get("id") or "?"))
        cands = [(r.get("price") or {}).get("name") or ""]
        for k in ("ja", "en"):
            cands.append(str((r.get("names") or {}).get(k) or ""))
        for c in cands:
            for nm in [c] + str(c).split("/"):
                nm = nm.strip()
                if nm:
                    gate[_norm_name(nm)] = allow
    return gate


def calc_price_targets(rows: list, facts: dict) -> dict:
    """既存の計算機行のうち「台帳の値に追随させてよい行」を選ぶ（2026-12-01）。

    なぜ「選ぶ」のか:
        計算機の行は名前で一意ではない。DeepSeek は同じ「DeepSeek V4 Pro」で
        オフピーク($0.66/$1.98)とピーク($1.32/$3.96)の2行を持つ。台帳にも
        `deepseek-v4-pro`（オフピーク）と `deepseek-v4-pro-calc`（ピーク）がある。
        名前だけで突き合わせると、片方の値を他方へ上書きして**料金の基準が変わる**。
        だから次のどちらかに当たる名前は**触らない**（描画も検査もしない）:
          ・計算機に同じ名前の行が2本以上ある（基準が複数ある）
          ・台帳に同じ名前で違う単価が2つ以上ある（どちらが正か決められない）

    戻り値: {rows の index: 台帳の price}。空なら同期する行は無い。
    """
    by_name: dict = {}
    for mid, r in sorted((facts.get("models") or {}).items()):
        if not isinstance(r, dict):
            continue
        p = r.get("price")
        if not p or p.get("input") is None or p.get("output") is None:
            continue
        if "shown_on" in r and "calculator" not in (r.get("shown_on") or []):
            continue                      # 計算機に出さない決定（11-28）
        name = p.get("name") or ((r.get("names") or {}).get("ja") or "")
        key = _norm_name(name)
        if not key:
            continue
        by_name.setdefault(key, []).append((str(mid), p))

    rows_by_name: dict = {}
    for i, row in enumerate(rows):
        rows_by_name.setdefault(_norm_name(row.get("name") or ""), []).append(i)

    out = {}
    for key, cands in by_name.items():
        idx = rows_by_name.get(key) or []
        if len(idx) != 1:
            continue                      # 同名の行が0本 or 2本以上＝基準が曖昧
        vals = {(float(p["input"]), float(p["output"])) for _mid, p in cands}
        if len(vals) != 1:
            continue                      # 台帳側で単価が割れている＝決めない
        # 同じ単価なら、注記は ga → shown_on → id の順で1本に決める（順序を固定）
        cands.sort(key=lambda x: (0 if str(x[1].get("label") or "") else 1, x[0]))
        out[idx[0]] = cands[0][1]
    return out


def _sync_calc_row(row: dict, p: dict) -> bool:
    """既存行の単価・注記・ラベルを台帳へ追随させる（2026-12-01）。

    なぜ:
        11-30 で終わった導入価格（Gemini 4 Argon/Carbon $2/$10、GPT-5.6 Sol $4/$20）が
        12-01 のランでも計算機に残っていた。料金表は台帳から描き直されて $4/$20 に
        なったのに、`data/models.json` は**新規モデルの追加しか**していなかったため、
        既存行の値は永遠に 11-30 のままだった。日報もゲートも「名前があるか」しか
        見ていなかったので全部緑。
    """
    changed = False
    for k in ("input", "output"):
        v = p.get(k)
        if v is None:
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if row.get(k) != v:
            row[k] = v
            changed = True
    label = p.get("label")
    if label and row.get("label") != label:
        row["label"] = label
        changed = True
    slug = provider_slug(p.get("provider"))
    if slug and row.get("provider") != slug:
        row["provider"] = slug
        changed = True
    # 注記は台帳に書いてあるときだけ上書きする（台帳が空欄の行の手書き注記を消さない）
    for src, dst in (("note_ja", "note"), ("note_en", "note_en")):
        v = p.get(src)
        if v and row.get(dst) != v:
            row[dst] = v
            changed = True
    return changed


def render_models_json(site: Path, facts: dict) -> bool:
    path = site / "data" / "models.json"
    cur = json.loads(path.read_text(encoding="utf-8"))
    rows = cur.get("models", [])
    changed = False
    for r in rows:                      # 既存行の provider 表記を揃える
        slug = provider_slug(r.get("provider"))
        if r.get("provider") != slug:
            r["provider"] = slug
            changed = True
    # 既存行のうち、台帳の shown_on に calculator が無いものを落とす（2026-11-28 / 課題199）。
    # 11-26 の shown_on 記載ミスで Healthcare 構成2件が選択肢に混ざり、手で消しても
    # 次の描画で戻っていた。台帳を正にして描画側で落とす。
    gate = _calculator_gate(facts)
    kept = []
    for row in rows:
        if gate.get(_norm_name(row.get("name") or "")) is False:
            print("  models.json 除外: %s（台帳の shown_on に calculator が無い）"
                  % row.get("name"))
            changed = True
            continue
        kept.append(row)
    rows = kept
    # 既存行を台帳の値へ追随させる（2026-12-01）。追加だけしていると、料金改定や
    # 導入価格の終了があった行は「料金表は新しい・計算機は古い」で固定される。
    for i, p in sorted(calc_price_targets(rows, facts).items()):
        row = rows[i]
        before = (row.get("input"), row.get("output"))
        if _sync_calc_row(row, p):
            changed = True
            print("  models.json 更新: %s %s/%s → %s/%s（台帳に追随）"
                  % (row.get("name"), before[0], before[1], p["input"], p["output"]))
    have = {r["name"] for r in rows}
    add = []
    for r in ordered_records(facts):
        p = r.get("price")
        if not p:
            continue
        name = p.get("name") or r["names"]["ja"]
        if name in have:
            continue
        if gate.get(_norm_name(name)) is False:
            print("  models.json 追加見送り: %s（台帳の shown_on に calculator が無い）"
                  % name)
            continue
        add.append({
            "name": name,
            "provider": provider_slug(p.get("provider")),
            "label": p.get("label") or r.get("provider", "Other"),
            "input": p["input"], "output": p["output"],
            "note": p.get("note_ja", ""), "note_en": p.get("note_en", ""),
        })
    # 計算機の円換算レート（2026-11-22 追加）。
    # /calculator/ のJSは models.json の fx.usd_jpy を読む。ここを書かないと
    # 為替入力が空 → 参考円換算が全行¥0 になる（2026-11-15〜11-22 に実際に起きた。
    # ページは200・表も出るので既存の7ゲートでは検出できなかった）。
    # 台帳 facts.fx を正とし、無ければサイト既定の155を書く。
    want_fx = {"usd_jpy": float((facts.get("fx") or {}).get("usd_jpy") or 155.0),
               "source": "facts.fx（サイト全体で固定）"}
    if cur.get("fx") != want_fx:
        cur["fx"] = want_fx
        changed = True
    if not add and not changed:
        return False
    # rows は kept で作り直しているので、必ず cur に書き戻す（2026-11-28）。
    # `if add:` の下だけで代入すると、除外だけが起きた回に古い行が書き戻り、
    # 「落としたのに61件のまま」になる（この日1回実際に踏んだ）。
    cur["models"] = (add + rows) if add else rows
    cur["updated"] = TODAY
    path.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


# --------------------------------------------------------------------------- 3. changelog
def changelog_events(facts: dict):
    ev = []
    for r in facts.get("models", {}).values():
        if r.get("released"):
            ev.append({
                "date": r["released"], "kind": "model",
                "key": r["id"],
                "ja": "%s を掲載（%s）" % (r["names"]["ja"].strip(), r.get("provider", "")),
                "en": "Listed %s (%s)" % ((r["names"]["en"] or r["names"]["ja"]).strip(), r.get("provider", "")),
            })
        for e in r.get("events", []):
            ev.append(dict(e, kind=e.get("kind", "update"), key=r["id"]))
    # site_events は「後ろに足したものが新しい」。同じ日付では**足した順の逆**を先に出す。
    # 2026-11-15: key のアルファベット順で並べていたため、その日に公開した新ページが
    # トップの「直近5件」から外れた（課題141 の実体）。
    for e in facts.get("site_events", []):
        ev.append(e)
    for i, e in enumerate(ev):
        e["_seq"] = i
    ev.sort(key=lambda e: (e.get("date", ""), e.get("_seq", 0)), reverse=True)
    for e in ev:
        e.pop("_seq", None)
    return ev


def _header_footer(site: Path, lang: str):
    src = site / ("pricing/index.html" if lang == "ja" else "en/pricing/index.html")
    s = src.read_text(encoding="utf-8")
    h = re.search(r"<header class=\"site-header\">.*?</header>", s, re.S).group(0)
    f = re.search(r"<footer class=\"site-footer\">.*?</footer>", s, re.S).group(0)
    return h, f


def render_changelog(site: Path, facts: dict) -> list:
    events = changelog_events(facts)
    (site / "data" / "changelog.json").write_text(
        json.dumps({"updated": TODAY, "events": events}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    touched = []
    for lang, prefix, slug in (("ja", "", "changelog"), ("en", "en/", "changelog")):
        rel = "%s%s/index.html" % (prefix, slug)
        path = site / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        header, footer = _header_footer(site, lang)
        if lang == "ja":
            title = "更新履歴（サイト全体） — LLM Data Hub"
            desc = "LLM Data Hub に掲載したモデルと事実の更新履歴を1ページに集約。日付・対象・変更内容を機械生成で記録します。"
            h1 = "更新履歴"
            sub = "このサイトに何をいつ載せたかの一覧です。各ページの更新履歴はこの台帳から生成されるため、食い違いません。"
            canon = "https://llm.okamomedia.tokyo/changelog/"
            th_date, th_kind = "日付", "内容"
        else:
            title = "Changelog (all pages) — LLM Data Hub"
            desc = "Every model and fact added to LLM Data Hub, in one generated list. Dates, targets and changes are produced from a single source of truth."
            h1 = "Changelog"
            sub = "What was added to this site and when. Page-level histories are generated from this ledger, so they cannot drift apart."
            canon = "https://llm.okamomedia.tokyo/en/changelog/"
            th_date, th_kind = "Date", "Change"
        # 専用OG（ja-changelog.png / en-changelog.png）。2026-11-15 に生成済み。
        # 2026-12-06: og_specs.json の generated を ?v= として付ける。
        # 付けないと render のたびに版が落ち、check_site_pages の og-wiring が ERROR になる
        # （実際に 12-06 の render で 2件出た）。
        og = "https://llm.okamomedia.tokyo/assets/og/%s-changelog.png" % lang
        try:
            import json as _json
            _gen = ((_json.load(open('/workspace/data/og_specs.json', encoding='utf-8'))
                     .get('pages') or {}).get(rel, {}) or {}).get('generated')
            if _gen:
                og += "?v=" + str(_gen).replace('-', '')
        except Exception:
            pass
        ld = {"@context": "https://schema.org", "@type": "WebPage", "name": title,
              "dateModified": TODAY, "inLanguage": lang, "url": canon,
              "isAccessibleForFree": True, "description": desc}
        rows = "\n".join(
            '<li><span class="cl-date">%s</span> <span class="cl-text">%s</span></li>'
            % (e.get("date", ""), e.get("ja" if lang == "ja" else "en") or e.get("ja", ""))
            for e in events[:200])
        html = """<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="{canon}">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <meta property="og:image" content="{og}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{alt}">
  <meta name="twitter:image" content="{og}">
  <meta name="twitter:image:alt" content="{alt}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="{canon}">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{desc}">
  <meta property="og:site_name" content="LLM Data Hub">
  <meta name="twitter:card" content="summary_large_image">
  <script type="application/ld+json">{ld}</script>
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-MTH8T0ECG2"></script>
  <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','G-MTH8T0ECG2');</script>
  <link rel="stylesheet" href="/assets/style.css">
  <style>
    ul.changelog{{list-style:none;padding:0;margin:0}}
    ul.changelog li{{border-top:1px solid var(--c-border);padding:.6rem .1rem;line-height:1.7;font-size:.88rem;display:flex;gap:.9rem}}
    ul.changelog li:first-child{{border-top:0}}
    .cl-date{{font-family:var(--font-mono);color:var(--c-muted);white-space:nowrap;font-size:.8rem;padding-top:.15rem}}
    .cl-text{{flex:1}}
  </style>
  <link rel="alternate" hreflang="ja" href="https://llm.okamomedia.tokyo/changelog/">
  <link rel="alternate" hreflang="en" href="https://llm.okamomedia.tokyo/en/changelog/">
  <link rel="alternate" hreflang="x-default" href="https://llm.okamomedia.tokyo/changelog/">
</head>
<body>
{header}
<main>
<div class="container" style="padding-top:2rem;">
<h1 class="section-title" style="font-size:1.6rem;">{h1}</h1>
<p class="section-sub" style="max-width:780px;">{sub}</p>
<div class="updated-bar"><span class="dot">●</span>{updated_label}: <time datetime="{today}">{today_text}</time></div>
<div style="background:var(--c-surface);border:1px solid var(--c-border);border-radius:var(--r-md);padding:1rem 1.25rem;">
<ul class="changelog">
{rows}
</ul>
</div>
</div>
</main>
{footer}
</body>
</html>
""".format(
            lang=lang, title=title, desc=desc, canon=canon, og=og,
            alt=("LLM Data Hub の更新履歴（全ページ横断）" if lang == "ja"
                 else "Changelog across all LLM Data Hub pages"),
            ld=json.dumps(ld, ensure_ascii=False),
            header=header, footer=footer, h1=h1, sub=sub,
            updated_label=("最終更新" if lang == "ja" else "Last updated"),
            today=TODAY,
            today_text=_date_text(lang),
            rows=rows)
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if old != html:
            path.write_text(html, encoding="utf-8")
            touched.append(rel)
    return touched


# ---------------------------------------------------------------------------
# 4. トップページ（最終更新・直近の更新・主要ページ）
#    「最終更新」を文章で手書きしていたため 11-07 の記述が11-14まで残り、
#    「Gemini 4 Carbon は限定提供」という事実誤認がトップに居座った（課題103）。
#    日付も本文も台帳から生成し、手書きを禁止する。
TOP_BEGIN = "<!-- topcl:begin -->"
TOP_END = "<!-- topcl:end -->"

TOP_MAIN_LINKS = {
    "ja": [("/pricing/", "料金比較"), ("/calculator/", "トークン計算機"),
           ("/timeline/", "リリース年表"), ("/changelog/", "更新履歴"),
           ("/china-ai/", "中国AI"), ("/glossary/", "用語説明")],
    "en": [("/en/pricing/", "Pricing"), ("/en/calculator/", "Token calculator"),
           ("/en/timeline/", "Timeline"), ("/en/changelog/", "Changelog"),
           ("/en/china-ai/", "China AI"), ("/en/glossary/", "Glossary")],
}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]


def _fmt_date(iso: str, lang: str) -> str:
    """2026-11-14 -> 2026年11月14日 / November 14, 2026"""
    try:
        y, m, d = (int(x) for x in iso.split("-"))
    except (ValueError, AttributeError):
        return iso
    if lang == "ja":
        return "%d年%d月%d日" % (y, m, d)
    if not 1 <= m <= 12:
        return iso
    return "%s %d, %d" % (_MONTHS[m - 1], d, y)


def top_block(events, lang: str, n: int = 5) -> str:
    """トップに埋め込む「直近の更新＋主要ページ」を組み立てる（2026-11-15 改訂）。

    okamoの指摘: 「最終更新: …」の帯と「更新履歴は事実台帳から生成…」の但し書きが
    見出し「直近の更新」と重複していて冗長。**日付は見出し直下の1行に集約**し、
    実装の説明文は出さない。
    """
    latest = events[0]["date"] if events else TODAY
    if lang == "ja":
        h2, cta = "直近の更新", "すべての更新履歴（%d件）を見る →" % len(events)
        stamp = '最終更新: <time datetime="%s">%s</time>' % (
            latest, _fmt_date(latest, lang))
        main, cl_url = "主要ページ", "/changelog/"
    else:
        h2, cta = "Recent updates", "See all %d updates &rarr;" % len(events)
        stamp = 'Last updated: <time datetime="%s">%s</time>' % (
            latest, _fmt_date(latest, lang))
        main, cl_url = "Main pages", "/en/changelog/"
    rows = "\n".join(
        '<li><span class="cl-date">%s</span> <span class="cl-text">%s</span></li>'
        % (e.get("date", ""), (e.get(lang) or e.get("ja", "")).strip())
        for e in events[:n])
    links = " · ".join('<a href="%s">%s</a>' % (u, name)
                       for u, name in TOP_MAIN_LINKS[lang])
    return (
        '<section class="section" aria-labelledby="cl" style="padding-top:1.25rem;">'
        '<h2 class="section-title" id="cl">%s</h2>'
        '<p class="section-sub">%s</p>\n'
        '<ul class="cl-list">\n%s\n</ul>\n'
        '<p style="margin-top:1.25rem;"><a class="hero-cta" href="%s">%s</a></p>\n'
        '<p class="mp-links"><strong>%s:</strong> %s</p>\n'
        '</section>'
        % (h2, stamp, rows, cl_url, cta, main, links))


def render_home(site: Path, facts: dict) -> list:
    """index.html / en/index.html のマーカー間を生成内容で置き換える。

    マーカー（<!-- topcl:begin --> … <!-- topcl:end -->）が無いページは触らない。
    手書きのトップを機械が壊さないための安全弁。
    """
    events = changelog_events(facts)
    if not events:
        return []
    touched = []
    for rel, lang in (("index.html", "ja"), ("en/index.html", "en")):
        path = site / rel
        if not path.exists():
            continue
        s = path.read_text(encoding="utf-8")
        i, j = s.find(TOP_BEGIN), s.find(TOP_END)
        if i < 0 or j < i:
            continue
        new = (s[:i] + TOP_BEGIN + "\n" + top_block(events, lang) + "\n" + TOP_END
               + s[j + len(TOP_END):])
        # meta description に日付を埋めている場合も同じ日付に揃える
        # （手書きの「（2026年11月7日更新）」が11-14まで残っていた）
        if lang == "ja":
            new = re.sub(r"（\d{4}年\d{1,2}月\d{1,2}日更新）",
                         "（%s更新）" % _fmt_date(events[0]["date"], "ja"),
                         new, count=1)
        if new != s:
            path.write_text(new, encoding="utf-8")
            touched.append(rel)
    return touched


# --------------------------------------------------------------------------- 4. sitemap / llms
def render_sitemap(site: Path, touched) -> bool:
    path = site / "sitemap.xml"
    s = path.read_text(encoding="utf-8")
    orig = s
    for rel in touched:
        prefix = "en/" if rel.startswith("en/") else ""
        key = rel[len(prefix):-len("index.html")]
        url = "https://llm.okamomedia.tokyo/%s%s" % (prefix, key)
        if "<loc>%s</loc>" % url in s:
            s = re.sub(r"(<loc>%s</loc>\s*<lastmod>)[0-9-]+(</lastmod>)" % re.escape(url),
                       r"\g<1>%s\g<2>" % TODAY, s)
        else:
            # 新しいページは urlset の末尾に足す（既存の書式に合わせる）
            block = ('<url><loc>%s</loc><lastmod>%s</lastmod>'
                     "<changefreq>weekly</changefreq><priority>0.5</priority></url>\n"
                     % (url, TODAY))
            s = s.replace("</urlset>", block + "</urlset>")
    if orig == s:
        return False
    path.write_text(s, encoding="utf-8")
    return True


# ----------------------------------------------------------------- 5. 特集ページ本文（R16-a）
# 背景（2026-11-15）:
#   特集ページ（/china-ai/ 等）の本文は ja/en で別々のHTMLに手書きされていたため、
#   「Aだけ直してB漏れ」が構造的に起きる。本文を台帳の**1レコード2フィールド**
#   （heading.ja / heading.en, body.ja / body.en）に移し、日英を同じレコードから
#   出す。片方だけ直すことは物理的にできなくなる。
FEATURE_PAGES = (
    "china-ai",
    "multimodal",
    "mai",
    "speech-api-pricing",
    "image-api-pricing",
)
H2_BLOCK_RE = re.compile(r'<h2([^>]*\bclass="section-title"[^>]*)>(.*?)</h2>', re.S)
H2_ID_RE = re.compile(r'\bid="([^"]+)"')


def _block_spans(text: str) -> list:
    """`class="section-title"` の h2 を区切りに本文ブロックの位置を返す。

    本文の終端は「次の h2」と「</section>」の**近いほう**にする。こうすると
    1セクションに複数 h2 があるページ（/speech-api-pricing/）でも、h2 ごとに
    セクションが分かれるページ（/china-ai/）でも同じ規則で切り出せる。
    """
    spans = []
    ms = list(H2_BLOCK_RE.finditer(text))
    for i, m in enumerate(ms):
        idm = H2_ID_RE.search(m.group(1))
        hid = idm.group(1) if idm else "block-%d" % i
        ends = [len(text)]
        if i + 1 < len(ms):
            ends.append(ms[i + 1].start())
        sec_end = text.find("</section>", m.end())
        if sec_end != -1:
            ends.append(sec_end)
        spans.append({
            "start": m.start(),
            "open_end": m.start(2),      # `<h2 ...>` の直後（見出し本体の直前）
            "inner": m.group(2),
            "body_start": m.end(),       # `</h2>` の直後
            "body_end": min(ends),
            "id": hid,
        })
    return spans


def extract_features(site: Path, ws: Path) -> dict:
    """ページ本文を台帳へ写す（移行用。通常の run() からは呼ばない）。"""
    fp = ws / FACTS_REL
    facts = json.loads(fp.read_text(encoding="utf-8"))
    features = dict(facts.get("features") or {})
    for slug in FEATURE_PAGES:
        ja_p = site / slug / "index.html"
        en_p = site / "en" / slug / "index.html"
        if not (ja_p.exists() and en_p.exists()):
            print("  skip（未作成）: %s" % slug)
            continue
        tj = ja_p.read_text(encoding="utf-8")
        te = en_p.read_text(encoding="utf-8")
        sj, se = _block_spans(tj), _block_spans(te)
        if len(sj) != len(se):
            raise SystemExit("%s: 日英でブロック数が違う (ja=%d en=%d)" % (slug, len(sj), len(se)))
        blocks = []
        for a, b in zip(sj, se):
            if a["id"] != b["id"]:
                raise SystemExit("%s: 見出しidが違う (%s / %s)" % (slug, a["id"], b["id"]))
            body = {"ja": tj[a["body_start"]:a["body_end"]],
                    "en": te[b["body_start"]:b["body_end"]]}
            for lang, bd in body.items():
                if "</section>" in bd or 'class="section-title"' in bd:
                    raise SystemExit("%s/%s/%s: 本文にブロック境界が混ざっている"
                                     % (slug, a["id"], lang))
            blocks.append({
                "id": a["id"],
                "heading": {"ja": a["inner"], "en": b["inner"]},
                "body": body,
            })
        features[slug] = {"blocks": blocks}
        print("  %-22s %d blocks" % (slug, len(blocks)))
    facts["features"] = features
    fp.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    return features


def render_features(site: Path, facts: dict) -> list:
    """特集ページの本文を台帳から書き戻す（ja/en を同一レコードから出す）。"""
    changed = []
    for slug, rec in sorted((facts.get("features") or {}).items()):
        blocks = rec.get("blocks") or []
        for lang, rel in (("ja", "%s/index.html" % slug),
                          ("en", "en/%s/index.html" % slug)):
            p = site / rel
            if not p.exists():
                continue
            text = p.read_text(encoding="utf-8")
            spans = _block_spans(text)
            if len(spans) != len(blocks):
                print("  !! %s: 台帳%d件 / ページ%d件 で不一致（触らない）"
                      % (rel, len(blocks), len(spans)))
                continue
            out = text
            ok = True
            for sp, blk in reversed(list(zip(spans, blocks))):
                if sp["id"] != blk["id"]:
                    print("  !! %s: 見出しid不一致 %s != %s（触らない）"
                          % (rel, sp["id"], blk["id"]))
                    ok = False
                    break
                head = blk["heading"].get(lang, "")
                body = blk["body"].get(lang, "")
                if not head or not body.strip():
                    print("  !! %s/%s: %s が空（触らない）" % (rel, sp["id"], lang))
                    ok = False
                    break
                rep = text[sp["start"]:sp["open_end"]] + head + "</h2>" + body
                out = out[:sp["start"]] + rep + out[sp["body_end"]:]
            if ok and out != text:
                p.write_text(out, encoding="utf-8")
                changed.append(rel)
    return changed


# --------------------------------------------------- 1a. 年表エントリの挿入・退役
# 背景（2026-11-21）:
#   render_site は「既にある <article> を並べ替え・本文を書き戻す」ことしかできず、
#   新しい年表エントリの**挿入**と重複の**削除**は手作業だった。そのため
#   「公開中の版に render を1回かけただけでは 9ファイルを再現できない」状態だった
#   （timeline ja/en は台帳から作れず、pending のコピーが必要だった）。
#   台帳の 1レコード（title/desc/tag/sec/links）から article を組み立て、
#   足りないものは挿し、`timeline_retired` に明示された id は落とす。
def build_timeline_article(rec: dict, lang: str):
    """台帳レコード1件から `<article class="tl-item">` を組み立てる（無理なら None）。"""
    t = rec.get("timeline") or {}
    aid = t.get("%s_id" % lang)
    title = (t.get("title_%s" % lang) or "").strip()
    desc = (t.get("desc_%s" % lang) or "").strip()
    if not (aid and title and desc):
        return None
    tag = t.get("tag") or {}
    attrs = ' class="tl-provider-tag%s"' % ((" " + tag["class"]) if tag.get("class") else "")
    if tag.get("style"):
        attrs += ' style="%s"' % tag["style"]
    tag_html = "<span%s>%s</span>" % (attrs, escape(tag.get("label") or rec.get("provider", "")))
    sec = t.get("sec")
    h2_id = ' id="sec-%s"' % sec if sec else ""
    arrow = " \u2192" if lang == "ja" else " &rarr;"
    out = []
    for L in ((t.get("links") or {}).get(lang) or []):
        href, label = L.get("href", ""), L.get("label", "")
        if href.startswith("http"):
            out.append('<a href="%s" target="_blank" rel="noopener">%s%s</a>'
                       % (href, label, arrow))
        else:
            out.append('<a href="%s">%s%s</a>' % (href, label, arrow))
    links_html = '<div class="tl-links">%s</div>' % "".join(out) if out else ""
    return ('<article class="tl-item %s" id="%s"><div class="tl-card">'
            '<div class="tl-date">%s %s</div><h2 class="tl-title"%s>%s</h2>'
            '<p class="tl-desc">%s</p>%s</div></article>'
            % (rec.get("provider_class", ""), aid, rec.get("released", ""),
               tag_html, h2_id, title, desc, links_html))


def _tl_article_key(art_html: str):
    """`<article>` 断片から (日付, id) を取る（並びの比較規則は render_timeline と同じ）。"""
    m = re.search(r'<article class="tl-item[^"]*" id="([^"]+)">', art_html)
    aid = m.group(1) if m else ""
    # 日付は .tl-date の中のどこか（タグが日付より前に来る書式も拾う）。
    # 取れないものを先頭に置くと降順が崩れるので、必ず日付だけを探す。
    dm = re.search(r'<div class="tl-date">(.*?)</div>', art_html, re.S)
    dd = re.search(r'\d{4}-\d{2}-\d{2}', dm.group(1)) if dm else None
    return (dd.group(0) if dd else "0000-00-00", aid)


def insert_timeline_sorted(html: str, adds) -> str:
    """新規 article を **released 降順になる位置**に挿す（既存記事の順序・本文は動かさない）。

    2026-12-10（TL-DRAW）: 以前はまとめて `.tl-wrap` の先頭に挿していたため、
    **古い記事を1件足すと「2026-11-05 が 2026-12-03 の上」**になる。
    run() はこの直後に render_timeline() で並べ直すが、その整列が効かない経路
    （単体呼び出し・例外）でも壊れた順序を書き出さないよう、挿入側でも位置を決める。
    年の区切り（.year-divider）の作り直しは従来どおり render_timeline が行う。
    """
    if not adds:
        return html
    start = '<div class="tl-wrap">'
    if start not in html:
        return html
    i = html.index(start) + len(start)
    matches = list(ART_RE.finditer(html, i))
    end = matches[-1].end() if matches else i
    toks = []                                  # [{"kind","html","key"}]
    cur = i
    for m in matches:
        toks.append({"kind": "raw", "html": html[cur:m.start()], "key": None})
        toks.append({"kind": "art", "html": m.group(0), "key": _tl_article_key(m.group(0))})
        cur = m.end()
    toks.append({"kind": "raw", "html": html[cur:end], "key": None})
    for art in sorted(adds, key=_tl_article_key, reverse=True):
        key = _tl_article_key(art)
        # 自分より新しい最後の記事の直後に置く（見つからなければ先頭）
        at = 0
        for idx, t in enumerate(toks):
            if t["kind"] == "art" and t["key"] > key:
                at = idx + 1
        toks.insert(at, {"kind": "art", "html": art, "key": key})
        toks.insert(at + 1, {"kind": "raw", "html": "\n", "key": None})
    return html[:i] + "".join(t["html"] or "" for t in toks) + html[end:]


def render_timeline_entries(site: Path, rel: str, lang: str, facts: dict) -> int:
    """台帳にあって HTML に無い年表エントリを挿入し、退役 id を落とす。"""
    path = site / rel
    if not path.exists():
        return 0
    html = orig = path.read_text(encoding="utf-8")
    for rid in facts.get("timeline_retired") or []:
        html = re.sub(r'<article class="tl-item[^"]*" id="%s">.*?</article>\n?'
                      % re.escape(rid), "", html, flags=re.S)
    present = set(re.findall(r'<article class="tl-item[^"]*" id="([^"]+)"', html))
    adds = []
    for rec in ordered_records(facts):
        aid = (rec.get("timeline") or {}).get("%s_id" % lang)
        if not aid or aid in present:
            continue
        art = build_timeline_article(rec, lang)
        if art:
            adds.append(art)
        else:
            # 台帳に title/desc が揃っていないと article を組み立てられない。
            # 黙って落とすと「追加したのに年表に出ない」事故になるので必ず言う。
            print("  !! %s: %s の timeline 情報が不足（title_%s/desc_%s/tag/links）"
                  % (rel, aid, lang, lang))
    if adds:
        # 先頭にまとめて挿すと日付降順が崩れる（2026-12-10 TL-DRAW）。位置まで決める。
        html = insert_timeline_sorted(html, adds)
    if html != orig:
        path.write_text(html, encoding="utf-8")
        return len(adds)
    return 0


# --------------------------------------------- 1c. ページ外枠（updated-bar / dateModified）
# 背景（2026-11-21）:
#   `.updated-bar` と JSON-LD の dateModified は手書きだったため、render では
#   再現できず、日付がページごとにずれる温床だった（§監査R2）。
#   台帳 `page_chrome[{path,lang,bar}]` を正とし、`{date}` / `{date_text}` を
#   描画日（JST）で埋める。日付は1か所から出るので、sitemap lastmod とも揃う。
UPDATED_BAR_RE = re.compile(r'<div class="updated-bar">.*?</div>', re.S)
# 区切り（":" の前後の空白）はページ元の書式を保つ（無用な差分を作らない）
DATEMOD_RE = re.compile(r'("dateModified"\s*:\s*)"[0-9-]+"')
DESC_META_RE = re.compile(r'(<meta name="description" content=")([^"]*)(")')
DESC_OG_RE = re.compile(r'(<meta property="og:description" content=")([^"]*)(")')


def _chrome_date(spec: dict) -> str:
    """ページの「内容更新日」。台帳の updated を正とし、無ければ描画日。"""
    return (spec.get("updated") or TODAY)


def render_sitemap_lastmod(site: Path, pairs) -> bool:
    """sitemap の lastmod をページ単位の日付で上書きする（dateModified と揃える）。"""
    path = site / "sitemap.xml"
    if not path.exists():
        return False
    s = orig = path.read_text(encoding="utf-8")
    for rel, day in pairs:
        prefix = "en/" if rel.startswith("en/") else ""
        key = rel[len(prefix):-len("index.html")]
        url = "https://llm.okamomedia.tokyo/%s%s" % (prefix, key)
        s = re.sub(r"(<loc>%s</loc>\s*<lastmod>)[0-9-]+(</lastmod>)" % re.escape(url),
                   r"\g<1>%s\g<2>" % day, s)
    if s != orig:
        path.write_text(s, encoding="utf-8")
        return True
    return False


def render_page_chrome(site: Path, facts: dict) -> list:
    touched = []
    for spec in facts.get("page_chrome") or []:
        rel, lang = spec.get("path"), spec.get("lang", "ja")
        if not rel:
            continue
        p = site / rel
        if not p.exists():
            continue
        s0 = p.read_text(encoding="utf-8")
        s = s0
        day = _chrome_date(spec)
        bar = spec.get("bar") or ""
        if isinstance(bar, dict):          # {"ja": "...", "en": "..."} も許す
            bar = bar.get(lang, "")
        if bar:
            inner = (bar.replace("{date_text}", _fmt_date(day, lang))
                        .replace("{date}", day))
            s = UPDATED_BAR_RE.sub(
                lambda _m: '<div class="updated-bar">%s</div>' % inner, s, count=1)
        s = DATEMOD_RE.sub(lambda m: m.group(1) + '"%s"' % day, s)
        # 2026-12-10: description も台帳（page_chrome[].desc_ja/desc_en）から描く。
        # HTML を直接直すとコピーが増えて日英で食い違うため、正は1か所に置く。
        desc = (spec.get("desc_%s" % lang) or "").strip()
        if desc:
            s = DESC_META_RE.sub(lambda m: m.group(1) + desc + m.group(3), s, count=1)
            # og:description は meta description と別文面のページがある（SNS向けの短い文）。
            # 台帳に og_ja / og_en があればそれを優先し、無ければ desc を使う（後方互換）。
            og = (spec.get("og_%s" % lang) or "").strip() or desc
            s = DESC_OG_RE.sub(lambda m: m.group(1) + og + m.group(3), s, count=1)
        if s != s0:
            p.write_text(s, encoding="utf-8")
            touched.append(rel)
    return touched


# ------------------------------------------------- 台帳の書き戻し（shown_on）
# 2026-11-21: `shown_on` は手書きの欄で、コードは誰も更新していなかった。そのせいで
# 69モデルが実物と食い違い、企画候補が「pricing 未掲載」と嘘をついた（Akiraが公開
# ページを見て気づいた）。**描いた実物から作り直して書き戻す**ようにすれば、載せた
# 瞬間に正しくなり、二度と腐らない。
def _norm_name(text) -> str:
    import unicodedata
    return unicodedata.normalize("NFKC", str(text)).lower().replace(" ", "")


def compute_shown_on(site: Path, facts: dict) -> dict:
    """描かれた実物（/pricing/・/timeline/・data/models.json）から掲載面を求める。"""
    texts = {}
    for surf, rels in (("timeline", ("timeline/index.html", "en/timeline/index.html")),
                       ("pricing", ("pricing/index.html", "en/pricing/index.html"))):
        buf = []
        for rel in rels:
            try:
                buf.append((site / rel).read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
        texts[surf] = _norm_name(" ".join(buf))
    try:
        payload = json.loads((site / "data" / "models.json").read_text(encoding="utf-8"))
        texts["calculator"] = _norm_name(json.dumps(payload.get("models", []),
                                                    ensure_ascii=False))
    except Exception as e:  # noqa: BLE001
        print("  !! 計算機データを読めず（%s）: shown_on の書き戻しを見送る"
              % type(e).__name__)
        return {}
    out = {}
    for mid, r in (facts.get("models") or {}).items():
        if not isinstance(r, dict):
            continue
        # 台帳の名前は「A / B」の別名を含むことがある。計算機側は price.name で
        # 登録されるので、別名・price.name・id のどれかで一致すれば載っている。
        cands = [(r.get("price") or {}).get("name") or ""]
        for k in ("ja", "en"):
            cands += [x.strip() for x in str((r.get("names") or {}).get(k) or "").split("/")]
        cands.append(mid)
        cands = [c for c in cands if c and len(_norm_name(c)) >= 6]   # 短名は誤ヒット
        out[mid] = sorted({s for s, t in texts.items() if any(_norm_name(c) in t for c in cands)})
    return out


def write_back_shown_on(site: Path, ws: Path, facts: dict) -> list:
    """shown_on を実物から作り直して台帳へ書き戻す。変わったモデルidを返す。"""
    actual = compute_shown_on(site, facts)
    if not actual:
        return []
    changed = []
    for mid, r in (facts.get("models") or {}).items():
        if not isinstance(r, dict):
            continue
        want = actual.get(mid, [])
        if sorted(r.get("shown_on") or []) != want:
            r["shown_on"] = want
            changed.append(mid)
    if changed:
        (ws / FACTS_REL).write_text(json.dumps(facts, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    return changed


def run(site: Path, ws: Path) -> list[str]:
    """台帳から生成し、変更したファイルの一覧を返す（冪等）。"""
    facts = load_facts(ws)
    ids = [r["id"] for r in ordered_records(facts) if r.get("timeline", {}).get("ja_id")]
    changed = []
    for rel, lang in (("timeline/index.html", "ja"), ("en/timeline/index.html", "en")):
        # 台帳にあって HTML に無いエントリを挿し、退役 id を落とす（2026-11-21）
        entries = render_timeline_entries(site, rel, lang, facts)
        # 先に見出し・説明文を台帳から書き戻す（R5）。並べ替えはその後。
        prose = render_timeline_prose(site, rel, lang, facts)
        did = render_timeline(site, rel, lang, ids)
        if entries:
            print("  timeline insert: %s %d件" % (rel, entries))
        if prose:
            print("  timeline prose: %s %d件" % (rel, len(prose)))
        if entries or prose or did:
            changed.append(rel)
    for rel, lang in (("pricing/index.html", "ja"), ("en/pricing/index.html", "en")):
        before = (site / rel).read_text(encoding="utf-8") if (site / rel).exists() else ""
        render_pricing(site, rel, lang, facts)
        for err in PRICING_ERRORS:
            print("  pricing SKIP: %s" % err)
        after = (site / rel).read_text(encoding="utf-8") if (site / rel).exists() else ""
        if before != after:
            changed.append(rel)
    # 特集ページの本文（R16-a）。台帳が正で、HTMLの手編集は次の描画で戻る。
    for rel in render_features(site, facts):
        changed.append(rel)
    if render_models_json(site, facts):
        changed.append("data/models.json")
    touched = render_changelog(site, facts)
    changed.extend(touched)
    home = render_home(site, facts)
    changed.extend(home)
    if home:
        # トップは日英で同じ台帳から出るので、片方が変われば両方の
        # sitemap lastmod を揃える（11-14: /en/ だけ 11-07 で残った）
        touched.extend(["index.html", "en/index.html"])
    # ページ外枠（updated-bar / dateModified）は台帳から。日付は sitemap とも揃える。
    chrome = render_page_chrome(site, facts)
    if chrome:
        changed.extend(chrome)
        touched.extend(chrome)
    if render_sitemap(site, touched):
        changed.append("sitemap.xml")
    # page_chrome の日付は sitemap lastmod の正でもある（食い違うと check_dates が落ちる）
    pairs = [(sp["path"], _chrome_date(sp)) for sp in (facts.get("page_chrome") or [])
             if sp.get("path")]
    if render_sitemap_lastmod(site, pairs) and "sitemap.xml" not in changed:
        changed.append("sitemap.xml")
    for sp in (facts.get("page_chrome") or []):
        if sp.get("path") in changed and _chrome_date(sp) != TODAY:
            print("  !! %s: page_chrome の updated が %s のまま（内容を変えたら台帳を今日に上げる）"
                  % (sp["path"], _chrome_date(sp)))
    # 掲載面（shown_on）は描いた実物から作り直して台帳に書き戻す（2026-11-21）
    global LAST_SHOWN_ON_UPDATED
    LAST_SHOWN_ON_UPDATED = write_back_shown_on(site, ws, facts)
    if LAST_SHOWN_ON_UPDATED:
        print("  shown_on 更新: %dモデル（実物と食い違っていた）"
              % len(LAST_SHOWN_ON_UPDATED))
    return changed


@tool
def render_site() -> dict:
    """事実台帳（/workspace/data/facts.json）から timeline・計算機データ・更新履歴を生成する。

    **公開前の定型作業**。timeline の並び順（日付降順）・ja/en の一致・
    data/models.json の追加・/changelog/ の更新・sitemap lastmod を機械で揃える。
    何度実行しても結果は変わらない（冪等）。LLMコストは0。

    facts.json に事実を1件足してからこれを実行すれば、並び順や日英同期を手で直す
    必要はない（2026-11-14: 追記運用で降順が崩れ、ENだけ5件欠けた）。
    """
    site = Path(DEFAULT_SITE)
    ws = Path(DEFAULT_WS)
    try:
        changed = run(site, ws)
    except SystemExit as e:
        return {"status": "failed", "reason": str(e)}
    except Exception as e:  # noqa: BLE001
        return {"status": "failed", "reason": "%s: %s" % (type(e).__name__, e)}
    return {"status": "ok", "changed": changed,
            "ledger_updated": {"shown_on": LAST_SHOWN_ON_UPDATED},
            "note": "0件なら既に一致している。1件以上あるなら check_site_pages / check_dates を通してから site_upload"}


TOOL = render_site


def main(argv):
    site = Path(DEFAULT_SITE)
    ws = Path(DEFAULT_WS)
    for flag, attr in (("--site", "site"), ("--workspace", "ws")):
        if flag in argv:
            v = Path(argv[argv.index(flag) + 1])
            site, ws = (v, ws) if attr == "site" else (site, v)
    if "--check" in argv:
        facts = load_facts(ws)
        print("[check] facts.models=%d / features=%d"
              % (len(facts.get("models", {})), len(facts.get("features") or {})))
        return
    if "--extract-features" in argv:
        # 移行用（1回だけ）。ページ本文を台帳の1レコード2フィールドへ写す。
        feats = extract_features(site, ws)
        print("extract: %d page(s)" % len(feats))
        return
    changed = run(site, ws)
    print("render: %d file(s) changed" % len(changed))
    for c in changed:
        print("  -", c)


if __name__ == "__main__":
    main(sys.argv[1:])
