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

2026-12-05: **SVGを原本にした**（描画は SVG、配信は PNG）。
    - `build_svg()` が台帳から決定的にSVGを組み立てる（文字は `<text>` なので grep/diff できる）。
    - `render()` は SVG を `data/og_svg/<name>.svg` に保存し、そこから PNG を焼く。
      PNG は SVG の写像なので、原本と配信物が食い違わない。
    - ラスタライズはローカルのみ（cairosvg／rsvg-convert）。**LLMも外部APIも使わない**。
    - 画像の文字列を機械で照合できるので、視認チェック（S10）はテキスト突合に置き換えられる。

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
import shutil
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

# SVGの `font-family`。Docker では `/tmp/ogfonts/NotoSansJP-*.otf` の家族名。
# （fontconfig が見ているかは `_prepare_fontconfig()` で担保する）
FAMILY = os.environ.get("AKIRA_OG_FONT_FAMILY", "Noto Sans JP")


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


def _wrap_font(font, text: str, maxw: int) -> list[str]:
    """`_wrap` と同じ折り返しを、画像を作らずに文字幅だけで行う。

    SVGの `<text>` は自動折り返しをしないので、改行位置はこちらで決める。
    字幅はフォントの advance width なので、Pillow で測った値は
    ラスタライザ（cairo/fontconfig 等）が描く幅と一致する。
    """
    lines, cur = [], ""
    for ch in str(text):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if font.getlength(cur + ch) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb)


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _text_el(x: int, y_top: int, size: int, bold: bool, color, content: str, get) -> str:
    """Pillow の `d.text((x, y_top), ...)` 相当を SVG の `<text>` にする。

    SVG の y は**ベースライン**なので、フォントの ascent を足して合わせる。
    """
    ascent = get(size, bold).getmetrics()[0]
    return ('  <text x="%d" y="%d" font-family="%s" font-size="%d" '
            'font-weight="%s" fill="%s" xml:space="preserve">%s</text>'
            % (x, int(round(y_top + ascent)), FAMILY, size,
               "700" if bold else "400", _hex(color), _esc(content)))


def _layout(spec: dict, get) -> dict:
    """文字の折り返しと座標を決める（Pillow は**計測だけ**に使う）。"""
    title_size = 74
    while True:
        tf = get(title_size, True)
        title_lines = _wrap_font(tf, spec.get("title", ""), W - 160)
        if len(title_lines) <= 2 or title_size <= 44:
            break
        title_size -= 6
    title_step = int(title_size * 1.28)
    start_y = max(168 + len(title_lines) * title_step + 34, 360)
    bottom = H - 96          # ここより下はURLの帯
    facts = [str(f) for f in (spec.get("facts") or [])[:3]]

    fact_size, step, fact_lines = 22, int(22 * 1.38), []
    for size in (32, 30, 28, 26, 24, 22, 20):
        f = get(size)
        fact_size, step = size, int(size * 1.38)
        fact_lines = [_wrap_font(f, t, W - 200) for t in facts]
        height = sum(len(ls) for ls in fact_lines) * step + 8 * len(facts)
        if start_y + height <= bottom:
            break

    # 入らない箇条書きは**丸ごと落とす**（2026-12-06）。
    #   以前は末尾を「…」で切っていたため、6ページに切り詰めが焼かれた。
    #   画像に「…」が残ると未完成に見えるし、意味も落ちる。落とした事実は
    #   `dropped_facts` として返し、監査（audit_og_cards）が ERROR にする。
    kept, dropped, y = [], [], start_y
    for txt, lines in zip(facts, fact_lines):
        if y + len(lines) * step > bottom:
            dropped.append(txt)
            continue
        kept.append(lines)
        y += len(lines) * step + 8
    if not kept and fact_lines:          # 1件も入らないなら先頭だけは必ず出す
        kept = [fact_lines[0][: max(1, (bottom - start_y) // step)]]
        dropped = facts[1:]
        y = start_y + len(kept[0]) * step + 8
    return {"title_lines": title_lines, "title_size": title_size,
            "title_step": title_step, "facts": kept, "fact_size": fact_size,
            "step": step, "start_y": start_y, "bottom_y": y,
            "dropped_facts": dropped}


def build_svg(spec: dict, get=None, lay: dict | None = None) -> str:
    """台帳の1ページ分から OGP カードの SVG を組み立てる（決定的・文字はテキスト）。

    ここが**原本**。PNG はこの SVG を焼いたものなので、
    「画像に焼かれている文字」は grep でも diff でも検証できる。
    """
    get = get or _fonts()
    lay = lay or _layout(spec, get)
    alt = " / ".join([spec.get("kicker", ""), spec.get("title", "")]
                     + [str(t) for t in (spec.get("facts") or [])]).strip(" /")
    lines = []
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d" role="img">' % (W, H, W, H),
        "  <title>%s</title>" % _esc(alt),
        "  <desc>%s</desc>" % _esc(spec.get("url", "llm.okamomedia.tokyo")),
        '  <defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">',
        '    <stop offset="0" stop-color="%s"/>' % _hex(BG1),
        '    <stop offset="1" stop-color="%s"/>' % _hex(BG2),
        "  </linearGradient></defs>",
        '  <rect width="%d" height="%d" fill="url(#bg)"/>' % (W, H),
        '  <rect x="0" y="0" width="%d" height="10" fill="%s"/>' % (W, _hex(ACCENT)),
    ]
    kicker = spec.get("kicker", "LLM Data Hub")
    lines.append(kicker)
    out.append(_text_el(80, 58, 30, True, KICKER, kicker, get))
    out.append('  <rect x="80" y="116" width="140" height="8" fill="%s"/>' % _hex(ACCENT))
    y = 168
    for ln in lay["title_lines"]:
        out.append(_text_el(80, y, lay["title_size"], True, TEXT, ln, get))
        lines.append(ln)
        y += lay["title_step"]
    y = lay["start_y"]
    for fs in lay["facts"]:
        out.append('  <circle cx="89" cy="%d" r="7" fill="%s"/>'
                   % (y + lay["step"] // 3 + 7, _hex(ACCENT)))
        for i, ln in enumerate(fs):
            out.append(_text_el(116, y, lay["fact_size"], False,
                                TEXT if i == 0 else MUTED, ln, get))
            lines.append(ln)
            y += lay["step"]
        y += 8
    url = spec.get("url", "llm.okamomedia.tokyo")
    out.append(_text_el(80, H - 64, 24, False, FOOT, url, get))
    lines.append(url)
    out.append("</svg>")
    lay["lines"] = lines
    return "\n".join(out) + "\n"


def read_svg_texts(svg_path: str) -> list[str]:
    """SVG の `<text>` を出現順に取り出す（＝画像に焼かれる文字そのもの）。"""
    import html as _html

    with open(svg_path, encoding="utf-8") as fh:
        svg = fh.read()
    return [_html.unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", svg, re.S)]


def verify_svg(svg_path: str, expected: list[str]) -> None:
    """SVG に焼かれる文字が、組み立てた文字列と**完全に一致**することを確かめる。

    ここが「PNGと台帳がズレない」の土台。エスケープミスや SVG 生成の退行は
    ここで落ちる（描いたのに中身が違う、を線で防ぐ）。
    """
    got = read_svg_texts(svg_path)
    if got != list(expected):
        raise ValueError("SVGの文字が仕様と違います: 期待%d行 / 実際%d行 %s"
                         % (len(expected), len(got),
                            [x for x in expected if x not in got][:3]))


def _norm(text: str) -> str:
    """折り返しの差を消して比べるための正規化（空白・改行を除く）。"""
    return re.sub(r"\s+", "", str(text))


def spec_vs_svg(spec: dict, svg_path: str) -> list[str]:
    """台帳の文面と、SVGに**焼かれている**文字の食い違いを返す（空なら一致）。

    2026-12-06: Gemini にカードを読ませる代わりに、ここで決定論的に見る。
        - 台帳を直して描き直していない（画像が古い）→ 一致しない
        - 入り切らない箇条書きを落とした → 一致しない
    折り返しは空白の差として消す（語順・文字は変えない）。
    """
    if not os.path.isfile(svg_path):
        return ["SVG原本が無い: %s" % os.path.basename(svg_path)]
    want = _norm(spec.get("kicker", "") + spec.get("title", "")
                 + "".join(str(f) for f in (spec.get("facts") or []))
                 + spec.get("url", "llm.okamomedia.tokyo"))
    got = _norm("".join(read_svg_texts(svg_path)))
    if want == got:
        return []
    problems = []
    for t in [spec.get("kicker", ""), spec.get("title", "")] + list(spec.get("facts") or []):
        if t and _norm(t) not in got:
            problems.append("焼かれていない: %s" % str(t)[:50])
    if not problems:
        problems.append("焼かれた文字が台帳と違う（描き直し忘れ／余分な文字）")
    return problems


def backfill(specs_path: str, site_dir: str, svg_dir: str, dry: bool = False) -> list[str]:
    """既存カードの `burned` / `png_md5` を、SVGとPNGの実物から埋める（2026-12-06）。

    描き直さずに「今のSVGに何が焼かれているか」を台帳へ記録する。
    同時に台帳との食い違いを返すので、古いカードはそのまま欠陥として見える。
    """
    data = load_specs(specs_path)
    rows = []
    for page, spec in sorted((data.get("pages") or {}).items()):
        svg = os.path.join(svg_dir, os.path.splitext(spec["image"])[0] + ".svg")
        png = os.path.join(site_dir, "assets", "og", spec["image"])
        if not os.path.isfile(png):
            png = os.path.join(site_dir, spec["image"])      # og ディレクトリ直指定も許す
        if not os.path.isfile(svg):
            rows.append("%-42s SVG原本なし（描き直しが必要）" % page)
            continue
        texts = read_svg_texts(svg)
        spec["burned"] = texts
        spec["burned_sha"] = hashlib.sha256(
            "\n".join(texts).encode("utf-8")).hexdigest()[:12]
        if os.path.isfile(png):
            with open(png, "rb") as fh:
                spec["png_md5"] = hashlib.md5(fh.read()).hexdigest()
        bad = spec_vs_svg(spec, svg)
        if bad:
            rows.append("%-42s 食い違い%d件: %s" % (page, len(bad), " / ".join(bad[:2])))
        else:
            rows.append("%-42s OK（焼いた文字=%d行）" % (page, len(texts)))
    if not dry:
        save_specs(specs_path, data)
    return rows


def _prepare_fontconfig() -> str | None:
    """ローカルのフォントを cairo/fontconfig に見せる。

    python:*-slim の fontconfig は /tmp を走査しないため、`/tmp/ogfonts` に置いた
    Noto Sans JP は既定では見つからない。fonts.conf を1枚書いて
    `FONTCONFIG_FILE` を差す（画像は変わらないが、フォント解決だけ通す）。
    """
    if os.environ.get("FONTCONFIG_FILE"):
        return os.environ["FONTCONFIG_FILE"]
    font = _font_file(True)
    if not font:
        return None
    d = os.path.dirname(os.path.abspath(font))
    known = ("/usr/share/fonts", "/usr/local/share/fonts",
             os.path.expanduser("~/.fonts"),
             os.path.expanduser("~/.local/share/fonts"))
    if any(d == k or d.startswith(k + os.sep) for k in known):
        return None                      # システム側に入っている＝そのまま見える
    conf = "/tmp/ogfonts.fonts.conf"
    with open(conf, "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0"?>\n'
                 '<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n'
                 "<fontconfig>\n  <dir>%s</dir>\n"
                 "  <cachedir>/tmp/fc-cache</cachedir>\n"
                 '  <include ignore_missing="yes">/etc/fonts/fonts.conf</include>\n'
                 "</fontconfig>\n" % d)
    os.environ["FONTCONFIG_FILE"] = conf
    return conf


def _rasterize_cairosvg(svg_path: str, png_path: str) -> None:
    import cairosvg

    cairosvg.svg2png(url=svg_path, write_to=png_path,
                     output_width=W, output_height=H,
                     background_color=_hex(BG1))


def _rasterize(svg_path: str, png_path: str) -> str:
    """SVG → PNG。ローカルのラスタライザのみ（LLM・外部APIは使わない）。

    優先順: cairosvg（pip依存・プロセス内）→ rsvg-convert（apt）。
    `AKIRA_SVG_RASTERIZER=cairosvg|rsvg-convert` で固定できる。
    resvg は linux バイナリが新しい glibc を要求するため既定にしない
    （python:3.12-slim = Debian bookworm の glibc 2.36 で動かない版がある）。
    """
    order = os.environ.get("AKIRA_SVG_RASTERIZER", "").strip()
    errors = []
    if order in ("", "cairosvg"):
        try:
            _prepare_fontconfig()
            _rasterize_cairosvg(svg_path, png_path)
            return "cairosvg"
        except Exception as e:      # noqa: BLE001  フォールバックへ
            errors.append("cairosvg: %s" % e)
            if order == "cairosvg":
                raise
    exe = order if order and order not in ("cairosvg",) else shutil.which("rsvg-convert")
    if exe and os.path.exists(exe):
        import subprocess
        subprocess.run([exe, "-w", str(W), "-h", str(H), "-o", png_path, svg_path],
                       check=True, capture_output=True)
        return os.path.basename(exe)
    errors.append("rsvg-convert が見つからない")
    raise RuntimeError("SVG→PNG のラスタライザがありません（%s）。"
                       "`pip install cairosvg` か `apt install librsvg2-bin` を入れてください。"
                       % " ｜ ".join(errors))


def _verify_png(path: str) -> None:
    """焼けたPNGが「1200x630」で「背景だけ」でないことを確かめる（fail-closed）。"""
    from PIL import Image

    with Image.open(path) as im:
        if im.size != (W, H):
            raise ValueError("OG画像の実寸が %s（期待 %dx%d）: %s" % (im.size, W, H, path))
        raw = im.convert("RGB").resize((120, 63)).tobytes()
    px = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]
    base = px[0]
    ink = sum(1 for c in px if sum(abs(c[i] - base[i]) for i in range(3)) > 40)
    ratio = ink / float(len(px))
    if len(set(px)) < 8 or ratio < 0.01:
        raise ValueError("OG画像がほぼ空です（文字が描けていない疑い）: ink=%.3f colors=%d %s"
                         % (ratio, len(set(px)), path))


def render(spec: dict, out_path: str, svg_path: str | None = None,
           get=None, lay: dict | None = None) -> dict:
    """1枚描く。SVG（原本）を保存してから、そこから PNG を焼く。

    Returns: {image, svg, bytes, title_size, fact_size, bottom_y,
              burned（焼いた文字の並び）, burned_sha, png_md5, dropped_facts}

    2026-12-06: 描いた後にSVGを**読み戻して**仕様と照合する（`verify_svg`）。
        文字のエスケープミスや組み立て退行はここで落ちる。
        `burned` を台帳に残せば、「今のSVGに何が焼かれているか」をフォント無しでも
        照合できる（GeminiのOCRに頼らない監査の土台）。
    """
    assert_no_dates(spec)
    get = get or _fonts()
    lay = lay or _layout(spec, get)
    svg = build_svg(spec, get, lay)
    if not svg_path:
        svg_path = os.path.splitext(out_path)[0] + ".svg"
    for p in (out_path, svg_path):
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(svg_path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    verify_svg(svg_path, lay["lines"])
    _rasterize(svg_path, out_path)
    _verify_png(out_path)
    with open(out_path, "rb") as fh:
        png_md5 = hashlib.md5(fh.read()).hexdigest()
    return {"image": out_path, "svg": svg_path, "bytes": os.path.getsize(out_path),
            "title_size": lay["title_size"], "fact_size": lay["fact_size"],
            "bottom_y": lay["bottom_y"], "burned": lay["lines"],
            "burned_sha": hashlib.sha256("\n".join(lay["lines"]).encode("utf-8"))
            .hexdigest()[:12],
            "png_md5": png_md5, "dropped_facts": lay.get("dropped_facts") or []}
    return {"image": out_path, "svg": svg_path, "bytes": os.path.getsize(out_path),
            "title_size": lay["title_size"], "fact_size": lay["fact_size"],
            "bottom_y": lay["bottom_y"]}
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
        # 絶対URL（og:image / twitter:image）: 既存のクエリは入れ替える
        s = re.sub(r'https://llm\.okamomedia\.tokyo/assets/og/%s(\?[^"\']*)?' % fname,
                   url, s)
        # 相対URL（本文の key-visual img）: クォート込みで置換する
        s = re.sub(r'"/assets/og/%s(\?[^"]*)?"' % fname,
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

    2026-12-06: `kicker` を見ていなかった。`/speech-api-pricing/` の kicker に
        「2026年11月版」「Nov 2026」が焼かれたまま公開された（描画は通っていた）。
    """
    out = []
    texts = [spec.get("kicker") or "", spec.get("title") or ""] + list(spec.get("facts") or [])
    for t in texts:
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
                dry: bool = False, svg_dir: str | None = None) -> dict:
    """1ページ分を描画し、spec の generated を今日に更新して保存する。

    `svg_dir` を省いた場合は台帳と同じディレクトリの `og_svg/` に置く。
    """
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
    svg_dir = svg_dir or os.path.join(os.path.dirname(os.path.abspath(specs_path)), "og_svg")
    svg_out = os.path.join(svg_dir, os.path.splitext(spec["image"])[0] + ".svg")
    meta = {}
    if not dry:
        meta = render(spec, out, svg_path=svg_out)
        spec["burned"] = meta["burned"]
        spec["burned_sha"] = meta["burned_sha"]
        spec["png_md5"] = meta["png_md5"]
        if meta.get("dropped_facts"):
            spec["dropped_facts"] = meta["dropped_facts"]
        else:
            spec.pop("dropped_facts", None)
        save_specs(specs_path, data)
    return {"page": page, "image": out, "svg": svg_out, "generated": today,
            "digest": spec["digest"],
            "bytes": os.path.getsize(out) if not dry and os.path.exists(out) else 0,
            "title_size": meta.get("title_size"), "fact_size": meta.get("fact_size"),
            "dropped": meta.get("dropped_facts") or []}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs", default=os.path.join(
        os.environ.get("WORKSPACE_LOCAL_DIR", "/workspace"), "data", "og_specs.json"))
    ap.add_argument("--out", default="/tmp/site/assets/og")
    ap.add_argument("--svg-dir", default=None,
                    help="SVG原本の出力先（既定: <specsと同じdir>/og_svg）")
    ap.add_argument("--date", default=None)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--wire", default=None, metavar="SITE_DIR",
                    help="HTMLのog:image等を ?v=<生成日> に合わせる（描き直した後に実行）")
    ap.add_argument("--backfill", default=None, metavar="SITE_DIR",
                    help="既存カードの burned/png_md5 をSVG・PNGの実物から台帳へ埋める")
    ap.add_argument("pages", nargs="*")
    args = ap.parse_args(argv)

    if args.wire:
        for line in wire_site(args.wire, args.specs, only=args.pages or None):
            print("wire: " + line)
        return 0

    if args.backfill:
        svg_dir = args.svg_dir or os.path.join(
            os.path.dirname(os.path.abspath(args.specs)), "og_svg")
        for line in backfill(args.specs, args.backfill, svg_dir, dry=args.dry):
            print(line)
        return 0

    data = load_specs(args.specs)
    targets = args.pages or sorted(data.get("pages", {}))
    if not targets:
        print("no pages")
        return 1
    refused = 0
    for p in targets:
        try:
            r = render_page(args.specs, p, args.out, today=args.date, dry=args.dry,
                            svg_dir=args.svg_dir)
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
