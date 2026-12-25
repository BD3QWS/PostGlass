"""PostGlass 0.9.44: 1:1 align 邮 1101 甲/乙/丙 (hd-018, hd-020, hd-022) to Xianyu real-photo geometry.
Verified against Xianyu unopened real photos:
- 邮1101甲 XC new series (item 1067042912305) & XA standard (item 1031480909471)
- 邮1101乙 SA standard (item 991489909944)
- 邮1101丙 8810 standard (item 1000660263485 / 819426164862)

Exact changes:
1. Front SVG:
   - Remove the 4 upright bottom-left glyphs (邮编/件号 at x=62.9..65.5 mm).
   - Add crisp CCW-90° (bottom-to-top) outlined vector glyphs for `邮件` / `编号` directly under the left tracking number.
   - Move vertical die-cut dashed line (#cccccc) from x=79.5 mm to x=78.0 mm (~26% into barcode x=74.0..89.2 mm).
2. Front fill_layer & counter.fill_layer:
   - Left receipt number sits higher (above 邮件/编号).
   - Center barcode sits lower (x=74.0..89.2, width 15.2 mm).
   - Right sticker number aligns vertically with the barcode (x=90.0..93.8 mm, clear of right color bar at 94.5 mm).
3. Back SVG & fill_layer (018, 020):
   - Add subtle left backing slit dashed line at x=22.0 mm (symmetric to front x=78.0 mm).
   - Add bottom-right query QR code field `qr_data` clear of all 注意事项 text.
"""
from pathlib import Path
import base64
import json
import re
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

ATLAS = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印\atlas")
SIMSUN = TTFont(r"C:\Windows\Fonts\simsun.ttc", fontNumber=0)
CMAP = SIMSUN.getBestCmap()
GLYPHS = SIMSUN.getGlyphSet()
UPM = SIMSUN["head"].unitsPerEm


def decode_svg(layer: dict) -> str:
    return base64.b64decode(layer["content"]).decode("utf-8")


def encode_svg(svg: str) -> dict:
    # Enforce compact SVG with no whitespace between tags (src/original.cpp checkSvg)
    svg = re.sub(r">\s+<", "><", svg.strip())
    return {"format": "svg", "content": base64.b64encode(svg.encode("utf-8")).decode("ascii")}


def glyph_path_ccw90(ch: str, cx_mm: float, cy_mm: float, size_mm: float, color: str = "#111111") -> str:
    """Render one CJK glyph centered at (cx_mm, cy_mm), rotated 90° CCW (top faces left, reads bottom-to-top)."""
    gname = CMAP[ord(ch)]
    pen = SVGPathPen(GLYPHS)
    s = size_mm / UPM
    # In font coords: x right [0..UPM], y up [-desc..asc] (~[-140..860], center y ≈ 360).
    # Local centered coords: lx = (fx - UPM/2)*s, ly = (fy - 360)*s (y up).
    # Screen coords (y down) rotated 90° CCW:
    #   font right (+lx) -> screen UP (-y)
    #   font up (+ly)    -> screen LEFT (-x)
    # => sx = cx - ly, sy = cy - lx
    # Matrix [a b c d e f] maps (fx, fy) -> (a*fx + c*fy + e, b*fx + d*fy + f):
    #   sx = -s*fy + (cx + 360*s)
    #   sy = -s*fx + (cy + 0.5*UPM*s)
    mat = (0.0, -s, -s, 0.0, cx_mm + 360.0 * s, cy_mm + 0.5 * UPM * s)
    tpen = TransformPen(pen, mat)
    GLYPHS[gname].draw(tpen)
    d = pen.getCommands()
    return f'<path d="{d}" fill="{color}" stroke="none"/>'


def shift_dashed_line_path(path_tag: str, sx: float, tx: float, target_x_mm: float) -> str:
    """Translate a vertical dashed path centered near x=79.5mm to target_x_mm."""
    # Find current center in raw coords
    dm = re.search(r'd="([^"]+)"', path_tag)
    nums = [float(v) for v in re.findall(r'-?\d+\.?\d*', dm.group(1))]
    cur_xs = [(nums[i] + tx) * sx for i in range(0, len(nums), 2)]
    cur_cx = (min(cur_xs) + max(cur_xs)) / 2.0
    delta_raw = (target_x_mm - cur_cx) / sx

    def repl_pair(m: re.Match) -> str:
        cmd, x_str, y_str = m.group(1), m.group(2), m.group(3)
        return f"{cmd}{float(x_str) + delta_raw:.4f} {y_str}"

    new_d = re.sub(r'([ML])(-?\d+\.?\d*)\s+(-?\d+\.?\d*)', repl_pair, dm.group(1))
    return path_tag[:dm.start(1)] + new_d + path_tag[dm.end(1):]


def update_front_svg(svg: str, height: float) -> str:
    m = re.search(r'transform="scale\(([^ ]+) ([^)]+)\) translate\(([^ ]+) ([^)]+)\)"', svg)
    sx, sy, tx, ty = map(float, m.groups())
    # Split out every <path .../> inside main <g>
    paths = list(re.finditer(r'<path\b.*?/>', svg, re.S))
    assert len(paths) >= 10, f"Unexpected path count: {len(paths)}"

    # Verify the last 4 glyphs are the upright 邮编/件号 at x=62..66, y > height*0.85
    removed = []
    for idx in range(len(paths) - 4, len(paths)):
        s = paths[idx].group(0)
        tm = re.search(r'matrix\(([^)]+)\)', s)
        assert tm, f"Last 4 path {idx} has no matrix!"
        a, b, c, dd, e, f = [float(v) for v in tm.group(1).replace(",", " ").split()]
        x, y = (e + tx) * sx, (f + ty) * sy
        assert 61.5 <= x <= 67.0 and y >= height * 0.85, f"Unexpected glyph coords ({x:.2f},{y:.2f})"
        removed.append((idx, round(x, 2), round(y, 2)))
    print(f"    Removed 4 upright 邮编/件号 glyphs: {removed}")

    # Shift dashed tear line (idx=3, #cccccc) from x=79.5 mm -> x=78.0 mm
    dash_tag = paths[3].group(0)
    assert "#cccccc" in dash_tag.lower(), f"Path 3 is not #cccccc dashed line: {dash_tag[:120]}"
    new_dash = shift_dashed_line_path(dash_tag, sx, tx, 78.0)

    # Rebuild body keeping everything except the last 4 glyphs, replacing path 3
    prefix = svg[:paths[3].start()]
    middle = svg[paths[3].end():paths[-4].start()]
    suffix = svg[paths[-1].end():]  # "</g></svg>"
    assert suffix.strip() == "</g></svg>", f"Unexpected suffix: {suffix}"

    # Build CCW-90° two-line `邮件` / `编号` label placed directly under left tracking number (x=68.7..72.9 mm)
    # In CCW-90° reading bottom-to-top:
    #   Left line  (cx = 69.7 mm): 邮 (bottom) -> 件 (top)
    #   Right line (cx = 71.8 mm): 编 (bottom) -> 号 (top)
    label_size = 1.95
    y_bot = height - 2.35   # 45.22 on 018, 61.15 on 020/022
    y_top = y_bot - 2.25    # 42.97 on 018, 58.90 on 020/022
    new_label = "".join([
        glyph_path_ccw90("邮", 69.7, y_bot, label_size),
        glyph_path_ccw90("件", 69.7, y_top, label_size),
        glyph_path_ccw90("编", 71.8, y_bot, label_size),
        glyph_path_ccw90("号", 71.8, y_top, label_size),
    ])
    # Append outside the scaled <g> so coordinates are pure mm!
    return prefix + new_dash + middle + "</g>" + new_label + "</svg>"


def add_back_slit_svg(svg: str, height: float, slit_x_mm: float = 22.0) -> str:
    """Insert a subtle vertical dashed backing slit line at slit_x_mm (mm)."""
    idx = svg.rfind("</svg>")
    assert idx > 0
    slit = (
        f'<line x1="{slit_x_mm:.2f}" y1="0.4" x2="{slit_x_mm:.2f}" y2="{height - 0.4:.2f}" '
        f'stroke="#999999" stroke-width="0.22" stroke-dasharray="1.4 1.1" fill="none"/>'
    )
    return svg[:idx] + slit + "</svg>"


def rebuild_front_layer(nodes: list[dict], spec: dict) -> list[dict]:
    kept = [n for n in nodes if not (n.get("field") == "tracking_number" and n.get("type") in ("barcode", "field"))]
    rule = spec["rule"]
    use_dom_reg = spec["dom_reg"]
    left_y, left_h = spec["left_y"], spec["left_h"]
    bar_y, bar_h = spec["bar_y"], spec["bar_h"]
    fsize = spec["font_size"]

    barcode = {
        "type": "barcode",
        "field": "tracking_number",
        "box": [74.0, bar_y, 15.2, bar_h],
        "symbology": "code128",
        "encoding": "raw",
        "humanReadable": False,
        "minModule": 0.14,
        "rotation": 270,
        "postal_rule": rule,
    }
    left_num = {
        "type": "field",
        "field": "tracking_number",
        "box": [68.8, left_y, 3.9, left_h],
        "rotation": 270,
        "align": "center",
        "size": fsize,
        "font": "Arial",
        "bold": False,
        "postal_rule": rule,
    }
    right_num = {
        "type": "field",
        "field": "tracking_number",
        "box": [90.0, bar_y, 3.8, bar_h],
        "rotation": 270,
        "align": "center",
        "size": fsize,
        "font": "Arial",
        "bold": False,
        "postal_rule": rule,
    }
    if use_dom_reg:
        left_num["format"] = "domestic-reg"
        right_num["format"] = "domestic-reg"
    return [barcode, left_num, right_num] + kept


SPECS = [
    {
        "num": 18, "height": 47.57, "rule": "letter", "dom_reg": True,
        "left_y": 1.6, "left_h": 38.2, "bar_y": 5.2, "bar_h": 38.0, "font_size": 2.45,
        "add_back_qr": True, "qr_box": [87.6, 36.6, 9.6, 9.6], "note_box": [24.0, 42.7, 62.0, 4.1],
    },
    {
        "num": 20, "height": 63.50, "rule": "print", "dom_reg": True,
        "left_y": 2.0, "left_h": 52.8, "bar_y": 6.5, "bar_h": 51.0, "font_size": 2.75,
        "add_back_qr": True, "qr_box": [83.5, 47.0, 13.0, 13.0], "note_box": [24.0, 58.6, 57.5, 4.1],
    },
    {
        "num": 22, "height": 63.50, "rule": "appointment", "dom_reg": False,
        "left_y": 2.0, "left_h": 52.8, "bar_y": 6.5, "bar_h": 51.0, "font_size": 2.75,
        "add_back_qr": False,
    },
]


def main() -> None:
    for spec in SPECS:
        path = ATLAS / f"{spec['num']:03}.cpform"
        doc = json.loads(path.read_bytes())
        print(f"Processing {path.name} ({doc['id']})...")
        front_svg = decode_svg(doc["blank_layer"])
        new_front_svg = update_front_svg(front_svg, spec["height"])
        doc["blank_layer"] = encode_svg(new_front_svg)
        doc["fill_layer"] = rebuild_front_layer(doc["fill_layer"], spec)
        if "counter" in doc:
            doc["counter"]["fill_layer"] = rebuild_front_layer(doc["counter"]["fill_layer"], spec)

        if spec["add_back_qr"]:
            back_svg = decode_svg(doc["back"]["blank_layer"])
            doc["back"]["blank_layer"] = encode_svg(add_back_slit_svg(back_svg, spec["height"], 22.0))
            doc["fields"]["qr_data"] = "背面查询二维码（默认中国邮政查件网址）"
            if "counter" in doc:
                doc["counter"]["fields"]["qr_data"] = "背面查询二维码（默认中国邮政查件网址）"
            doc["back"]["fill_layer"] = [
                {"type": "qr", "field": "qr_data", "box": spec["qr_box"]},
                {"type": "field", "field": "back_note", "box": spec["note_box"], "size": 2.4, "align": "center"},
            ]

        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
        print(f"  Saved {path.name} cleanly.")


if __name__ == "__main__":
    main()
