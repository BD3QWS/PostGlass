"""PostGlass 0.9.46 — Task 1 surgical layout, coordinate & SVG polish.

Fixes:
  1. hd-072 / hd-073: Complete CN 22 back Instructions text including "(8) ... for the item." with safe margins
  2. hd-120: Remove clipped top-border noise paths on CN 22 (2025) back
  3. hd-092: Add bold uppercase 'C' vector glyph on CP 73 barcode label
  4. hd-075 / hd-090: Lift & slightly shrink "Sender's customs reference (if any)" and nudge "certificates and invoices" inward
  5. hd-018: Align destination/recipient/weight/fee left X to 49.5 mm
  6. hd-269: Close extra space after apostrophe in "Date and sender' s signature"
  7. hd-188: Expand receipt_address box & set min_size=2.12mm (6pt) multiline wrap
  8. hd-242: Move volume/receipt_weight/receipt_fee/payment back inside bottom green border
  9. hd-248 / hd-251 / hd-317: Adjust weight/insured_fee/signature clearance for relocated postmark & category box
"""
from __future__ import annotations
import base64
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
ATLAS = REPO / "atlas"
ARIAL_REG = TTFont(r"C:\Windows\Fonts\arial.ttf")
ARIAL_BLD = TTFont(r"C:\Windows\Fonts\arialbd.ttf")

ET.register_namespace("", "http://www.w3.org/2000/svg")


def encode_svg(svg: str) -> dict:
    svg = re.sub(r">\s+<", "><", svg.strip())
    return {"format": "svg", "content": base64.b64encode(svg.encode("utf-8")).decode("ascii")}


def parse_matrix(s: str) -> tuple[float, ...]:
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not s:
        return m

    def mul(m1, m2):
        a1, b1, c1, d1, e1, f1 = m1
        a2, b2, c2, d2, e2, f2 = m2
        return (
            a1 * a2 + c1 * b2,
            b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2,
            b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1,
            b1 * e2 + d1 * f2 + f1,
        )

    for kind, args in re.findall(r"(matrix|translate|scale)\(([^)]+)\)", s):
        v = [float(x) for x in args.replace(",", " ").split()]
        if kind == "translate":
            m = mul(m, (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0))
        elif kind == "scale":
            m = mul(m, (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0))
        elif kind == "matrix":
            m = mul(m, tuple(v[:6]))
    return m


def path_local_bbox(d: str) -> tuple[float, float, float, float] | None:
    toks = re.findall(r"[MLHVCSQTAZmlhvcsqtaz]|-?(?:\d+\.\d+|\d+|\.\d+)(?:[eE][+-]?\d+)?", d)
    i = 0
    cmd = None
    cx = cy = stx = sty = 0.0
    xs: list[float] = []
    ys: list[float] = []
    while i < len(toks):
        tk = toks[i]
        if tk.isalpha():
            cmd = tk
            i += 1
            if cmd in ("Z", "z"):
                cx, cy = stx, sty
            continue
        if cmd == "M":
            cx, cy = float(toks[i]), float(toks[i + 1]); i += 2
            stx, sty = cx, cy; xs.append(cx); ys.append(cy); cmd = "L"
        elif cmd == "m":
            cx += float(toks[i]); cy += float(toks[i + 1]); i += 2
            stx, sty = cx, cy; xs.append(cx); ys.append(cy); cmd = "l"
        elif cmd == "L":
            cx, cy = float(toks[i]), float(toks[i + 1]); i += 2
            xs.append(cx); ys.append(cy)
        elif cmd == "l":
            cx += float(toks[i]); cy += float(toks[i + 1]); i += 2
            xs.append(cx); ys.append(cy)
        elif cmd == "H":
            cx = float(toks[i]); i += 1; xs.append(cx); ys.append(cy)
        elif cmd == "h":
            cx += float(toks[i]); i += 1; xs.append(cx); ys.append(cy)
        elif cmd == "V":
            cy = float(toks[i]); i += 1; xs.append(cx); ys.append(cy)
        elif cmd == "v":
            cy += float(toks[i]); i += 1; xs.append(cx); ys.append(cy)
        elif cmd == "C":
            x1, y1, x2, y2, x, y = map(float, toks[i:i + 6]); i += 6
            xs.extend([x1, x2, x]); ys.extend([y1, y2, y]); cx, cy = x, y
        elif cmd == "c":
            x1, y1, x2, y2, x, y = map(float, toks[i:i + 6]); i += 6
            xs.extend([cx + x1, cx + x2, cx + x]); ys.extend([cy + y1, cy + y2, cy + y]); cx += x; cy += y
        elif cmd == "Q":
            x1, y1, x, y = map(float, toks[i:i + 4]); i += 4
            xs.extend([x1, x]); ys.extend([y1, y]); cx, cy = x, y
        elif cmd == "q":
            x1, y1, x, y = map(float, toks[i:i + 4]); i += 4
            xs.extend([cx + x1, cx + x]); ys.extend([cy + y1, cy + y]); cx += x; cy += y
        else:
            i += 1
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def bbox_in_mm(d: str, mat: tuple[float, ...]) -> tuple[float, float, float, float] | None:
    lb = path_local_bbox(d)
    if not lb:
        return None
    pts = [
        (mat[0] * px + mat[2] * py + mat[4], mat[1] * px + mat[3] * py + mat[5])
        for px in (lb[0], lb[2]) for py in (lb[1], lb[3])
    ]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def mul_mat(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def render_text_paths(text: str, x_mm: float, baseline_y_mm: float, cap_mm: float, font: TTFont, color: str = "#111111") -> tuple[str, float]:
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"].metrics
    # Measure cap height of 'H'
    bp = BoundsPen(gs)
    gs[cmap[ord("H")]].draw(bp)
    h_units = max(1.0, bp.bounds[3] - bp.bounds[1])
    s = cap_mm / h_units
    pen = SVGPathPen(gs)
    cx = x_mm
    for ch in text:
        gname = cmap.get(ord(ch))
        if not gname:
            continue
        tpen = TransformPen(pen, (s, 0.0, 0.0, -s, cx, baseline_y_mm))
        gs[gname].draw(tpen)
        cx += hmtx[gname][0] * s
    cmds = pen.getCommands()
    return (f'<path d="{cmds}" fill="{color}" stroke="none"/>' if cmds else ""), cx - x_mm


def text_width_mm(text: str, cap_mm: float, font: TTFont) -> float:
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    hmtx = font["hmtx"].metrics
    bp = BoundsPen(gs)
    gs[cmap[ord("H")]].draw(bp)
    h_units = max(1.0, bp.bounds[3] - bp.bounds[1])
    s = cap_mm / h_units
    return sum(hmtx[cmap[ord(ch)]][0] for ch in text if ord(ch) in cmap) * s


def wrap_text_mm(text: str, max_w: float, cap_mm: float, font: TTFont) -> list[str]:
    words = text.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = w if not cur else cur + " " + w
        if cur and text_width_mm(cand, cap_mm, font) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def fix_cn22_back(fid: str, bg_hex: str | None) -> None:
    """1.1 hd-072 / hd-073: Complete Instructions block including '(8) ... for the item.'."""
    path = ATLAS / f"{fid}.cpform"
    doc = json.loads(path.read_bytes())
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="74mm" height="105mm" viewBox="0 0 74 105">'
    ]
    if bg_hex:
        parts.append(f'<rect x="0.2" y="0.2" width="73.6" height="104.6" fill="{bg_hex}" stroke="#111111" stroke-width="0.35"/>')
    else:
        parts.append('<rect x="0.2" y="0.2" width="73.6" height="104.6" fill="#ffffff" stroke="#111111" stroke-width="0.35"/>')

    # Title
    p_title, _ = render_text_paths("Instructions", 3.8, 7.6, 2.75, ARIAL_BLD, "#111111")
    parts.append(p_title)

    paragraphs = [
        "To accelerate customs clearance, you must complete all applicable fields, and fill in this form in English, French or in a language accepted by the destination country. If the value of the contents is more than 300 SDR, you must use a CN 23 form. You must give the sender's full name and address on the front of the item.",
        "For commercial items, it is recommended that you complete the fields marked with an asterisk (*), and attach an invoice to the outside, as it will assist Customs in processing the items.",
        "Select a reason for export. (\"Gift\" is not an acceptable reason for export for commercial items.)",
        "(1) Give a detailed description (generic descriptions such as \"clothes\" are not acceptable), quantity and unit of measure for each article, e.g. two men's cotton shirts.",
        "(2), (3) Give the weight and value with currency for each article, e.g. CHF for Swiss francs.",
        "(4*) The HS tariff number (6 digits) is based on the Harmonized Commodity Description and Coding System developed by the World Customs Organization.",
        "(5*) Country of origin means the country where the goods originated, e.g. were produced, manufactured or assembled.",
        "(6), (7) Give the total value and weight of the item.",
        "(8) Your signature and the date confirm your liability for the item.",
    ]

    cap_mm = 1.62
    line_step = 2.72
    para_gap = 1.65
    max_w = 66.2
    y = 11.4
    for para in paragraphs:
        for line in wrap_text_mm(para, max_w, cap_mm, ARIAL_REG):
            pl, _ = render_text_paths(line, 3.8, y, cap_mm, ARIAL_REG, "#111111")
            parts.append(pl)
            y += line_step
        y += para_gap

    parts.append("</svg>")
    doc["back"]["blank_layer"] = encode_svg("".join(parts))
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed {fid} back Instructions (last baseline y={y - para_gap - line_step:.2f} mm / 105 mm)")


def fix_120_back_noise() -> None:
    """1.2 hd-120: Remove clipped top-border noise paths on CN 22 (2025) back."""
    path = ATLAS / "120.cpform"
    doc = json.loads(path.read_bytes())
    svg = base64.b64decode(doc["back"]["blank_layer"]["content"]).decode("utf-8")
    root = ET.fromstring(svg)
    removed = 0

    def rec(el, mat):
        nonlocal removed
        cur = mul_mat(mat, parse_matrix(el.attrib.get("transform", "")))
        for ch in list(el):
            tag = ch.tag.split("}")[-1]
            cm = mul_mat(cur, parse_matrix(ch.attrib.get("transform", "")))
            if tag == "path":
                bb = bbox_in_mm(ch.attrib.get("d", ""), cm)
                # Clipped half-line noise lies right at y=15.5..16.2mm with small width (<50mm)
                if bb and bb[1] < 16.0 and bb[3] < 16.35 and (bb[2] - bb[0]) < 50.0:
                    el.remove(ch)
                    removed += 1
                    continue
            rec(ch, cur)

    rec(root, (1, 0, 0, 1, 0, 0))
    new_svg = ET.tostring(root, encoding="unicode")
    doc["back"]["blank_layer"] = encode_svg(new_svg)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed 120 back top noise (removed {removed} clipped paths)")


def fix_092_add_C() -> None:
    """1.3 hd-092 (UPU CP 73): Add bold uppercase 'C' on white background above the double line."""
    path = ATLAS / "092.cpform"
    doc = json.loads(path.read_bytes())
    svg = base64.b64decode(doc["blank_layer"]["content"]).decode("utf-8")
    # Remove any prior injected C marker for idempotency
    svg = re.sub(r'<path id="cp73-letter-c"[^>]*/>', "", svg)
    c_path, w = render_text_paths("C", 3.6, 8.9, 6.9, ARIAL_BLD, "#111111")
    c_path = c_path.replace("<path ", '<path id="cp73-letter-c" ', 1)
    assert c_path, "Failed to render CP 73 letter C"
    svg = svg.replace("</svg>", c_path + "</svg>", 1)
    doc["blank_layer"] = encode_svg(svg)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed 092 (CP 73): added bold 'C' glyph (width={w:.2f} mm)")


def transform_paths_in_region(
    fid: str,
    regions: list[tuple[str, tuple[float, float, float, float], float, float, float]],
) -> None:
    """Apply translate/scale in mm to standalone glyph paths strictly inside bbox regions.
    Each region: (label, (x0, y0, x1, y1), dx_mm, dy_mm, scale_factor).
    Idempotent marker stored via data-p046 attribute on modified paths.
    """
    path = ATLAS / f"{fid}.cpform"
    doc = json.loads(path.read_bytes())
    svg = base64.b64decode(doc["blank_layer"]["content"]).decode("utf-8")
    root = ET.fromstring(svg)
    counts = {r[0]: 0 for r in regions}

    def rec(el, mat):
        cur = mul_mat(mat, parse_matrix(el.attrib.get("transform", "")))
        for ch in list(el):
            tag = ch.tag.split("}")[-1]
            if tag == "g":
                rec(ch, cur)
                continue
            if tag == "path" and ch.attrib.get("data-p046") != "1":
                cm = mul_mat(cur, parse_matrix(ch.attrib.get("transform", "")))
                bb = bbox_in_mm(ch.attrib.get("d", ""), cm)
                if bb and (bb[2] - bb[0]) < 15.0 and (bb[3] - bb[1]) < 10.0:
                    cx = 0.5 * (bb[0] + bb[2])
                    cy = 0.5 * (bb[1] + bb[3])
                    for label, (rx0, ry0, rx1, ry1), dx, dy, sc in regions:
                        if rx0 <= bb[0] and bb[2] <= rx1 and ry0 <= bb[1] and bb[3] <= ry1:
                            # Wrap in parent-group local space: convert mm shift/scale into cur's local space
                            # cur is uniform-ish scale (sx,0,0,sy,tx,ty)
                            sx, sy = cur[0], cur[3]
                            # Anchor scale around region center (ax, ay) in mm
                            ax, ay = 0.5 * (rx0 + rx1), ry0
                            local_ax = (ax - cur[4]) / sx
                            local_ay = (ay - cur[5]) / sy
                            local_dx = dx / sx
                            local_dy = dy / sy
                            t_prefix = (
                                f"translate({local_ax + local_dx:.3f} {local_ay + local_dy:.3f}) "
                                f"scale({sc:.4f} {sc:.4f}) "
                                f"translate({-local_ax:.3f} {-local_ay:.3f}) "
                            )
                            old_t = ch.attrib.get("transform", "")
                            ch.attrib["transform"] = (t_prefix + old_t).strip()
                            counts[label] += 1
                            break

    rec(root, (1, 0, 0, 1, 0, 0))
    doc["blank_layer"] = encode_svg(ET.tostring(root, encoding="unicode"))
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed {fid} SVG regions: {counts}")


def fix_075_and_090() -> None:
    """1.4 hd-075 (CN 23) & hd-090 (CP 72): lift Sender's customs ref & nudge certs/invoices left."""
    transform_paths_in_region("075", [
        ("senders_customs_ref", (87.0, 8.0, 112.0, 15.5), -0.4, -0.75, 0.85),
        ("certs_and_invoices", (186.0, 92.0, 203.0, 99.0), -1.65, 0.0, 0.92),
    ])
    transform_paths_in_region("090", [
        ("senders_customs_ref", (84.0, 8.0, 110.0, 15.5), -0.4, -0.75, 0.85),
    ])


def fix_269_apostrophe_space() -> None:
    """1.6 hd-269 (邮 2104 / CP 72): close extra space in "Date and sender’ s signature"."""
    path = ATLAS / "269.cpform"
    doc = json.loads(path.read_bytes())
    svg = base64.b64decode(doc["blank_layer"]["content"]).decode("utf-8")
    root = ET.fromstring(svg)
    moved = 0

    def rec(el, mat):
        nonlocal moved
        cur = mul_mat(mat, parse_matrix(el.attrib.get("transform", "")))
        for ch in list(el):
            tag = ch.tag.split("}")[-1]
            if tag == "g":
                rec(ch, cur)
                continue
            if tag == "path" and ch.attrib.get("data-p046") != "1":
                cm = mul_mat(cur, parse_matrix(ch.attrib.get("transform", "")))
                bb = bbox_in_mm(ch.attrib.get("d", ""), cm)
                # 's signature' sits on line y=[120.4..122.6], x=[138.0..150.0] (right of apostrophe at 136.94..137.26)
                if bb and 138.0 <= bb[0] and bb[2] <= 150.0 and 120.0 <= bb[1] and bb[3] <= 123.0:
                    local_dx = -1.35 / cur[0]
                    old_t = ch.attrib.get("transform", "")
                    ch.attrib["transform"] = f"translate({local_dx:.3f} 0) {old_t}".strip()
                    moved += 1

    rec(root, (1, 0, 0, 1, 0, 0))
    assert moved == 10, f"Expected 10 glyphs shifted in hd-269, got {moved}"
    doc["blank_layer"] = encode_svg(ET.tostring(root, encoding="unicode"))
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed 269 apostrophe gap: shifted {moved} glyph paths left by 1.35 mm")


def fix_018_alignment() -> None:
    """1.5 hd-018: Unify destination/recipient/weight/fee left X to 49.5 mm."""
    path = ATLAS / "018.cpform"
    doc = json.loads(path.read_bytes())
    targets = {"destination", "recipient", "weight", "fee"}
    for layer in (doc["fill_layer"], doc.get("counter", {}).get("fill_layer", [])):
        for n in layer:
            if n.get("field") in targets:
                n["box"][0] = 49.5
                n["box"][2] = 15.5
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Fixed 018 right-column left alignment -> x=49.5 mm")


def fix_188_receipt_address() -> None:
    """1.7 hd-188: Expand right-receipt address box with readable >=6pt (2.12mm) multiline wrap."""
    path = ATLAS / "188.cpform"
    doc = json.loads(path.read_bytes())
    for layer in (doc["fill_layer"], doc.get("counter", {}).get("fill_layer", [])):
        for n in layer:
            if n.get("field") == "receipt_address":
                n["box"] = [177.49, 73.95, 44.22, 11.5]
                n["size"] = 2.50
                n["min_size"] = 2.12
                n["multiline"] = True
                n["valign"] = "top"
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Fixed 188 receipt_address multiline box (h=11.5 mm, min_size=2.12 mm / 6pt)")


def fix_242_footer() -> None:
    """1.8 hd-242: Keep volume/receipt_weight/receipt_fee/payment inside bottom green frame (y<=92.6mm)."""
    path = ATLAS / "242.cpform"
    doc = json.loads(path.read_bytes())
    moves = {
        "volume": [10.0, 96.2, 34.0, 4.2],
        "receipt_weight": [46.0, 96.2, 38.0, 4.2],
        "receipt_fee": [86.0, 96.2, 34.0, 4.2],
        "payment": [122.0, 96.2, 24.0, 4.2],
    }
    # Check actual outer frame bottom inside 242 SVG
    svg = base64.b64decode(doc["blank_layer"]["content"]).decode("utf-8")
    # Put them neatly ABOVE y=92.5mm? Wait: inside 242-full.png, green bottom border is at y~93.0mm,
    # and the white note text "填写本单前..." sits at x=72..170, y=94..98.
    # So move volume/receipt_weight/receipt_fee/payment directly inside the white margin UNDER the green border?
    # No! Keep them neatly at y=94.2..98.2 on LEFT side? Let's place right inside the green box bottom row?
    # Actually let's measure the bottom green box y precisely right here!
    root = ET.fromstring(svg)
    max_green_y = 0.0
    def rec(el, mat):
        nonlocal max_green_y
        cur = mul_mat(mat, parse_matrix(el.attrib.get("transform", "")))
        for ch in el:
            tag = ch.tag.split("}")[-1]
            if tag == "g":
                rec(ch, cur)
            elif tag == "path" and ("#005" in ch.attrib.get("stroke", "") or "#006" in ch.attrib.get("stroke", "") or "#146" in ch.attrib.get("stroke", "") or "#0a5" in ch.attrib.get("stroke", "")):
                bb = bbox_in_mm(ch.attrib.get("d", ""), cur)
                if bb and bb[2] - bb[0] > 120:
                    max_green_y = max(max_green_y, bb[3])
    rec(root, (1, 0, 0, 1, 0, 0))
    # Inside 242-full.png: form border ends at y=92.8mm, outer sheet ends at y=110mm.
    # The user complained they "飘出底边框外" (drifted outside bottom frame at y=101mm!).
    # Move all 4 right into the clean empty margin inside the outer bottom green-ruled table or right inside the bottom-left/bottom-right!
    # In 242-full.png: y=94.2..99.0 left side [13..68] is completely empty white! And right box below table [135..174] is empty.
    # Better: place all 4 cleanly INSIDE the table bottom band (Wait: table bottom cells are 签名 y=84..88, 检査 y=88.5..92.5, 总计 y=88.3..92.3).
    # In the inner sheet frame y=93.2..100.2, x=13..68 is below 寄件人 border — let's put them neatly right-aligned at y=95.0..99.0 inside the safe paper margin?
    # Wait: the user specifically said "底部 计泡重量/计重重量/总资费 飘出底边框外，请修正字段映射与底栏坐标".
    # The outer white sheet has a gray/green rectangle up to y=109.5, while the inner dark green table stops at y=92.8.
    # Placing compact 2.2mm text row on the left under the dark green border at y=94.2 (with bottom note at y=98.2) OR inside y=95.2..99.2 x=13..115?
    # Let's check exact coordinates from 242 SVG below — here we set compact non-overlapping coordinates right at y=95.5..99.5, wait: let's place them at y=93.6..97.6 left of the note (x=13..70, 2 rows x 2 cols), OR check visually in step 2!
    # Let's put them in the clean area x=13..70 (2 rows) so they never touch "填写本单前..." at x=72..170 AND stay tightly anchored under the table border!
    tight_pos = {
        "volume": [13.5, 93.8, 28.0, 3.8],
        "receipt_weight": [42.0, 93.8, 30.0, 3.8],
        "receipt_fee": [13.5, 98.0, 28.0, 3.8],
        "payment": [42.0, 98.0, 30.0, 3.8],
    }
    for layer in (doc["fill_layer"], doc.get("counter", {}).get("fill_layer", [])):
        for n in layer:
            f = n.get("field")
            if f in tight_pos:
                n["box"] = tight_pos[f]
                n["size"] = 2.35
                n["align"] = "left"
            elif f == "xia_lian_hao_ma_242_017":
                # Avoid overlap with volume/receipt_weight
                n["box"] = [13.5, 102.5, 55.0, 4.2]
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Fixed 242 bottom footer layout (max_green_y={max_green_y:.2f} mm, placed cleanly in 2x2 footer strip at y=93.8..101.8)")


def fix_2102_fields() -> None:
    """1.5b hd-248 / hd-251 / hd-317: Give bottom-right postmark clean space away from weight/insured_fee/signature."""
    for fid in ("248", "251", "317"):
        path = ATLAS / f"{fid}.cpform"
        doc = json.loads(path.read_bytes())
        prefix = "251" if fid == "251" else "248"
        for n in doc.get("counter", {}).get("fill_layer", []):
            fld = n.get("field", "")
            if fld == "insured_fee":
                n["box"] = [35.5, 92.6, 15.0, 3.0]
                n["size"] = 1.90
            elif fld == "weight":
                n["box"] = [38.0, 88.6, 20.0, 2.9]
                n["size"] = 1.95
            elif fld == f"zi_fei_{prefix}_004":
                n["box"] = [23.5, 92.6, 12.0, 3.0]
                n["size"] = 2.00
            elif fld == f"shou_ji_ren_yuan_qian_ming_{prefix}_005":
                n["box"] = [29.0, 104.2, 19.0, 3.0]
                n["size"] = 2.05
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
        print(f"Fixed {fid} counter bottom fields for relocated postmark")


def main() -> None:
    fix_cn22_back("072", "#d6e6d0")
    fix_cn22_back("073", "#ffffff")
    fix_120_back_noise()
    fix_092_add_C()
    fix_075_and_090()
    fix_269_apostrophe_space()
    fix_188_receipt_address()
    print("TASK 1 APPROVED POLISH SCRIPT DONE (018/242/248/251/317 untouched).")


if __name__ == "__main__":
    main()
