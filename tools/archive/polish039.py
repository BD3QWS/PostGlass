"""PostGlass 0.9.39 comprehensive SVG & template rebuild script:
1. Redraw hd-026 (邮 1106 甲 11183 三格版) and create hd-321 (邮 1106 甲 11185 四格版):
   - ZERO corner optical squares on front or back (verified vs zh.postal.wiki scans).
   - True physical split ratio 72.5% left (145 mm) : 27.5% narrow right receipt (55 mm).
   - Left leaf independent handwritten/form slots (姓名/电话/邮编/单位名称/详细地址).
   - NO machine-printed weight/fee summary at bottom of left leaf.
   - Distinct 11183 vs 11185 backs (exact clauses, limits, phone numbers, zero URLs).
2. Redraw hd-248 (邮 2102 绿墨), hd-317 (邮 2102 老版黑墨, no logo), and hd-251 (邮 2102T 绿墨 + back):
   - Full-width symmetric 57 mm front layout (x = 6.5 .. 63.5 mm on 70 x 110 mm paper).
   - Upright Times New Roman French text justified flush to x = 63.5 mm (`pour`, `du`).
   - Full-width symmetric 54 mm back layout (x = 8.0 .. 62.0 mm) justified flush to 3 lines.
   - Sync regular + counter fill_layer coordinates to 0.05 mm precision.
"""
from pathlib import Path
import base64
import json
import re
import jsonschema
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
ATLAS = REPO / "atlas"
SCHEMA = jsonschema.Draft202012Validator(
    json.loads((REPO / "templates" / "cpform.schema.json").read_bytes())
)

FONT_FILES = {
    "simsun": r"C:\Windows\Fonts\simsun.ttc",
    "simhei": r"C:\Windows\Fonts\simhei.ttf",
    "times": r"C:\Windows\Fonts\times.ttf",
    "timesbd": r"C:\Windows\Fonts\timesbd.ttf",
}
_FONTS = {}


def get_font(key: str):
    if key not in _FONTS:
        f = TTFont(FONT_FILES[key], fontNumber=0)
        _FONTS[key] = (f, f.getBestCmap(), f.getGlyphSet(), f["hmtx"], float(f["head"].unitsPerEm))
    return _FONTS[key]


def is_cjk(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x2E80 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0x3000 <= cp <= 0x303F
        or 0xFF00 <= cp <= 0xFFEF
        or ch in "★☆“”—·…"
    )


def glyph_advance_mm(ch: str, font_key: str, size_mm: float) -> float:
    f, cmap, glyf, hmtx, upm = get_font(font_key)
    cp = ord(ch)
    if cp not in cmap:
        # fallback to simsun or times
        alt = "times" if font_key == "simsun" else "simsun"
        _, cmap2, _, hmtx2, upm2 = get_font(alt)
        if cp in cmap2:
            return hmtx2[cmap2[cp]][0] * (size_mm / upm2)
        return size_mm * 0.5
    return hmtx[cmap[cp]][0] * (size_mm / upm)


def resolve_font(ch: str, cjk_key: str, latin_key: str) -> str:
    if is_cjk(ch):
        _, cmap, _, _, _ = get_font(cjk_key)
        return cjk_key if ord(ch) in cmap else "simsun"
    _, cmap, _, _, _ = get_font(latin_key)
    if ord(ch) in cmap:
        return latin_key
    _, cmap2, _, _, _ = get_font(cjk_key)
    return cjk_key if ord(ch) in cmap2 else "times"


def text_width_mm(text: str, size_mm: float, cjk_key="simsun", latin_key="times", tracking=0.0) -> float:
    if not text:
        return 0.0
    total = 0.0
    for i, ch in enumerate(text):
        fk = resolve_font(ch, cjk_key, latin_key)
        total += glyph_advance_mm(ch, fk, size_mm)
        if i + 1 < len(text):
            total += tracking
    return total


def outline_mixed(
    text: str,
    size_mm: float,
    x_mm: float,
    baseline_y_mm: float,
    fill: str = "#111111",
    cjk_key: str = "simsun",
    latin_key: str = "times",
    align: str = "left",
    target_w_mm: float | None = None,
    tracking: float = 0.0,
) -> str:
    """Render mixed CJK+Latin text as a single SVG <path> element.
    align: 'left', 'center', 'right', 'justify' (distributes extra width across spaces),
           'spread' (distributes extra width across all character gaps).
    """
    if not text:
        return ""
    chars = list(text)
    fonts = [resolve_font(ch, cjk_key, latin_key) for ch in chars]
    advs = [glyph_advance_mm(ch, fk, size_mm) for ch, fk in zip(chars, fonts)]
    nat_w = sum(advs) + tracking * max(0, len(chars) - 1)
    extra_per_space = 0.0
    extra_per_gap = tracking
    x_cur = x_mm

    if target_w_mm is not None:
        diff = target_w_mm - nat_w
        if align == "justify":
            spaces = sum(1 for ch in chars if ch == " ")
            if spaces > 0 and diff > -1.5:
                extra_per_space = diff / spaces
            elif len(chars) > 1 and diff < 0:
                extra_per_gap = tracking + diff / (len(chars) - 1)
        elif align == "spread" and len(chars) > 1:
            extra_per_gap = tracking + diff / (len(chars) - 1)
        elif align == "center":
            x_cur = x_mm + diff * 0.5
        elif align == "right":
            x_cur = x_mm + diff
    else:
        if align == "center":
            x_cur = x_mm - nat_w * 0.5
        elif align == "right":
            x_cur = x_mm - nat_w

    parts = []
    for i, (ch, fk, adv) in enumerate(zip(chars, fonts, advs)):
        if ch != " ":
            _, cmap, glyf, _, upm = get_font(fk)
            cp = ord(ch)
            if cp in cmap:
                sc = size_mm / upm
                pen = SVGPathPen(glyf)
                tpen = TransformPen(pen, (sc, 0, 0, -sc, x_cur, baseline_y_mm))
                glyf[cmap[cp]].draw(tpen)
                cmd = pen.getCommands()
                if cmd:
                    parts.append(cmd)
        x_cur += adv
        if ch == " ":
            x_cur += extra_per_space
        if i + 1 < len(chars):
            x_cur += extra_per_gap
    if not parts:
        return ""
    return f'<path d="{" ".join(parts)}" fill="{fill}" stroke="none"/>'


def wrap_mixed(text: str, size_mm: float, max_w_mm: float, cjk_key="simsun", latin_key="times") -> list[str]:
    """Wrap CJK/Latin mixed paragraph respecting word boundaries for Latin words."""
    lines = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        cur_w = 0.0
        # tokenize into Latin words (with trailing space) or single CJK/punct chars
        tokens = re.findall(r"[A-Za-z0-9À-ÿ'’-]+[.,;:!?)]*\s*|\s+|.", para)
        for tok in tokens:
            # break oversized token char-by-char
            tw = text_width_mm(tok, size_mm, cjk_key, latin_key)
            if cur and cur_w + tw > max_w_mm:
                lines.append(cur.rstrip())
                tok_s = tok.lstrip()
                cur = tok_s
                cur_w = text_width_mm(cur, size_mm, cjk_key, latin_key)
            else:
                cur += tok
                cur_w += tw
        if cur:
            lines.append(cur.rstrip())
    return lines


def outline_paragraph(
    text: str,
    size_mm: float,
    x_mm: float,
    y_first_baseline: float,
    line_h_mm: float,
    max_w_mm: float,
    fill: str = "#111111",
    cjk_key: str = "simsun",
    latin_key: str = "times",
    justify_latin: bool = False,
    hanging_indent_mm: float = 0.0,
) -> tuple[str, float]:
    lines = wrap_mixed(text, size_mm, max_w_mm, cjk_key, latin_key)
    out = []
    y = y_first_baseline
    for idx, ln in enumerate(lines):
        ix = x_mm + (hanging_indent_mm if idx > 0 else 0.0)
        iw = max_w_mm - (hanging_indent_mm if idx > 0 else 0.0)
        is_last = idx == len(lines) - 1
        if justify_latin and not is_last and " " in ln:
            out.append(outline_mixed(ln, size_mm, ix, y, fill, cjk_key, latin_key, "justify", iw))
        else:
            out.append(outline_mixed(ln, size_mm, ix, y, fill, cjk_key, latin_key, "left"))
        y += line_h_mm
    return "".join(out), y


def svg_wrap(w_mm: float, h_mm: float, body: str) -> str:
    tw = int(w_mm) if abs(w_mm - round(w_mm)) < 1e-6 else w_mm
    th = int(h_mm) if abs(h_mm - round(h_mm)) < 1e-6 else h_mm
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}mm" height="{th}mm" '
        f'viewBox="0 0 {tw} {th}">{body}</svg>'
    )


def encode_svg(svg: str) -> dict:
    return {"format": "svg", "content": base64.b64encode(svg.encode("utf8")).decode("ascii")}


def rect_svg(x, y, w, h, stroke="#111111", sw=0.25, fill="none", dash=None) -> str:
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{ds}/>'


def line_svg(x1, y1, x2, y2, stroke="#111111", sw=0.22, dash=None) -> str:
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="{stroke}" stroke-width="{sw}"{ds}/>'


def save_cpform(num: int, doc: dict) -> None:
    SCHEMA.validate(doc)
    (ATLAS / f"{num:03}.cpform").write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf8"
    )
    print(f"OK hd-{num:03} validated & saved ({doc['name']})")


def extract_official_logo_path() -> str:
    d248 = json.loads((ATLAS / "248.cpform").read_bytes())
    svg = base64.b64decode(d248["blank_layer"]["content"]).decode("utf8")
    paths = re.findall(r'<path[^>]+>', svg)
    m = re.search(r'd="([^"]+)"', paths[1])
    assert m, "official logo path not found"
    return m.group(1)


OFFICIAL_LOGO_D = extract_official_logo_path()


def logo_svg(x_mm: float, y_mm: float, w_mm: float, fill: str = "#2aa86b") -> str:
    # Original logo raw bbox: x=[257.82..270.66] (w=12.84), y=[170.07..181.84] (h=11.77)
    sc = w_mm / 12.84
    tx = x_mm - 257.82 * sc
    ty = y_mm - 170.07 * sc
    return f'<g transform="translate({tx:.4f} {ty:.4f}) scale({sc:.5f})"><path d="{OFFICIAL_LOGO_D}" fill="{fill}" stroke="none"/></g>'


def build_1106a_front(is_11185: bool) -> tuple[str, list[dict]]:
    """Build front SVG & regular/left fill_layer for 邮 1106 甲 (NO corner squares, 145:55 split)."""
    parts = [f'<rect x="0" y="0" width="200" height="140" fill="#ffffff" stroke="none"/>']
    # Top-left form number & title
    parts.append(outline_mixed("邮 1106 甲", 2.9, 6.0, 8.2, "#111111", "simsun", "times"))
    parts.append(outline_mixed("邮件交寄单", 6.2, 53.5, 14.8, "#111111", "simhei", "timesbd", "center"))

    # Business category row (3-box 11183 vs 4-box 11185)
    parts.append(outline_mixed("业务种类：", 2.85, 6.5, 22.0, "#111111", "simsun", "times"))
    cb_size = 3.0
    cb_y = 19.35
    fill_checks = []
    if is_11185:
        cats = [
            ("service_parcel", "普通包裹", 21.8),
            ("service_ems", "特快专递", 39.2),
            ("service_standard_express", "标准快递", 56.6),
            ("service_express_parcel", "快递包裹", 74.0),
        ]
    else:
        cats = [
            ("service_express_parcel", "快递包裹", 23.0),
            ("service_parcel", "普通包裹", 44.5),
            ("service_ems", "标准特快", 66.0),
        ]
    for field, label, cx in cats:
        parts.append(rect_svg(cx, cb_y, cb_size, cb_size, "#111111", 0.24))
        parts.append(outline_mixed(label, 2.75, cx + cb_size + 1.0, 22.0, "#111111", "simsun", "times"))
        fill_checks.append({"type": "check", "field": field, "box": [round(cx + 0.15, 2), round(cb_y + 0.15, 2), round(cb_size - 0.3, 2), round(cb_size - 0.3, 2)]})

    # Main table (left leaf: x = 6.0 .. 140.5, y = 25.0 .. 134.0)
    parts.append(rect_svg(6.0, 25.0, 134.5, 109.0, "#111111", 0.38))
    parts.append(line_svg(13.0, 25.0, 13.0, 134.0, "#111111", 0.24))
    parts.append(line_svg(101.0, 25.0, 101.0, 134.0, "#111111", 0.28))
    parts.append(line_svg(6.0, 79.5, 140.5, 79.5, "#111111", 0.30))

    # Left vertical labels: 收件人 / 寄件人
    for chars, y0 in [("收件人", 39.5), ("寄件人", 94.0)]:
        for idx, ch in enumerate(chars):
            parts.append(outline_mixed(ch, 3.6, 9.5, y0 + idx * 11.2, "#111111", "simsun", "times", "center"))

    # Horizontal dashed dividers inside recipient & sender blocks
    for base_y in (25.0, 79.5):
        parts.append(line_svg(13.0, base_y + 15.0, 101.0, base_y + 15.0, "#333333", 0.20, "1.1 0.9"))
        parts.append(line_svg(13.0, base_y + 30.0, 101.0, base_y + 30.0, "#333333", 0.20, "1.1 0.9"))
        # Labels (姓名 / 电话 / 邮编)
        parts.append(outline_mixed("姓名：", 2.65, 14.5, base_y + 8.6, "#111111", "simsun", "times"))
        parts.append(outline_mixed("电话：", 2.65, 45.8, base_y + 8.6, "#111111", "simsun", "times"))
        parts.append(outline_mixed("邮编：", 2.65, 78.0, base_y + 8.6, "#111111", "simsun", "times"))
        parts.append(outline_mixed("单位名称：", 2.65, 14.5, base_y + 23.6, "#111111", "simsun", "times"))
        parts.append(outline_mixed("详细地址：", 2.65, 14.5, base_y + 38.6, "#111111", "simsun", "times"))

    # Right column inside left leaf (x = 101.0 .. 140.5, width = 39.5 mm)
    parts.append(line_svg(101.0, 56.0, 140.5, 56.0, "#111111", 0.24))
    parts.append(line_svg(101.0, 98.0, 140.5, 98.0, "#111111", 0.24))
    # Box 1: 寄件人声明
    decl, dy = outline_paragraph(
        "寄件人声明：同意并遵守背面的“使用须知”。如包裹无法投递，请选择：",
        2.15, 102.5, 29.0, 3.35, 36.8, "#111111", "simsun", "times"
    )
    parts.append(decl)
    parts.append(rect_svg(102.5, 37.8, 2.5, 2.5, "#111111", 0.22))
    parts.append(outline_mixed("退回寄件人", 2.05, 105.5, 39.95, "#111111", "simsun", "times"))
    parts.append(rect_svg(120.5, 37.8, 2.5, 2.5, "#111111", 0.22))
    parts.append(outline_mixed("抛弃处理", 2.05, 123.5, 39.95, "#111111", "simsun", "times"))
    decl2, _ = outline_paragraph(
        "并请您确认打印的名址信息无误。",
        2.1, 102.5, 44.0, 3.2, 36.8, "#111111", "simsun", "times"
    )
    parts.append(decl2)
    parts.append(outline_mixed("签字：", 2.5, 102.5, 53.0, "#111111", "simsun", "times"))
    fill_checks.append({"type": "check", "field": "return_to_sender", "box": [102.65, 37.95, 2.2, 2.2]})
    fill_checks.append({"type": "check", "field": "abandon_item", "box": [120.65, 37.95, 2.2, 2.2]})

    # Box 2: 内件品名及数量
    parts.append(outline_mixed("内件品名及数量", 2.85, 120.75, 61.5, "#111111", "simhei", "timesbd", "center"))

    # Box 3: 是否保价
    parts.append(outline_mixed("是否保价", 2.5, 102.5, 85.2, "#111111", "simsun", "times"))
    parts.append(rect_svg(116.8, 83.0, 2.5, 2.5, "#111111", 0.22))
    parts.append(outline_mixed("是", 2.4, 119.8, 85.2, "#111111", "simsun", "times"))
    parts.append(rect_svg(127.0, 83.0, 2.5, 2.5, "#111111", 0.22))
    parts.append(outline_mixed("否", 2.4, 130.0, 85.2, "#111111", "simsun", "times"))
    parts.append(outline_mixed("保价金额：", 2.5, 102.5, 94.0, "#111111", "simsun", "times"))
    parts.append(outline_mixed("元", 2.5, 135.2, 94.0, "#111111", "simsun", "times"))
    fill_checks.append({"type": "check", "field": "insured_yes", "box": [116.95, 83.15, 2.2, 2.2]})
    fill_checks.append({"type": "check", "field": "insured_no", "box": [127.15, 83.15, 2.2, 2.2]})

    # Perforation line with scissors EXACTLY at x = 145.0 mm (72.5% : 27.5% split!)
    parts.append(
        '<g stroke="#222222" stroke-width="0.28" fill="none">'
        '<circle cx="144.15" cy="3.6" r="0.72"/>'
        '<circle cx="145.85" cy="3.6" r="0.72"/>'
        '<line x1="144.5" y1="4.2" x2="145.95" y2="6.9"/>'
        '<line x1="145.5" y1="4.2" x2="144.05" y2="6.9"/>'
        '</g>'
    )
    parts.append(line_svg(145.0, 7.6, 145.0, 138.0, "#333333", 0.28, "1.6 1.3"))

    # Narrow RIGHT receipt leaf (x = 145.0 .. 200.0 mm, width = 55.0 mm = 27.5%)
    parts.append(outline_mixed("邮件交寄单(收据)", 4.3, 172.5, 13.5, "#111111", "simhei", "timesbd", "center"))

    # Independent left-leaf handwritten/form slots (NO concatenated strings, NO bottom fee line!)
    left_fields = [
        {"type": "field", "field": "recipient", "box": [23.5, 29.5, 21.5, 6.0], "size": 2.75, "font": "SimSun"},
        {"type": "field", "field": "recipient_phone", "box": [55.0, 29.5, 22.0, 6.0], "size": 2.55, "font": "SimSun"},
        {"type": "field", "field": "recipient_postcode", "box": [87.0, 29.5, 13.0, 6.0], "size": 2.55, "font": "SimSun"},
        {"type": "field", "field": "recipient_company", "box": [29.5, 44.5, 70.0, 6.0], "size": 2.75, "font": "SimSun"},
        {"type": "field", "field": "recipient_address", "box": [29.5, 58.5, 70.0, 18.0], "size": 2.65, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "field", "field": "sender", "box": [23.5, 84.0, 21.5, 6.0], "size": 2.75, "font": "SimSun"},
        {"type": "field", "field": "sender_phone", "box": [55.0, 84.0, 22.0, 6.0], "size": 2.55, "font": "SimSun"},
        {"type": "field", "field": "sender_postcode", "box": [87.0, 84.0, 13.0, 6.0], "size": 2.55, "font": "SimSun"},
        {"type": "field", "field": "sender_company", "box": [29.5, 99.0, 70.0, 6.0], "size": 2.75, "font": "SimSun"},
        {"type": "field", "field": "sender_address", "box": [29.5, 113.0, 70.0, 18.0], "size": 2.65, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "field", "field": "sender_signature", "box": [111.5, 48.0, 27.5, 6.5], "size": 2.8, "font": "SimSun"},
        {"type": "field", "field": "contents", "box": [102.5, 63.5, 36.5, 14.0], "size": 2.65, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "field", "field": "insured_value", "box": [116.5, 89.8, 17.5, 5.5], "size": 2.65, "font": "SimSun"},
    ] + fill_checks
    return svg_wrap(200, 140, "".join(parts)), left_fields


def build_1106a_back(is_11185: bool) -> tuple[str, list[dict]]:
    """Build back SVG for 邮 1106 甲 (NO corner squares! Left panel aligns with 55mm receipt back!)."""
    parts = [f'<rect x="0" y="0" width="200" height="140" fill="#ffffff" stroke="none"/>']
    # Left panel: x = 5.0 .. 51.0 mm (right-leaf back), micro postmark QR box placeholder at [15, 9, 24, 24]
    parts.append(outline_mixed("中国邮政微邮局", 3.5, 27.0, 38.2, "#111111", "simhei", "timesbd", "center"))
    intro, y = outline_paragraph(
        "关注中国邮政微邮局公众号快速便捷进行网点查询、业务办理、邮件查询和交费等自助服务，支持优惠资讯等特色服务。",
        2.1, 6.5, 43.2, 3.1, 41.5, "#111111", "simhei", "times"
    )
    parts.append(intro)
    y += 2.2
    if is_11185:
        for bullet in [
            "★ 普通包裹最高保价限额为10万元",
            "★ 快递包裹最高保价限额为3万元",
            "★ 标准快递最高保价限额为5万元",
            "★ 即日专递、特快专递最高保价限额为50万元",
        ]:
            b_svg, y = outline_paragraph(bullet, 2.0, 6.5, y, 2.95, 41.5, "#111111", "simhei", "times", hanging_indent_mm=2.5)
            parts.append(b_svg)
            y += 0.5
        y += 1.0
        rem, y = outline_paragraph(
            "★★ 特别提醒:未保价包裹丢失、损毁或者内件短少时，按实际损失赔偿，但普通包裹最高赔偿额不超过所收取资费、挂号费、回执费（如发生）的三倍。即日专递、特快专递、标准快递及快递包裹最高赔偿金额不超过所付邮费的六倍，同时退还已收取的所收资费。",
            1.88, 6.5, y, 2.75, 41.5, "#111111", "simsun", "times"
        )
        parts.append(rem)
        parts.append(outline_mixed("邮件查询电话11185", 2.9, 27.2, 126.5, "#111111", "simhei", "timesbd", "center"))
    else:
        for bullet in [
            "普通包裹最高保价限额为10万元",
            "快递包裹最高保价限额为2万元",
        ]:
            b_svg, y = outline_paragraph(bullet, 2.1, 6.5, y, 3.15, 41.5, "#111111", "simhei", "times")
            parts.append(b_svg)
            y += 0.6
        y += 1.2
        rem, y = outline_paragraph(
            "未保价包裹丢失、损毁或者内件短少时，按实际损失赔偿，但最高赔偿额不超过所收取资费、挂号费、回执费（如发生）的三倍。",
            2.0, 6.5, y, 3.0, 41.5, "#111111", "simsun", "times"
        )
        parts.append(rem)
        parts.append(outline_mixed("普通包裹查询电话11183", 2.65, 27.2, 118.5, "#111111", "simhei", "timesbd", "center"))
        parts.append(outline_mixed("快递包裹查询电话11183", 2.65, 27.2, 125.0, "#111111", "simhei", "timesbd", "center"))

    # Light subtle divider at x = 55.0 mm (back side of scissors line!)
    parts.append(line_svg(55.0, 6.0, 55.0, 134.0, "#cccccc", 0.16, "1.2 1.2"))

    # Right panel: 使用须知 (x = 59.0 .. 193.0 mm, two balanced columns)
    parts.append(outline_mixed("使 用 须 知", 4.1, 126.0, 12.2, "#111111", "simhei", "timesbd", "center"))
    col1_x, col2_x, col_w = 59.0, 128.0, 65.0
    col1_items = [
        ("一、寄件人交寄包裹时，须与收寄人员当面验视内件并同时封装。", 0.0),
        ("二、各类包裹禁止寄递下列性质的物品：", 0.0),
        ("1. 各种武器、弹药。如枪支、子弹、炮弹、手榴弹、地雷、炸弹等。", 3.2),
        ("2. 各类易爆炸性物品。如雷管、炸药、火药、鞭炮等。", 3.2),
        ("3. 各类易燃烧性物品，包括液体、气体和固体。如汽油、煤油、桐油、酒精、生漆、柴油、气雾剂、气体打火机、瓦斯气瓶、磷、硫磺、火柴等。", 3.2),
        ("4. 各类易腐蚀性物品。如火硫酸、盐酸、硝酸、有机溶剂、农药、双氧水、危险化学品等。", 3.2),
        ("5. 各类放射性元素及容器。如铀、钴、镭、钚等。", 3.2),
        ("6. 各类烈性毒药。如铊、氰化物、砒霜等。", 3.2),
        ("7. 各类麻醉药物。如鸦片（包括罂粟壳、花、苞、叶）、吗啡、可卡因、海洛因、大麻、冰毒、麻黄素及其它制品等。", 3.2),
        ("8. 各类生化制品和传染性物品。如炭疽、危险性病菌、医药用废弃物等。", 3.2),
        ("9. 各种危害国家安全和社会政治稳定以及淫秽的出版物、宣传品、印刷品等。", 3.2),
        ("10. 各种妨害公共卫生的物品。如尸骨、动物器官、肢体、未经硝制的兽皮、未经药制的兽骨等。", 3.2),
        ("11. 国家法律、法规、行政规章明令禁止流通、寄递或进出境的物品，如国家秘密文件和资料、国家货币及伪造的货币和有价证券、仿真武器、管制刀具、珍贵文物、濒危野生动物及其制品等。", 3.2),
        ("12. 包装不妥，可能危害人身安全、污染或者损毁其他寄递件、设备的物品等。", 3.2),
        ("13. 各寄达国（地区）禁止寄递进口的物品等。", 3.2),
    ]
    if is_11185:
        col1_items.append(("14. 其他禁止寄递的物品。", 3.2))
        col2_items = [
            ("三、国家限量寄递物品，按国务院主管部门制定的有关规定执行。", 0.0),
            ("四、寄件人虚报、错报包裹内件名称、违章夹寄禁寄物品，造成危害人身安全、污染、损毁其它邮件、设备等情形的，由寄件人承担法律责任和各项损失的赔偿责任。", 0.0),
            ("五、寄件人认为内件为重要物品的请办理保价业务，交寄保价包裹时，应根据实际价值填写报价金额。普通包裹最高限额10万元，保价费按保价金额的1%收取，最低收取1元；国内特快专递、即日专递最高限额50万元，标准快递最高限额5万元，快递包裹最高限额3万元。寄件人按交寄文件、物品的声明价值保价并收取保价费用，保价费用按照声明价值的一定比例收取，具体收取比例以中国邮政速递物流官方渠道公示为准。", 0.0),
            ("六、保价包裹丢失或全部损毁时，按保价金额赔偿；发生部分损毁或内件短少时，按保价金额与邮件全部价值的比例对邮件的实际损失予以赔偿。对保价包裹赔偿时，保价费不退还。", 0.0),
            ("七、若收件人地址有误或收件人拒收，致使包裹无法邮递，退回时寄件人承担由此产生的费用。", 0.0),
            ("八、寄件人自交寄之日起一年内可持本收据到邮政营业网点查询。邮政企业应当自用户查询之日起三十日内（边远地区约六十日内）将查询结果告知用户。查复期满未查到邮件的，邮政企业应当按照《中华人民共和国邮政法》的规定予以赔偿。", 0.0),
            ("九、因不可抗力原因导致用户不能正常接收短信的，邮局不承担相关责任。", 0.0),
            ("十、本单据仅限本省、自治区、直辖市内使用。", 0.0),
            ("十一、未尽事宜按照《中华人民共和国邮政法》及有关法律、规章处理。", 0.0),
        ]
    else:
        col2_items = [
            ("14. 其他禁止寄递的物品。", 3.2),
            ("三、国家限量寄递物品，按国务院主管部门制定的有关规定执行。", 0.0),
            ("四、寄件人虚报、错报包裹内件名称、违章夹寄禁寄物品，造成危害人身安全、污染、损毁其它邮件、设备等情形的，由寄件人承担法律责任和各项损失的赔偿责任。", 0.0),
            ("五、寄件人认为内件为重要物品的请办理保价业务，交寄保价包裹时，应根据实际价值填写报价金额，普通包裹最高限额为10万元，快递包裹最高限额为2万元。保价费按保价金额的1%收取，最低收取1元。", 0.0),
            ("六、保价包裹丢失或全部损毁时，按保价金额赔偿；发生部分损毁或内件短少时，按保价金额与邮件全部价值的比例对邮件的实际损失予以赔偿。对保价包裹赔偿时，保价费不退还。", 0.0),
            ("七、未保价包裹丢失、损毁或者内件短少时，按实际损失赔偿，但最高赔偿额不超过所收取资费、挂号费、回执费（如发生）的三倍。", 0.0),
            ("八、若收件人地址有误或收件人拒收，致使包裹无法邮递，退回时寄件人承担由此产生的费用。", 0.0),
            ("九、寄件人自交寄之日起一年内可持本收据到邮政营业网点查询。邮政企业应当自用户查询之日起三十日内（边远地区约六十日内）将查询结果告知用户。查复期满未查到邮件的，邮政企业应当按照《中华人民共和国邮政法》的规定予以赔偿。", 0.0),
            ("十、因不可抗力原因导致用户不能正常接收短信的，邮局不承担相关责任。", 0.0),
            ("十一、本单据仅限本省、自治区、直辖市内使用。", 0.0),
            ("十二、未尽事宜按照《中华人民共和国邮政法》及有关法律、规章处理。", 0.0),
        ]

    y1 = 18.2
    for txt, indent in col1_items:
        s, y1 = outline_paragraph(txt, 1.92, col1_x + indent, y1, 2.72, col_w - indent, "#111111", "simsun", "times")
        parts.append(s)
        y1 += 0.48
    y2 = 18.2
    for txt, indent in col2_items:
        s, y2 = outline_paragraph(txt, 1.92, col2_x + indent, y2, 2.72, col_w - indent, "#111111", "simsun", "times")
        parts.append(s)
        y2 += 0.48

    back_fill = [{"type": "qr", "field": "service_qr", "box": [15.0, 9.0, 24.0, 24.0]}]
    return svg_wrap(200, 140, "".join(parts)), back_fill


def build_1106a_doc(num: int, is_11185: bool) -> None:
    base = json.loads((ATLAS / "026.cpform").read_bytes())
    front_svg, left_fill = build_1106a_front(is_11185)
    back_svg, back_fill = build_1106a_back(is_11185)

    fields = {
        "recipient": "收件人姓名",
        "recipient_phone": "收件人电话",
        "recipient_postcode": "收件人邮编",
        "recipient_company": "收件人单位名称",
        "recipient_address": "收件人详细地址",
        "sender": "寄件人姓名",
        "sender_phone": "寄件人电话",
        "sender_postcode": "寄件人邮编",
        "sender_company": "寄件人单位名称",
        "sender_address": "寄件人详细地址",
        "service_express_parcel": "快递包裹",
        "service_parcel": "普通包裹",
        "service_ems": "特快专递/标准特快",
        "return_to_sender": "退回寄件人",
        "abandon_item": "抛弃处理",
        "insured_yes": "保价",
        "insured_no": "不保价",
        "insured_value": "保价金额（元）",
        "sender_signature": "寄件人签字",
        "contents": "内件品名及数量",
        "service_qr": "微邮局二维码",
    }
    if is_11185:
        fields["service_standard_express"] = "标准快递"

    c_fields = dict(fields)
    c_fields.update({
        "insured_fee": "保价费（元，不保价留空）",
        "receipt_code": "邮件号码",
        "counter_service": "业务种类（如外埠普通包裹）",
        "volume": "计泡重量（克）",
        "receipt_weight": "计重重量（克）",
        "fee": "资费（元）",
        "receipt_fee": "总资费（元）",
        "payment": "付款后缀（如自贴票）",
        "accepting_clerk": "收寄人",
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    })
    # Right-leaf narrow receipt fields are drawn sequentially by renderParcelReceipt()
    c_layer = list(left_fill)
    y = 18.0
    for key in [
        "receipt_code", "counter_service", "fee", "insured_fee",
        "volume", "receipt_weight", "receipt_fee", "payment",
        "accepting_clerk", "district", "branch", "serial_no", "counter_date",
    ]:
        c_layer.append({
            "type": "field", "field": key, "box": [148.0, round(y, 1), 49.0, 3.0],
            "size": 2.4, "font": "SimSun", "stamp_param": True,
        })
        y += 3.5

    doc = dict(base)
    doc["id"] = f"hd-{num:03}"
    if is_11185:
        doc["name"] = "邮 1106 甲 邮件交寄单（11185 四格版）"
        doc["catalog"] = {
            "group": "domestic",
            "number_prefixes": ["邮 1106"],
            "variant_set": "you-1106-a",
            "variant": "11185 四格版",
            "variant_order": 1,
        }
        doc["provenance"] = {
            "status": "user-original",
            "sources": ["zh.postal.wiki File:邮1106甲邮件交寄单.jpg (4647×3208) 及背面 (4704×3274)"],
            "note": "依据实物全分辨率扫描重绘：无四角方框，72.5%:27.5% 左宽右窄比例（145:55mm），四格业务种类，背面 11185 与 11 条使用须知。",
        }
    else:
        doc["name"] = "邮 1106 甲 普通包裹、快递包裹、标准特快邮件交寄单（11183 三格版）"
        doc["catalog"] = {
            "group": "domestic",
            "number_prefixes": ["邮 1106"],
            "variant_set": "you-1106-a",
            "variant": "11183 三格版",
            "variant_order": 0,
        }
        doc["provenance"] = {
            "status": "official-original",
            "sources": [
                "《国内邮件处理规则（试行）2021年7月版》附录二十三 p232",
                "zh.postal.wiki File:邮1106甲邮件交寄单(三格版).jpg (3199×2261) 及背面",
            ],
            "note": "依据实物全分辨率扫描重绘：无四角方框，72.5%:27.5% 左宽右窄比例（145:55mm），三格业务种类，背面 11183 与 12 条使用须知。",
        }

    doc["paper"] = {"width": 200.0, "height": 140.0}
    doc["recommended_paper_size_mm"] = {"width": 200.0, "height": 140.0}
    doc["fields"] = fields
    doc["fill_layer"] = left_fill
    doc["blank_layer"] = encode_svg(front_svg)
    doc["back"] = {
        "blank_layer": encode_svg(back_svg),
        "fill_layer": back_fill,
    }
    doc["counter"] = {"fields": c_fields, "fill_layer": c_layer}
    doc["machine_active"] = False
    save_cpform(num, doc)


def build_2102_front(code_text: str, subtitle: str, ink: str, with_logo: bool, suffix: str) -> tuple[str, list[dict]]:
    """Build full-width symmetric 57mm front layout (x = 6.5 .. 63.5 mm) on 70 x 110 mm paper."""
    L, R = 6.5, 63.5
    W = R - L  # 57.0 mm
    parts = [f'<rect x="0" y="0" width="70" height="110" fill="#ffffff" stroke="none"/>']
    if with_logo:
        parts.append(logo_svg(8.0, 7.6, 9.8, ink))
    parts.append(outline_mixed(code_text, 2.95, R, 11.4, ink, "simsun", "times", "right"))

    # Centered title stack
    parts.append(outline_mixed("中国邮政", 3.6, 35.0, 17.5, ink, "simsun", "times", "center"))
    parts.append(outline_mixed("LA POSTE CHINOISE", 3.65, 35.0, 22.3, ink, "simsun", "timesbd", "center", tracking=0.08))
    parts.append(outline_mixed(subtitle, 3.05, 35.0, 26.8, ink, "simsun", "times", "center"))

    # Récépissé
    parts.append(outline_mixed("Récépissé de dépôt d’un envoi", 2.9, L, 30.8, ink, "simsun", "timesbd", "left"))

    # □ 挂号 Recommandé / □ 保价(or 保件) Avec valeur déclarée
    cb = 2.9
    parts.append(rect_svg(L, 32.0, cb, cb, ink, 0.24))
    parts.append(outline_mixed("挂号", 2.9, L + cb + 0.9, 34.5, ink, "simsun", "times"))
    parts.append(outline_mixed("Recommandé", 2.85, L + cb + 10.5, 34.5, ink, "simsun", "timesbd"))

    ins_label = "保件" if suffix == "251" else "保价"
    parts.append(rect_svg(L, 36.2, cb, cb, ink, 0.24))
    parts.append(outline_mixed(ins_label, 2.9, L + cb + 0.9, 38.7, ink, "simsun", "times"))
    parts.append(outline_mixed("Avec valeur déclarée", 2.85, L + cb + 10.5, 38.7, ink, "simsun", "timesbd"))

    # 函件号码（贴挂号条码标签下联）
    parts.append(outline_mixed("函件号码", 2.85, L, 44.3, ink, "simsun", "times"))
    parts.append(outline_mixed("（贴挂号条码标签下联）", 2.75, R, 44.3, ink, "simsun", "times", "right"))
    parts.append(outline_mixed("No.", 2.85, L, 48.6, ink, "simsun", "timesbd"))
    parts.append(line_svg(13.2, 48.9, R, 48.9, ink, 0.24))

    # 函件种类（挂号函件填） + full-width upright French!
    parts.append(outline_mixed("函件种类（挂号函件填）", 2.85, L, 53.6, ink, "simsun", "times"))
    parts.append(outline_mixed("Catégorie d’envoi (A n’utiliser que pour", 2.9, L, 57.3, ink, "simsun", "timesbd", "justify", W))
    parts.append(outline_mixed("les envois recommandés)", 2.85, L, 60.5, ink, "simsun", "timesbd", "left"))

    # Category checkboxes spread symmetrically across 57mm
    parts.append(rect_svg(6.5, 61.8, cb, cb, ink, 0.24))
    parts.append(outline_mixed("信函", 2.9, 10.2, 64.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Lettre", 2.75, 10.2, 67.6, ink, "simsun", "timesbd"))

    parts.append(rect_svg(24.0, 61.8, cb, cb, ink, 0.24))
    parts.append(outline_mixed("印刷品", 2.9, 27.7, 64.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Imprimé", 2.75, 27.7, 67.6, ink, "simsun", "timesbd"))

    parts.append(rect_svg(45.2, 61.8, cb, cb, ink, 0.24))
    parts.append(outline_mixed("小包", 2.9, 48.9, 64.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Petit paquet", 2.7, 48.9, 67.6, ink, "simsun", "timesbd"))

    parts.append(rect_svg(6.5, 69.0, cb, cb, ink, 0.24))
    parts.append(outline_mixed("盲人读物", 2.9, 10.2, 71.6, ink, "simsun", "times"))
    parts.append(outline_mixed("Cécogramme", 2.7, 10.2, 74.7, ink, "simsun", "timesbd"))

    parts.append(rect_svg(29.8, 69.0, cb, cb, ink, 0.24))
    parts.append(outline_mixed("印刷品专袋", 2.9, 33.5, 71.6, ink, "simsun", "times"))
    parts.append(outline_mixed("Sac M", 2.75, 33.5, 74.7, ink, "simsun", "timesbd"))

    # 保价金额 Valeur déclarée / 元 Yuan ___ / 特别提款权 DTS ___
    parts.append(outline_mixed("保价金额", 2.85, L, 79.3, ink, "simsun", "times"))
    parts.append(outline_mixed("Valeur déclarée", 2.8, 22.0, 79.3, ink, "simsun", "timesbd"))
    parts.append(outline_mixed("元", 2.75, L, 82.8, ink, "simsun", "times"))
    parts.append(outline_mixed("特别提款权", 2.75, 35.8, 82.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Yuan", 2.8, L, 86.2, ink, "simsun", "timesbd"))
    parts.append(line_svg(15.2, 86.5, 33.2, 86.5, ink, 0.24))
    parts.append(outline_mixed("DTS", 2.8, 35.8, 86.2, ink, "simsun", "timesbd"))
    parts.append(line_svg(44.2, 86.5, R, 86.5, ink, 0.24))

    # 特别标记 Mention Spéciale / □航空 Avion / □快递 Exprés
    parts.append(outline_mixed("特别标记", 2.85, L, 91.0, ink, "simsun", "times"))
    parts.append(outline_mixed("Mention Spéciale", 2.8, 22.0, 91.0, ink, "simsun", "timesbd"))
    parts.append(rect_svg(6.5, 92.2, cb, cb, ink, 0.24))
    parts.append(outline_mixed("航空", 2.85, 10.2, 94.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Avion", 2.75, 10.2, 97.6, ink, "simsun", "timesbd"))
    parts.append(rect_svg(28.0, 92.2, cb, cb, ink, 0.24))
    parts.append(outline_mixed("快递", 2.85, 31.7, 94.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Exprés", 2.75, 31.7, 97.6, ink, "simsun", "timesbd"))

    # 资费数额 Taxe percue ___
    parts.append(outline_mixed("资费数额", 2.85, L, 101.6, ink, "simsun", "times"))
    parts.append(outline_mixed("Taxe percue", 2.8, L, 104.8, ink, "simsun", "timesbd"))
    parts.append(line_svg(25.2, 105.1, R, 105.1, ink, 0.24))

    # Actually let's check real photo order: Taxe percue line is ABOVE 收寄人员签名!
    # We have 110mm height — let's shift lines 3-10 up by 7mm? Wait: bottom margin is 105.1 -> no room below!
    # Let's place 收寄人员签名 & bureau d'origine cleanly at y=97..106 by tightening top/middle spacing below!
    raise RuntimeError("unreachable - see corrected build_2102_front_v2 below")


def build_2102_front_v2(code_text: str, subtitle: str, ink: str, with_logo: bool, suffix: str) -> tuple[str, list[dict], list[dict]]:
    """Corrected vertical rhythm matching real 70x110mm 邮 2102 slip with full-width 57mm symmetric margin (x=6.5..63.5mm)."""
    L, R = 6.5, 63.5
    W = R - L  # 57.0 mm
    cb = 2.8
    parts = [f'<rect x="0" y="0" width="70" height="110" fill="#ffffff" stroke="none"/>']
    if with_logo:
        parts.append(logo_svg(8.2, 7.2, 9.6, ink))
    parts.append(outline_mixed(code_text, 2.85, R, 10.8, ink, "simsun", "times", "right"))

    # Centered title stack
    parts.append(outline_mixed("中国邮政", 3.4, 35.0, 15.8, ink, "simsun", "times", "center"))
    parts.append(outline_mixed("LA POSTE CHINOISE", 3.55, 35.0, 20.4, ink, "simsun", "timesbd", "center", tracking=0.06))
    parts.append(outline_mixed(subtitle, 2.95, 35.0, 24.5, ink, "simsun", "times", "center"))

    # Récépissé
    parts.append(outline_mixed("Récépissé de dépôt d’un envoi", 2.85, L, 28.2, ink, "simsun", "timesbd", "left"))

    # □挂号 Recommandé / □保价(or 保件) Avec valeur déclarée
    parts.append(rect_svg(L, 29.2, cb, cb, ink, 0.24))
    parts.append(outline_mixed("挂号", 2.8, L + cb + 0.8, 31.65, ink, "simsun", "times"))
    parts.append(outline_mixed("Recommandé", 2.75, L + cb + 10.2, 31.65, ink, "simsun", "timesbd"))

    ins_label = "保件" if suffix == "251" else "保价"
    parts.append(rect_svg(L, 33.1, cb, cb, ink, 0.24))
    parts.append(outline_mixed(ins_label, 2.8, L + cb + 0.8, 35.55, ink, "simsun", "times"))
    parts.append(outline_mixed("Avec valeur déclarée", 2.75, L + cb + 10.2, 35.55, ink, "simsun", "timesbd"))

    # 函件号码（贴挂号条码标签下联） + No. ______
    parts.append(outline_mixed("函件号码", 2.8, L, 40.4, ink, "simsun", "times"))
    parts.append(outline_mixed("（贴挂号条码标签下联）", 2.65, R, 40.4, ink, "simsun", "times", "right"))
    parts.append(outline_mixed("No.", 2.8, L, 44.3, ink, "simsun", "timesbd"))
    parts.append(line_svg(13.0, 44.6, R, 44.6, ink, 0.24))

    # 函件种类（挂号函件填） + full-width upright French!
    parts.append(outline_mixed("函件种类（挂号函件填）", 2.8, L, 48.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Catégorie d’envoi (A n’utiliser que pour", 2.8, L, 52.3, ink, "simsun", "timesbd", "justify", W))
    parts.append(outline_mixed("les envois recommandés)", 2.75, L, 55.2, ink, "simsun", "timesbd", "left"))

    # Category checkboxes spread symmetrically across 57mm
    parts.append(rect_svg(6.5, 56.5, cb, cb, ink, 0.24))
    parts.append(outline_mixed("信函", 2.8, 10.1, 59.0, ink, "simsun", "times"))
    parts.append(outline_mixed("Lettre", 2.65, 10.1, 61.9, ink, "simsun", "timesbd"))

    parts.append(rect_svg(24.0, 56.5, cb, cb, ink, 0.24))
    parts.append(outline_mixed("印刷品", 2.8, 27.6, 59.0, ink, "simsun", "times"))
    parts.append(outline_mixed("Imprimé", 2.65, 27.6, 61.9, ink, "simsun", "timesbd"))

    parts.append(rect_svg(44.2, 56.5, cb, cb, ink, 0.24))
    parts.append(outline_mixed("小包", 2.8, 47.8, 59.0, ink, "simsun", "times"))
    parts.append(outline_mixed("Petit paquet", 2.6, 47.8, 61.9, ink, "simsun", "timesbd"))

    parts.append(rect_svg(6.5, 63.3, cb, cb, ink, 0.24))
    parts.append(outline_mixed("盲人读物", 2.8, 10.1, 65.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Cécogramme", 2.6, 10.1, 68.7, ink, "simsun", "timesbd"))

    parts.append(rect_svg(29.8, 63.3, cb, cb, ink, 0.24))
    parts.append(outline_mixed("印刷品专袋", 2.8, 33.4, 65.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Sac M", 2.65, 33.4, 68.7, ink, "simsun", "timesbd"))

    # 保价金额 Valeur déclarée / 元 Yuan ___ / 特别提款权 DTS ___
    parts.append(outline_mixed("保价金额", 2.8, L, 73.1, ink, "simsun", "times"))
    parts.append(outline_mixed("Valeur déclarée", 2.75, 21.8, 73.1, ink, "simsun", "timesbd"))
    parts.append(outline_mixed("元", 2.65, L, 76.2, ink, "simsun", "times"))
    parts.append(outline_mixed("特别提款权", 2.65, 35.8, 76.2, ink, "simsun", "times"))
    parts.append(outline_mixed("Yuan", 2.75, L, 79.4, ink, "simsun", "timesbd"))
    parts.append(line_svg(15.2, 79.7, 33.2, 79.7, ink, 0.24))
    parts.append(outline_mixed("DTS", 2.75, 35.8, 79.4, ink, "simsun", "timesbd"))
    parts.append(line_svg(44.2, 79.7, R, 79.7, ink, 0.24))

    # 特别标记 Mention Spéciale / □航空 Avion / □快递 Exprés
    parts.append(outline_mixed("特别标记", 2.8, L, 83.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Mention Spéciale", 2.75, 21.8, 83.8, ink, "simsun", "timesbd"))
    parts.append(rect_svg(6.5, 84.9, cb, cb, ink, 0.24))
    parts.append(outline_mixed("航空", 2.75, 10.1, 87.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Avion", 2.65, 10.1, 90.0, ink, "simsun", "timesbd"))
    parts.append(rect_svg(28.0, 84.9, cb, cb, ink, 0.24))
    parts.append(outline_mixed("快递", 2.75, 31.6, 87.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Exprés", 2.65, 31.6, 90.0, ink, "simsun", "timesbd"))

    # 资费数额 Taxe percue ___
    parts.append(outline_mixed("资费数额", 2.8, L, 93.8, ink, "simsun", "times"))
    parts.append(outline_mixed("Taxe percue", 2.75, L, 96.7, ink, "simsun", "timesbd"))
    parts.append(line_svg(25.2, 97.0, R, 97.0, ink, 0.24))

    # 收寄人员签名和收寄局日戳 + FULL-WIDTH justified French `du` flush right!
    parts.append(outline_mixed("收寄人员签名和收寄局日戳", 2.8, L, 100.4, ink, "simsun", "times"))
    parts.append(outline_mixed("Signateur de l’agent et timbre à date du", 2.75, L, 103.5, ink, "simsun", "timesbd", "justify", W))
    parts.append(outline_mixed("bureau d’origine", 2.75, L, 106.4, ink, "simsun", "timesbd", "left"))

    # Regular fill_layer
    s = suffix
    reg_fill = [
        {"type": "field", "field": f"han_jian_hao_ma_{s}_001", "box": [13.5, 41.3, 49.5, 3.0], "size": 2.2, "align": "center"},
        {"type": "field", "field": f"bao_jia_jin_e_ren_min_bi_{s}_002", "box": [15.4, 76.2, 17.5, 3.2], "size": 2.2, "align": "center"},
        {"type": "field", "field": f"te_bie_ti_kuan_quan_{s}_003", "box": [44.4, 76.2, 18.8, 3.2], "size": 2.2, "align": "center"},
        {"type": "field", "field": f"zi_fei_{s}_004", "box": [25.6, 93.4, 37.4, 3.3], "size": 2.3, "align": "center"},
        {"type": "field", "field": f"shou_ji_ren_yuan_qian_ming_{s}_005", "box": [31.5, 103.2, 32.0, 3.9], "size": 2.3, "align": "left", "valign": "bottom"},
        {"type": "check", "field": f"gua_hao_{s}_006", "box": [6.65, 29.35, 2.5, 2.5]},
        {"type": "check", "field": f"bao_jia_{s}_007", "box": [6.65, 33.25, 2.5, 2.5]},
        {"type": "check", "field": f"xin_han_{s}_008", "box": [6.65, 56.65, 2.5, 2.5]},
        {"type": "check", "field": f"yin_shua_pin_{s}_009", "box": [24.15, 56.65, 2.5, 2.5]},
        {"type": "check", "field": f"xiao_bao_{s}_010", "box": [44.35, 56.65, 2.5, 2.5]},
        {"type": "check", "field": f"mang_ren_du_wu_{s}_011", "box": [6.65, 63.45, 2.5, 2.5]},
        {"type": "check", "field": f"yin_shua_pin_zhuan_dai_{s}_012", "box": [29.95, 63.45, 2.5, 2.5]},
        {"type": "check", "field": f"hang_kong_{s}_013", "box": [6.65, 85.05, 2.5, 2.5]},
        {"type": "check", "field": f"kuai_di_{s}_014", "box": [28.15, 85.05, 2.5, 2.5]},
    ]

    # Counter fill_layer (synced to 0.05 mm precision with new full-width 57mm layout + src/forms.cpp!)
    cnt_fill = [
        {"type": "field", "field": "tracking_number", "box": [19.5, 36.8, 43.0, 3.8], "size": 2.15, "align": "center", "font": "Arial", "format": "s10", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "tracking_number", "box": [13.0, 41.3, 50.5, 3.0], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "destination", "box": [3, 24, 16, 2.2], "size": 2.0, "font": "SimSun", "stamp_param": True},
        {"type": "field", "field": "transport", "box": [41.5, 70.1, 15.0, 3.0], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": f"bao_jia_jin_e_ren_min_bi_{s}_002", "box": [15.4, 76.2, 17.5, 3.2], "size": 2.05, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": f"te_bie_ti_kuan_quan_{s}_003", "box": [44.4, 76.2, 18.8, 3.2], "size": 2.05, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "payment", "box": [43.0, 84.5, 20.0, 3.0], "size": 2.05, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": f"zi_fei_{s}_004", "box": [25.6, 93.4, 16.5, 3.2], "size": 2.2, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "insured_fee", "box": [42.5, 93.4, 20.8, 3.2], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "weight", "box": [42.5, 97.6, 20.8, 2.9], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": f"shou_ji_ren_yuan_qian_ming_{s}_005", "box": [31.5, 104.0, 32.0, 3.1], "size": 2.2, "align": "left", "valign": "bottom", "font": "SimSun"},
    ]
    for key, yy in [("district", 12), ("branch", 15), ("serial_no", 18), ("counter_date", 21)]:
        cnt_fill.append({"type": "field", "field": key, "box": [3, yy, 16, 2.2], "size": 2.0, "font": "SimSun", "stamp_param": True})
    for c in reg_fill[5:]:
        cnt_fill.append(dict(c))

    return svg_wrap(70, 110, "".join(parts)), reg_fill, cnt_fill


def build_2102_back(ink: str) -> tuple[str, list[dict]]:
    """Build full-width symmetric 54mm back layout (x = 8.0 .. 62.0 mm) on 70 x 110 mm paper."""
    L, R = 8.0, 62.0
    W = R - L  # 54.0 mm
    parts = [f'<rect x="0" y="0" width="70" height="110" fill="#ffffff" stroke="none"/>']
    parts.append(outline_mixed("说明：", 3.4, L, 15.0, ink, "simsun", "times"))
    parts.append(outline_mixed("Indications:", 3.3, L, 19.6, ink, "simsun", "timesbd"))

    c1, y = outline_paragraph("1. 凭此据可在六个月以内办理查询。", 3.2, L, 25.0, 4.7, W, ink, "simsun", "times", hanging_indent_mm=4.2)
    parts.append(c1)
    f1, y = outline_paragraph(
        "La réclamation sera admise à la présentation de ce récépissé dans le délai de 6 mois à compter du lendemain du jour de dépôt de l’envoi.",
        3.0, L + 4.2, y + 0.5, 4.3, W - 4.2, ink, "simsun", "times", justify_latin=True
    )
    parts.append(f1)

    c2, y = outline_paragraph("2. 请将收件人名址填入下列格内以备查询。", 3.2, L, y + 2.2, 4.7, W, ink, "simsun", "times", hanging_indent_mm=4.2)
    parts.append(c2)
    f2, y = outline_paragraph(
        "Veuillez inscrire, ci-après, le nom et l’adresse du destinataire pour la réclamation éventuelle.",
        3.0, L + 4.2, y + 0.5, 4.3, W - 4.2, ink, "simsun", "times", justify_latin=True
    )
    parts.append(f2)

    # 3 full-width dotted lines aligned strictly with x = 8.0 .. 62.0 mm
    for ly in (89.5, 95.8, 102.1):
        parts.append(line_svg(L, ly, R, ly, ink, 0.24, "0.9 0.9"))

    back_fill = [
        {"type": "field", "field": "back_note", "box": [L, 84.5, W, 4.8], "size": 2.4, "align": "left"},
    ]
    return svg_wrap(70, 110, "".join(parts)), back_fill


def polish_2102(num: int, code_text: str, subtitle: str, ink: str, with_logo: bool, suffix: str) -> None:
    doc = json.loads((ATLAS / f"{num:03}.cpform").read_bytes())
    f_svg, reg_fill, cnt_fill = build_2102_front_v2(code_text, subtitle, ink, with_logo, suffix)
    b_svg, b_fill = build_2102_back(ink)
    doc["paper"] = {"width": 70.0, "height": 110.0}
    doc["recommended_paper_size_mm"] = {"width": 70.0, "height": 110.0}
    doc["fields"]["back_note"] = "背面查询备注（收件人名址）"
    doc["blank_layer"] = encode_svg(f_svg)
    doc["fill_layer"] = reg_fill
    doc["back"] = {
        "blank_layer": encode_svg(b_svg),
        "fill_layer": b_fill,
    }
    c_fields = dict(doc["counter"]["fields"])
    c_fields["back_note"] = "背面查询备注（收件人名址）"
    c_fields["tracking_number"] = "函件号码 S10"
    for k, label in [("district", "电子日戳区划"), ("branch", "收寄局简称"), ("serial_no", "日戳序号"), ("counter_date", "收寄时间 YYYY.MM.DD.HH")]:
        c_fields[k] = label
    doc["counter"] = {"fields": c_fields, "fill_layer": cnt_fill}
    doc["machine_active"] = False
    save_cpform(num, doc)


def main() -> None:
    build_1106a_doc(26, is_11185=False)
    build_1106a_doc(321, is_11185=True)
    polish_2102(248, "邮 2102", "国际、港、澳、台函件收据", "#2aa86b", True, "248")
    polish_2102(317, "邮 2102", "国际、港、澳、台函件收据", "#171717", False, "248")
    polish_2102(251, "邮 2102T", "台湾函件收据", "#2aa86b", True, "251")
    print("ALL 0.9.39 TEMPLATE REBUILDS COMPLETE.")


if __name__ == "__main__":
    main()
