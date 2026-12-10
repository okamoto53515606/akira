#!/usr/bin/env python3
"""回帰テスト: 年表への新規エントリ挿入が日付降順を壊さないか（TL-DRAW / 2026-12-10）。

なぜ要るか（2026-12-10 の実害）:
    `tools/render_site.py` の `render_timeline_entries` は、台帳にあって HTML に無い
    `<article>` を **.tl-wrap の先頭にまとめて**挿していた。そのため
    2026-11-05 の `gemini-omni-1-2-flash` を足すと 2026-12-03 の `qwen4-open-source`
    より上に来て、年表が日付降順でなくなる（＝読者には「11-05 が 12-03 より新しい」
    ように見える）。run() は直後に render_timeline() で並べ直すが、
    **整列が効かない経路（単体呼び出し・途中で例外）では壊れた順序がそのまま残る**。

このテストが見るもの:
    1. 古い記事を1件足しても降順が保たれる（= 壊れた入力を検出できる）
    2. 一番新しい記事を足したら先頭に来る
    3. 既存記事の本文・相対順序は動かない
    4. 「先頭にまとめて挿す」旧実装を同じ検査関数に食わせると **必ず鳴る**
       （検査関数そのものが壊れて「常に PASS」になっていないことの確認）

実行:
    python3 tests/test_timeline_insert_order.py
    # 旧実装で鳴ることを実測する場合（バックアップがあるとき）:
    python3 tests/test_timeline_insert_order.py notes/backup-20261210/render_site.py.bak
終了コード 0=合格 / 1=不合格
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "render_site.py"
ART_RE = re.compile(r'<article class="tl-item[^"]*" id="([^"]+)">.*?</article>', re.S)
DATE_RE = re.compile(r'<div class="tl-date">([0-9-]+)')


def load_render_site(path=None):
    path = Path(path or TOOLS)
    loader = importlib.machinery.SourceFileLoader("render_site_tl_under_test", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------- 検査（これが本体）
def articles(html):
    """[(id, date, 全文)] を文書順で返す。"""
    out = []
    for m in ART_RE.finditer(html):
        dm = DATE_RE.search(m.group(0))
        out.append((m.group(1), dm.group(1) if dm else "0000-00-00", m.group(0).strip()))
    return out


def order_violations(html):
    """日付降順でない箇所を返す（空リストなら降順）。"""
    arts = articles(html)
    bad = []
    for i in range(len(arts) - 1):
        if arts[i][1] < arts[i + 1][1]:
            bad.append("%s(%s) が %s(%s) より上" % (arts[i][0], arts[i][1],
                                                    arts[i + 1][0], arts[i + 1][1]))
    return bad


# --------------------------------------------------------------- 材料
def art(aid, date, label="既存"):
    """テスト用の既存記事（.tl-wrap に入っている形）。"""
    return ('<article class="tl-item p-openai" id="%s"><div class="tl-card">'
            '<div class="tl-date">%s <span class="tl-provider-tag">OpenAI</span></div>'
            '<h2 class="tl-title">%s</h2><p class="tl-desc">%s の説明。</p></div></article>'
            % (aid, date, label, label))


def page(body):
    return ('<!doctype html><html lang="ja"><body><main>'
            '<div class="tl-wrap">\n%s\n</div></main></body></html>' % body)


def rec(mid, date, provider_class="p-google"):
    return {
        "id": mid, "provider": "Google", "provider_class": provider_class,
        "released": date, "status": "ga",
        "timeline": {
            "ja_id": mid, "en_id": mid + "-en",
            "title_ja": mid, "desc_ja": mid + " の説明。",
            "title_en": mid, "desc_en": mid + " desc.",
            "tag": {"label": "Google", "class": "google"},
            "sec": len(mid), "links": {"ja": [], "en": []},
        },
    }


EXISTING = [("qwen4-open-source", "2026-12-03"),
            ("glm-5-4", "2026-12-02"),
            ("mai-2", "2026-11-10")]


def make_site(tmp, body=None):
    body = body if body is not None else "\n".join(art(a, d, a) for a, d in EXISTING)
    p = Path(tmp) / "timeline"
    p.mkdir(parents=True, exist_ok=True)
    f = p / "index.html"
    f.write_text(page(body), encoding="utf-8")
    return f


def facts_with(*recs):
    return {"models": {r["id"]: r for r in recs}, "timeline_retired": []}


# --------------------------------------------------------------- ケース
def case_older_entry(rs):
    """2026-11-05 を足しても 2026-12-03 の上に来ない（今回の実害そのもの）。"""
    tmp = tempfile.mkdtemp(prefix="tl-order-old-")
    f = make_site(tmp)
    before = articles(f.read_text(encoding="utf-8"))
    rs.render_timeline_entries(Path(tmp), "timeline/index.html", "ja",
                               facts_with(rec("gemini-omni-1-2-flash", "2026-11-05")))
    html = f.read_text(encoding="utf-8")
    after = articles(html)
    ids = [a[0] for a in after]
    errs = []
    if order_violations(html):
        errs.append("降順が崩れた: %s" % order_violations(html))
    if ids.index("gemini-omni-1-2-flash") < ids.index("qwen4-open-source"):
        errs.append("omni(2026-11-05) が qwen4(2026-12-03) より上にある: %s" % ids)
    if len(after) != len(before) + 1:
        errs.append("件数が %d→%d（1件だけ増えるはず）" % (len(before), len(after)))
    if [a[2] for a in before] != [a[2] for a in after if a[0] in dict((b[0], 1) for b in before)]:
        errs.append("既存記事の本文が書き換わった")
    return errs


def case_newest_entry(rs):
    """一番新しい記事は先頭に来る。"""
    tmp = tempfile.mkdtemp(prefix="tl-order-new-")
    f = make_site(tmp)
    rs.render_timeline_entries(Path(tmp), "timeline/index.html", "ja",
                               facts_with(rec("gemini-nano-banana-3", "2026-12-08")))
    html = f.read_text(encoding="utf-8")
    errs = []
    if order_violations(html):
        errs.append("降順が崩れた: %s" % order_violations(html))
    if articles(html)[0][0] != "gemini-nano-banana-3":
        errs.append("先頭が %s（2026-12-08 が先頭のはず）" % articles(html)[0][0])
    return errs


def case_mixed_entries(rs):
    """古い1件＋新しい1件を同時に足しても、既存の相対順序を保ったまま降順。"""
    tmp = tempfile.mkdtemp(prefix="tl-order-mixed-")
    f = make_site(tmp)
    rs.render_timeline_entries(Path(tmp), "timeline/index.html", "ja",
                               facts_with(rec("gemini-omni-1-2-flash", "2026-11-05"),
                                          rec("gemini-nano-banana-3", "2026-12-08")))
    html = f.read_text(encoding="utf-8")
    ids = [a[0] for a in articles(html)]
    errs = []
    if order_violations(html):
        errs.append("降順が崩れた: %s" % order_violations(html))
    keep = [i for i in ids if i in dict(EXISTING)]
    if keep != [a for a, _ in EXISTING]:
        errs.append("既存記事の相対順序が変わった: %s" % keep)
    return errs


def case_gate_catches_broken():
    """検査関数そのものの確認: **先頭にまとめて挿す旧実装**を食わせると必ず鳴る。"""
    body = "\n".join(art(a, d, a) for a, d in EXISTING)
    html = page(body)
    old_style = html.replace('<div class="tl-wrap">',
                             '<div class="tl-wrap">\n' + art("gemini-omni-1-2-flash",
                                                            "2026-11-05"))
    errs = []
    if not order_violations(old_style):
        errs.append("旧実装（先頭挿入）の壊れを検出できていない＝ゲートが常にPASS")
    if not order_violations(html):
        pass
    else:
        errs.append("正常な入力を壊れと誤判定した")
    return errs


CASES = [("older-entry", case_older_entry),
         ("newest-entry", case_newest_entry),
         ("mixed-entries", case_mixed_entries),
         ("gate-catches-broken", case_gate_catches_broken)]


def main(argv):
    rs = load_render_site(argv[1] if len(argv) > 1 else None)
    failed = 0
    for name, fn in CASES:
        try:
            errs = fn(rs) if fn.__code__.co_argcount else fn()
        except Exception as e:                      # noqa: BLE001
            errs = ["例外: %s: %s" % (type(e).__name__, e)]
        if errs:
            failed += 1
            print("FAIL %s" % name)
            for e in errs:
                print("     - %s" % e)
        else:
            print("PASS %s" % name)
    print("\n%d/%d PASS" % (len(CASES) - failed, len(CASES)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
