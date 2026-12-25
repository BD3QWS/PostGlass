"""PostGlass 0.9.45 barcode family & authentic ISO 1073-2 OCR-B "雷霆大字" proportions:
1. atlas/018.cpform (邮 1101 甲 带收据, 100×47.57mm)
2. atlas/020.cpform (邮 1101 乙 带收据, 100×63.50mm)
3. atlas/022.cpform (邮 1101 丙 带收据, 100×63.50mm)
4. atlas/048.cpform (CN 04 / 邮 2107 国际挂号双联, 74×30mm)
5. atlas/322.cpform (hd-322 挂信大宗无收据, 47.5×21.5mm)
6. atlas/323.cpform (hd-323 挂刷大宗无收据, 55.0×21.5mm)
"""
from pathlib import Path
import base64
import json
import re
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.boundsPen import BoundsPen

ATLAS = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印\atlas")
SIMHEI = TTFont(r"C:\Windows\Fonts\simhei.ttf")
CMAP = SIMHEI.getBestCmap()
GLYPHS = SIMHEI.getGlyphSet()


def encode_svg(svg: str) -> dict:
    svg = re.sub(r">\s+<", "><", svg.strip())
    return {"format": "svg", "content": base64.b64encode(svg.encode("utf-8")).decode("ascii")}


def glyph_path_upright(ch: str, cx_mm: float, cy_mm: float, size_mm: float, color: str = "#111111") -> str:
    gname = CMAP[ord(ch)]
    bp = BoundsPen(GLYPHS)
    GLYPHS[gname].draw(bp)
    xmin, ymin, xmax, ymax = bp.bounds
    gcx = 0.5 * (xmin + xmax)
    gcy = 0.5 * (ymin + ymax)
    gh = max(1.0, ymax - ymin)
    s = size_mm / gh
    pen = SVGPathPen(GLYPHS)
    mat = (s, 0.0, 0.0, -s, cx_mm - gcx * s, cy_mm + gcy * s)
    tpen = TransformPen(pen, mat)
    GLYPHS[gname].draw(tpen)
    return f'<path d="{pen.getCommands()}" fill="{color}" stroke="none"/>'


def align_tear_line_svg(doc: dict, target_x_mm: float = 75.80) -> None:
    """Idempotently shift the single #cccccc dashed tear line to target_x_mm."""
    svg = base64.b64decode(doc["blank_layer"]["content"]).decode("utf-8")
    gm = re.search(
        r'<g\s+transform="scale\(([0-9.eE+-]+)\s+([0-9.eE+-]+)\)\s+translate\(([0-9.eE+-]+)\s+([0-9.eE+-]+)\)">',
        svg,
    )
    if not gm:
        raise ValueError("Missing SVG <g transform=...> header")
    sx = float(gm.group(1))
    tx = float(gm.group(3))
    path_matches = list(re.finditer(r'(<path\s+d=")([^"]+)("\s+fill="#cccccc"[^>]*/>)', svg))
    if len(path_matches) != 1:
        raise ValueError(f"Expected 1 #cccccc tear-line path, found {len(path_matches)}")
    pm = path_matches[0]
    d_attr = pm.group(2)
    xs = [float(m.group(2)) for m in re.finditer(r'([ML])([0-9.-]+)\s+([0-9.-]+)', d_attr)]
    if not xs:
        raise ValueError("No coordinates in #cccccc tear-line path")
    cur_x_mm = (sum(xs) / len(xs) + tx) * sx
    dx_pt = (target_x_mm - cur_x_mm) / sx

    def shift_cmd(m: re.Match) -> str:
        return f"{m.group(1)}{float(m.group(2)) + dx_pt:.4f} {m.group(3)}"

    new_d = re.sub(r'([ML])([0-9.-]+)\s+([0-9.-]+)', shift_cmd, d_attr)
    new_svg = svg[:pm.start(2)] + new_d + svg[pm.end(2):]
    doc["blank_layer"]["content"] = base64.b64encode(new_svg.encode("utf-8")).decode("ascii")


def replace_tracking_and_batch(nodes: list[dict], new_nodes: list[dict]) -> list[dict]:
    kept = [
        n for n in nodes
        if not (n.get("field") == "tracking_number" and n.get("type") in ("barcode", "field"))
        and n.get("field") != "batch_code"
    ]
    return new_nodes + kept


def update_018() -> None:
    path = ATLAS / "018.cpform"
    doc = json.loads(path.read_bytes())
    align_tear_line_svg(doc, 75.80)
    tn_desc = "邮件号码（XA–XZ/8位流水/省码，常用XA/XB/XC；或59开头15位）"
    bc_desc = "右侧绿条印制批号（如 XY12109 062 010628；留空为新版纯绿条）"
    new_nodes = [
        {
            "type": "barcode", "field": "tracking_number",
            "box": [76.6, 1.1, 13.0, 45.0],
            "symbology": "code128", "encoding": "raw", "humanReadable": False,
            "minModule": 0.14, "rotation": 270, "postal_rule": "letter",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [70.8, 3.3, 4.2, 38.2],
            "rotation": 270, "align": "center", "size": 3.10,
            "scale_x": 0.81, "space_scale": 0.85,
            "font": "OCR-B", "postal_rule": "letter", "format": "domestic-reg",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [90.2, 4.5, 4.0, 38.2],
            "rotation": 270, "align": "center", "size": 3.10,
            "scale_x": 0.81, "space_scale": 0.85,
            "font": "OCR-B", "postal_rule": "letter", "format": "domestic-reg",
        },
        {
            "type": "field", "field": "batch_code",
            "box": [94.7, 1.4, 5.0, 44.8],
            "rotation": 270, "align": "center", "size": 3.35,
            "scale_x": 0.80, "space_scale": 0.90,
            "font": "OCR-B", "color": "#ffffff",
        },
    ]
    doc["fields"]["tracking_number"] = tn_desc
    doc["fields"]["batch_code"] = bc_desc
    doc["fill_layer"] = replace_tracking_and_batch(doc["fill_layer"], new_nodes)
    if "counter" in doc:
        doc["counter"]["fields"]["tracking_number"] = tn_desc
        doc["counter"]["fields"]["batch_code"] = bc_desc
        doc["counter"]["fill_layer"] = replace_tracking_and_batch(doc["counter"]["fill_layer"], new_nodes)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Updated 018.cpform (邮 1101 甲 · green > barcode > white)")


def update_020() -> None:
    path = ATLAS / "020.cpform"
    doc = json.loads(path.read_bytes())
    align_tear_line_svg(doc, 75.80)
    tn_desc = "邮件号码（SA–SZ/8位流水/省码，常用SA/SB）"
    bc_desc = "右侧黄条印制批号（如 SY08013 144 010307；留空为纯黄条）"
    new_nodes = [
        {
            "type": "barcode", "field": "tracking_number",
            "box": [76.6, 2.7, 13.0, 58.4],
            "symbology": "code128", "encoding": "raw", "humanReadable": False,
            "minModule": 0.14, "rotation": 270, "postal_rule": "print",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [70.7, 6.2, 4.3, 49.0],
            "rotation": 270, "align": "center", "size": 3.45,
            "scale_x": 0.92, "space_scale": 0.92,
            "font": "OCR-B", "postal_rule": "print", "format": "domestic-reg",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [90.0, 6.2, 4.3, 49.0],
            "rotation": 270, "align": "center", "size": 3.45,
            "scale_x": 0.92, "space_scale": 0.92,
            "font": "OCR-B", "postal_rule": "print", "format": "domestic-reg",
        },
        {
            "type": "field", "field": "batch_code",
            "box": [94.7, 8.9, 5.0, 43.6],
            "rotation": 270, "align": "center", "size": 2.95,
            "scale_x": 0.89, "space_scale": 0.95,
            "font": "OCR-B", "color": "#111111",
        },
    ]
    doc["fields"]["tracking_number"] = tn_desc
    doc["fields"]["batch_code"] = bc_desc
    doc["fill_layer"] = replace_tracking_and_batch(doc["fill_layer"], new_nodes)
    if "counter" in doc:
        doc["counter"]["fields"]["tracking_number"] = tn_desc
        doc["counter"]["fields"]["batch_code"] = bc_desc
        doc["counter"]["fill_layer"] = replace_tracking_and_batch(doc["counter"]["fill_layer"], new_nodes)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Updated 020.cpform (邮 1101 乙 · yellow < white < barcode)")


def update_022() -> None:
    path = ATLAS / "022.cpform"
    doc = json.loads(path.read_bytes())
    align_tear_line_svg(doc, 75.80)
    new_nodes = [
        {
            "type": "barcode", "field": "tracking_number",
            "box": [76.6, 2.8, 13.0, 60.2],
            "symbology": "code128", "encoding": "raw", "humanReadable": False,
            "minModule": 0.14, "rotation": 270, "postal_rule": "appointment",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [70.6, 11.4, 4.4, 43.8],
            "rotation": 270, "align": "center", "size": 3.63,
            "font": "OCR-B", "postal_rule": "appointment",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [89.9, 11.4, 4.4, 43.8],
            "rotation": 270, "align": "center", "size": 3.63,
            "font": "OCR-B", "postal_rule": "appointment",
        },
    ]
    doc["fill_layer"] = replace_tracking_and_batch(doc["fill_layer"], new_nodes)
    if "counter" in doc:
        doc["counter"]["fill_layer"] = replace_tracking_and_batch(doc["counter"]["fill_layer"], new_nodes)
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Updated 022.cpform (邮 1101 丙 · red blank, parallel equal length)")


def update_048() -> None:
    path = ATLAS / "048.cpform"
    doc = json.loads(path.read_bytes())
    doc["fields"]["tracking_number"] = "国际挂号邮件号（RA–RZ/8位流水/CN，常用 RR/RA/RC 等）"
    doc["fill_layer"] = [
        {
            "type": "field", "field": "tracking_number",
            "box": [14.0, 1.8, 56.0, 6.2], "size": 3.45,
            "font": "Arial", "bold": True, "format": "cn04-s10",
            "align": "center", "postal_rule": "cn04-s10",
        },
        {
            "type": "field", "field": "tracking_number",
            "box": [6.0, 24.8, 62.0, 4.4], "size": 2.75,
            "font": "Arial", "bold": True, "format": "cn04-s10-stub",
            "align": "center", "postal_rule": "cn04-s10",
        },
        {
            "type": "barcode", "field": "tracking_number",
            "encoding": "cn04-s10", "symbology": "code128",
            "box": [4, 11.3, 66, 10.6], "minModule": 0.19,
            "humanReadable": False, "postal_rule": "cn04-s10",
        },
    ]
    path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Updated 048.cpform (CN 04)")


def create_322() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="47.5mm" height="21.5mm" viewBox="0 0 47.5 21.5">'
        '<rect x="0" y="0" width="47.5" height="21.5" fill="#ffffff"/>'
        '<rect x="0" y="16.5" width="47.5" height="5.0" fill="#005a32"/>'
        + glyph_path_upright("信", 4.1, 13.95, 3.1, "#111111")
        + "</svg>"
    )
    doc = {
        "version": 2, "units": "mm", "id": "hd-322",
        "name": "挂信大宗 国内挂号信函大宗无收据条码签 · 作用：大宗挂号信函批量贴标追踪（整版 24 枚 / 4×6，47.5×21.5mm）",
        "category": "P22 · 国内邮件处理规则（试行）2021",
        "paper": {"width": 47.5, "height": 21.5},
        "recommended_paper_size_mm": {"width": 47.5, "height": 21.5},
        "paper_material": "80 g/m² 铜版不干胶面纸（整版 24 枚 / 4×6，可用拼版输出）",
        "printer_type_hint": "按纸材选用激光或喷墨打印机", "feed_edge": "short",
        "provenance": {"status": "user-original", "sources": ["实拍参考：挂信大宗（XB开头，批号 XD11055）"], "note": "依据大宗挂号信函无收据纯条码整版实拍绘制。"},
        "standard": {"pdf_pages": [], "print_colors": "墨绿条白字+黑码", "physical_verified": True, "print_policy": "all"},
        "fields": {
            "tracking_number": "邮件号码（XA–XZ/8位流水/省码，大宗常用 XB）",
            "batch_code": "底部绿条印制批号（如 XD11055  275  010603）",
        },
        "fill_layer": [
            {"type": "barcode", "field": "tracking_number", "box": [0.2, 0.8, 47.1, 10.6], "symbology": "code128", "encoding": "raw", "humanReadable": False, "minModule": 0.14, "postal_rule": "letter"},
            {"type": "field", "field": "tracking_number", "box": [6.3, 11.9, 38.0, 4.1], "align": "center", "size": 3.05, "scale_x": 0.81, "space_scale": 0.85, "font": "OCR-B", "postal_rule": "letter", "format": "domestic-reg"},
            {"type": "field", "field": "batch_code", "box": [0.6, 16.6, 46.3, 4.7], "align": "center", "size": 3.30, "scale_x": 0.79, "space_scale": 0.78, "font": "OCR-B", "color": "#ffffff"},
        ],
        "blank_layer": encode_svg(svg),
        "catalog": {"group": "domestic", "number_prefixes": ["挂信大宗", "邮 1101 甲"]},
    }
    (ATLAS / "322.cpform").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Created 322.cpform (挂信大宗 · green > white)")


def create_323() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="55.0mm" height="21.5mm" viewBox="0 0 55.0 21.5">'
        '<rect x="0" y="0" width="55.0" height="21.5" fill="#ffffff"/>'
        '<rect x="0" y="16.5" width="55.0" height="5.0" fill="#efa800"/>'
        + glyph_path_upright("刷", 6.05, 13.95, 3.1, "#111111")
        + "</svg>"
    )
    doc = {
        "version": 2, "units": "mm", "id": "hd-323",
        "name": "挂刷大宗 国内挂号印刷品大宗无收据条码签 · 作用：大宗挂号印刷品批量贴标追踪（整版 16 枚 / 4×4，55.0×21.5mm）",
        "category": "P23 · 国内邮件处理规则（试行）2021",
        "paper": {"width": 55.0, "height": 21.5},
        "recommended_paper_size_mm": {"width": 55.0, "height": 21.5},
        "paper_material": "80 g/m² 铜版不干胶面纸（整版 16 枚 / 4×4，可用拼版输出）",
        "printer_type_hint": "按纸材选用激光或喷墨打印机", "feed_edge": "short",
        "provenance": {"status": "user-original", "sources": ["实拍参考：挂刷大宗（SB开头，批号 SD12053）"], "note": "依据大宗挂号印刷品无收据纯条码整版实拍绘制。"},
        "standard": {"pdf_pages": [], "print_colors": "明黄条黑字+黑码", "physical_verified": True, "print_policy": "all"},
        "fields": {
            "tracking_number": "邮件号码（SA–SZ/8位流水/省码，大宗常用 SB）",
            "batch_code": "底部黄条印制批号（如 SD12053  024  010628）",
        },
        "fill_layer": [
            {"type": "barcode", "field": "tracking_number", "box": [1.2, 0.8, 52.6, 10.6], "symbology": "code128", "encoding": "raw", "humanReadable": False, "minModule": 0.14, "postal_rule": "print"},
            {"type": "field", "field": "tracking_number", "box": [8.1, 11.9, 42.6, 4.1], "align": "center", "size": 3.25, "scale_x": 0.85, "space_scale": 0.88, "font": "OCR-B", "postal_rule": "print", "format": "domestic-reg"},
            {"type": "field", "field": "batch_code", "box": [7.2, 16.6, 40.6, 4.7], "align": "center", "size": 2.90, "scale_x": 0.79, "space_scale": 0.70, "font": "OCR-B", "color": "#111111"},
        ],
        "blank_layer": encode_svg(svg),
        "catalog": {"group": "domestic", "number_prefixes": ["挂刷大宗", "邮 1101 乙"]},
    }
    (ATLAS / "323.cpform").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print("Created 323.cpform (挂刷大宗 · yellow < white)")


def main() -> None:
    update_018()
    update_020()
    update_022()
    update_048()
    create_322()
    create_323()


if __name__ == "__main__":
    main()
