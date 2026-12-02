"""OGカード（ページ先頭のメインビジュアル）を**台帳から**描き直す（2026-11-17 追加）。

なぜ:
    /china-ai/ のメインビジュアルに「2026-10-29」と「Qwen 4 は学習中」が
    残ったまま、本文だけ 2026-11-14 に更新されていた。原因は**画像が
    生成スクリプトの文字列リテラルで、本文と機械的につながっていない**こと。
    （`parts/og/make_og_2026-10-29.py` の SPECS に直書きされていた）

    ここでは画像の仕様（見出し・箇条書き・URL・日付）を
    `data/og_specs.json` に**データとして**持たせ、描画はコードで行う。
    ページを更新したら「スペックの日付を上げて描き直す」だけになり、
    監査（page_audit.py の R5）が本文の日付と画像の日付のズレを検出できる。

使い方:
    python og_card.py --specs data/og_specs.json --out /tmp/site/assets/og <page>
    python og_card.py --specs data/og_specs.json --list
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime

W, H = 1200, 630
BG1 = (9, 17, 28)
BG2 = (16, 32, 48)
ACCENT = (15, 118, 110)     # teal。サイトのアクセントと同系
KICKER = (120, 220, 205)
TEXT = (232, 240, 248)
MUTED = (150, 172, 192)
FOOT = (110, 132, 152)

# OGカードに焼いてはいけない「日付・年月」の検出（2026-12-03 追加）。
# 対象: 2026-11-23 / 2026/11/23 / 2026.11.23 / 2026年11月23日 / 2026年11月 /
#       November 2026 / 23 November 2026
# 対象外: モデル名の版数（GPT-5.6 Sol・V4.1-Flash-1017）・金額（$0.75）・
#         コンテキスト長（1.05M・128K）・パラメータ数（750B）
DATE_LIKE_RE = re.compile(
    r"20\d{2}\s*(?:"
    r"年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?"
    r"|[-/.]\s*\d{1,2}(?:\s*[-/.]\s*\d{1,2})?"
    r")"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+20\d{2}",
    re.I,
)

FONT_DIRS = [
    os.environ.get("AKIRA_FONT_DIR", ""),
    "/tmp/ogfonts",
    "/app/fonts",
    os.path.join(os.environ.get("WORKSPACE_LOCAL_DIR", "/workspace"), "fonts"),
]
FONT_NAMES = {
    True: ["NotoSansJP-Bold.otf", "NotoSansJP-Bold.ttf", "NotoSansCJKjp-Bold.otf"],
    False: ["NotoSansJP-Regular.otf", "NotoSansJP-Regular.ttf", "NotoSansCJKjp-Regular.otf"],
}


def _font_file(bold: bool) -> str:
    """日本語が出せるフォントのパスを返す（無ければ空文字）。"""
    env = os.environ.get("AKIRA_FONT")
    if env and os.path.isfile(env):
        return env
    for d in FONT_DIRS:
        if not d:
            continue
        for name in FONT_NAMES[bold]:
            p = os.path.join(d, name)
            if os.path.isfile(p) and os.path.getsize(p) > 500_000:
                return p
        # ディレクトリ内の *Bold*.otf / *Regular*.otf も許す
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                low = f.lower()
                if not low.endswith((".otf", ".ttf")):
                    continue
                if bold and "bold" in low:
                    return os.path.join(d, f)
                if not bold and "regular" in low:
                    return os.path.join(d, f)
    return ""


def _fonts():
    from PIL import ImageFont  # ローカルimportにして未使用時の依存を避ける

    bold, reg = _font_file(True), _font_file(False)
    if not bold or not reg:
        raise RuntimeError(
            "日本語フォントが見つかりません（/tmp/ogfonts か AKIRA_FONT_DIR に置いてください）")
    cache: dict = {}

    def get(size: int, is_bold: bool = False):
        key = (size, is_bold)
        if key not in cache:
            cache[key] = ImageFont.truetype(bold if is_bold else reg, size)
        return cache[key]

    return get


def _wrap(draw, text: str, font, maxw: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=font) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def render(spec: dict, out_path: str) -> str:
    """1枚描いて out_path に保存する。"""
    from PIL import Image, ImageDraw

    assert_no_dates(spec)
    get = _fonts()
    im = Image.new("RGB", (W, H), BG1)
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)],
               fill=tuple(int(BG1[i] + (BG2[i] - BG1[i]) * t) for i in range(3)))
    d.rectangle([0, 0, W, 10], fill=ACCENT)

    d.text((80, 58), spec.get("kicker", "LLM Data Hub"), font=get(30, True), fill=KICKER)
    d.rectangle([80, 116, 220, 124], fill=ACCENT)

    # 見出し（2行に収まるまで縮小）
    size = 74
    while True:
        f = get(size, True)
        lines = _wrap(d, spec.get("title", ""), f, W - 160)
        if len(lines) <= 2 or size <= 44:
            break
        size -= 6
    y = 168
    for ln in lines:
        d.text((80, y), ln, font=f, fill=TEXT)
        y += int(size * 1.28)

    # 箇条書き
    # 2026-11-19: 文字数を固定で決め打ちしていたため、長い箇条書きが下のURL行と
    # 重なっていた（/timeline/ の描き直しで発覚）。**収まるまで自動で縮める**。
    y = max(y + 34, 400)
    facts = [f for f in spec.get("facts", [])[:3]]
    bottom = H - 96          # ここより下はURL・日付の帯
    lines_per, f_fact, step = [], get(32), 44
    for size in (32, 30, 28, 26, 24, 22):
        f_fact = get(size)
        step = int(size * 1.38)
        lines_per = [_wrap(d, f, f_fact, W - 200) for f in facts]
        height = sum(len(ls) for ls in lines_per) * step + 8 * len(facts)
        if y + height <= bottom:
            break
    for fact, lines in zip(facts, lines_per):
        if y + len(lines) * step > bottom:      # それでも入らない分は切る
            lines = lines[: max(1, (bottom - y) // step)]
            if lines and not lines[-1].endswith("…"):
                lines[-1] = lines[-1][: -1] + "…"
        d.ellipse([82, y + step // 3, 96, y + step // 3 + 14], fill=ACCENT)
        for i, ln in enumerate(lines):
            d.text((116, y), ln, font=f_fact, fill=TEXT if i == 0 else MUTED)
            y += step
        y += 8

    d.text((80, H - 64), spec.get("url", "llm.okamomedia.tokyo"),
           font=get(24), fill=FOOT)
    # 2026-12-01: カードに「いつ時点か」は**焼かない**。
    #   - 画像URLは `?v=<generated>` で内容が変われば変わるが、SNS側のキャッシュは
    #     URL単位で数日〜数週間残る。日付を焼くと、取り直されなかったときに
    #     **古い日付が読者に見える**（サイトが古く見える）。焼かなければ、カードの
    #     中身が事実（モデル名・単価）である限り、古く見えない。
    #   - 鮮度の表明は HTML 側（updated-bar / JSON-LD / sitemap・max-age=300）に一本化。
    #   - 「画像が本文より古い」の検出は R5（og_specs の as_of/generated と dateModified）が
    #     担うので、ピクセルに日付を焼く必要はない（課題230 の意図はそちらで満たす）。
    # 11-29 に as_of を焼いたのはこの逆を行っていた。理由（焼いた日付で緑にしない）は
    # R5 の比較対象を as_of にすることで満たしている。
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    im.save(out_path, "PNG", optimize=True)
    return out_path


def facts_digest(spec: dict) -> str:
    """本文（見出し＋箇条書き）のハッシュ。描き忘れ検出の補助に使う。"""
    body = "\n".join([spec.get("kicker", ""), spec.get("title", "")] + spec.get("facts", []))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def load_specs(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _version(spec: dict) -> str:
    """キャッシュを跨ぐための版。生成日そのもの（YYYY-MM-DD → YYYYMMDD）。"""
    return str(spec.get("generated", "")).replace("-", "")


def expected_url(spec: dict) -> str:
    return "%s?v=%s" % (spec.get("og_url_base", "https://llm.okamomedia.tokyo/assets/og/")
                        + spec["image"], _version(spec))


def wire_site(site_dir: str, specs_path: str, only: list | None = None) -> list:
    """HTMLの og:image / twitter:image / key-visual のURLを **?v=<生成日>** に合わせる。

    なぜ:
        2026-11-17、OGカードを差し替えたのに「古い画像のまま」と言われた。
        S3のオブジェクトは新しくなっていたが、CloudFront もブラウザも
        **同じURLのまま古いコピーを持っていた**（そもそも Cache-Control が無く、
        キャッシュ期間が不定だった）。
        URLに生成日を入れれば、描き直した瞬間に別URLになるので、
        CDNもブラウザも取り違えようがない（＝invalidationの取りこぼしに依存しない）。

    対象は og_specs に登録されているページだけ（未登録ページは何もしない）。
    """
    import re

    data = load_specs(specs_path)
    changed = []
    for page, spec in sorted((data.get("pages") or {}).items()):
        if only and page not in only:
            continue
        p = os.path.join(site_dir, page)
        if not os.path.isfile(p):
            changed.append("%s: ページが無い（skip）" % page)
            continue
        with open(p, encoding="utf-8") as fh:
            s = fh.read()
        before = s
        fname = re.escape(spec["image"])
        url = "https://llm.okamomedia.tokyo/assets/og/%s?v=%s" % (spec["image"], _version(spec))
        # 絶対URL（og:image / twitter:image）: 既存の ?v= は入れ替える
        s = re.sub(r'https://llm\.okamomedia\.tokyo/assets/og/%s(\?v=[0-9A-Za-z._-]+)?' % fname,
                   url, s)
        # 相対URL（本文の key-visual img）: クォート込みで置換する
        s = re.sub(r'"/assets/og/%s(\?v=[0-9A-Za-z._-]+)?"' % fname,
                   '"/assets/og/%s?v=%s"' % (spec["image"], _version(spec)), s)
        if s != before:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(s)
            changed.append("%s → %s?v=%s" % (page, spec["image"], _version(spec)))
    return changed


def save_specs(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def date_like_phrases(spec: dict) -> list:
    """カードに焼こうとしている文字列のうち、日付・年月を含むものを返す（2026-12-03）。

    なぜ:
        2026-12-01 に「as_of を焼かない」ようにしたが、**箇条書きの文面**は
        素通しだった。12-03 のランは `/timeline/` のカードに
        「2025年1月〜2026年11月。発表日・料金・出典を1行ずつ」「GLM-5.4（2026-11-23）…」
        を焼き、okamo から「OG画像に日付を入れないルールだったはず」と指摘された。
        描画側で as_of を消すだけでは足りない。**文面そのもの**を見る。
    """
    out = []
    for t in [spec.get("title") or ""] + list(spec.get("facts") or []):
        if DATE_LIKE_RE.search(str(t)):
            out.append(str(t))
    return out


def assert_no_dates(spec: dict, page: str = "") -> None:
    """日付を含む文面は描かせない（fail-closed）。"""
    bad = date_like_phrases(spec)
    if bad:
        raise ValueError(
            "OGカードに日付を焼こうとしています%s: %s / "
            "日付・年月は画像に焼かない（SNSのキャッシュに古い日付が残る）。"
            "鮮度はHTML（updated-bar / JSON-LD / sitemap）で表明し、"
            "カードには長持ちする事実（モデル名・単価・一言）だけを書く"
            % (("（%s）" % page) if page else "", " ｜ ".join(bad)))


def render_page(specs_path: str, page: str, out_dir: str, today: str | None = None,
                dry: bool = False) -> dict:
    """1ページ分を描画し、spec の generated を今日に更新して保存する。"""
    data = load_specs(specs_path)
    pages = data.setdefault("pages", {})
    if page not in pages:
        raise KeyError("og_specs に %s がありません" % page)
    spec = pages[page]
    # dry でも止める（描く前に気づかせる）
    assert_no_dates(spec, page)
    today = today or datetime.now().strftime("%Y-%m-%d")
    spec["generated"] = today
    spec["digest"] = facts_digest(spec)
    out = os.path.join(out_dir, spec["image"])
    if not dry:
        render(spec, out)
        save_specs(specs_path, data)
    return {"page": page, "image": out, "generated": today,
            "digest": spec["digest"], "bytes": os.path.getsize(out) if not dry and os.path.exists(out) else 0}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", default=os.path.join(
        os.environ.get("WORKSPACE_LOCAL_DIR", "/workspace"), "data", "og_specs.json"))
    ap.add_argument("--out", default="/tmp/site/assets/og")
    ap.add_argument("--date", default=None)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--wire", default=None, metavar="SITE_DIR",
                    help="HTMLのog:image等を ?v=<生成日> に合わせる（描き直した後に実行）")
    ap.add_argument("pages", nargs="*")
    args = ap.parse_args(argv)

    if args.wire:
        for line in wire_site(args.wire, args.specs, only=args.pages or None):
            print("wire: " + line)
        return 0

    data = load_specs(args.specs)
    targets = args.pages or sorted(data.get("pages", {}))
    if not targets:
        print("no pages")
        return 1
    refused = 0
    for p in targets:
        try:
            r = render_page(args.specs, p, args.out, today=args.date, dry=args.dry)
        except ValueError as e:      # 日付を焼こうとした（2026-12-03）
            print("REFUSED %-34s %s" % (p, e))
            refused += 1
            continue
        print("%-38s -> %-28s %s %s" % (p, os.path.basename(r["image"]),
                                        r["generated"], r["digest"]))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
