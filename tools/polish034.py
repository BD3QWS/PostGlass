"""PostGlass 0.9.34 idempotent template polish script."""
from pathlib import Path
import base64
import copy
import json
import jsonschema
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
ATLAS = REPO / "atlas"
SCHEMA = jsonschema.Draft202012Validator(json.loads((REPO / "templates" / "cpform.schema.json").read_bytes()))

FONT = TTFont("C:/Windows/Fonts/simsun.ttc", fontNumber=0)
GS = FONT.getGlyphSet()
CMAP = FONT.getBestCmap()


def outline(text: str, cx: float, y: float, h: float, color: str = "#111111") -> str:
    k = h / FONT["head"].unitsPerEm
    names = [CMAP[ord(ch)] for ch in text]
    x = cx - sum(GS[n].width * k for n in names) / 2.0
    pen = SVGPathPen(GS, ntos=lambda v: "%.4f" % v)
    for n in names:
        GS[n].draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
        x += GS[n].width * k
    return f'<path fill="{color}" d="{pen.getCommands()}"/>'


def load_cpform(num: int) -> dict:
    return json.loads((ATLAS / f"{num:03}.cpform").read_bytes())


def save_cpform(num: int, doc: dict) -> None:
    SCHEMA.validate(doc)
    (ATLAS / f"{num:03}.cpform").write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf8"
    )
    print(f"OK hd-{num:03} validated & saved")


def field_node(key: str, box, size: float = 3.0, **kw) -> dict:
    n = dict(type="field", field=key, box=list(box), size=size)
    n.update(kw)
    return n


def rebuild_320() -> None:
    """Rebuild hd-320 as authentic vertical thermal parcel receipt (80x130mm, no right-side vertical barcode)."""
    doc = load_cpform(320)
    w, h = 80, 130
    doc.pop("back", None)
    doc["name"] = "邮件交寄单（收据）（热敏）"
    doc["paper"] = {"width": w, "height": h}
    doc["recommended_paper_size_mm"] = {"width": w, "height": h}
    doc["paper_material"] = "白色热敏卷纸"
    doc["printer_type_hint"] = "热敏打印机"
    doc["catalog"]["number_prefixes"] = ["邮 1106"]
    doc["standard"] = {
        "physical_verified": True,
        "print_policy": "all",
        "print_colors": "热敏黑字",
        "studio_roll": True,
    }
    doc["provenance"] = {
        "status": "user-original",
        "sources": ["PostGlass / tools/polish034.py"],
        "note": "邮境自定热敏包裹小票版式（80×130mm），非官方实测单式",
    }

    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">'
    svg += outline("邮件交寄单(收据)", 40, 8.5, 4.6)
    for y in (11.5, 102):
        svg += f'<path d="M3 {y}H77" stroke="#111111" stroke-width=".25" stroke-dasharray="1 1"/>'
    for y, txt in [
        (109, "注意事项"),
        (115.5, "请保留本收据，凭邮件号码查询。"),
        (122, "扫描右侧二维码查询寄递进度。"),
    ]:
        svg += outline(txt, 27, y, 3.0)
    svg += "</svg>"
    doc["blank_layer"] = {
        "format": "svg",
        "content": base64.b64encode(svg.encode("utf8")).decode("ascii"),
    }

    fields = {
        "tracking_number": "包裹号码",
        "counter_service": "业务种类",
        "recipient": "收件人姓名",
        "recipient_phone": "收件人电话",
        "recipient_address": "收件人地址",
        "sender": "寄件人姓名",
        "sender_phone": "寄件人电话",
        "sender_address": "寄件人地址",
        "contents": "内件品名及数量",
        "volume": "计泡重量（克）",
        "receipt_weight": "计重重量（克）",
        "fee": "资费（元）",
        "receipt_fee": "总资费（元）",
        "payment": "付款方式",
        "accepting_clerk": "收寄人",
        "query": "邮件查询网址",
    }
    fill = [
        {
            "type": "barcode",
            "field": "tracking_number",
            "box": [8, 13, 64, 9.5],
            "symbology": "code128",
            "encoding": "raw",
            "humanReadable": False,
            "minModule": 0.14,
            "postal_rule": "parcel",
        },
        field_node("tracking_number", [4, 23, 72, 4.2], 3.2, align="center", postal_rule="parcel"),
        field_node("counter_service", [4, 28, 72, 4.5], 3.2),
        field_node("recipient", [4, 33.4, 72, 4.2], 2.8),
        field_node("recipient_address", [4, 38.0, 72, 8.4], 2.55, multiline=True, valign="top"),
        field_node("sender", [4, 47.2, 72, 4.2], 2.8),
        field_node("sender_address", [4, 51.8, 72, 8.4], 2.55, multiline=True, valign="top"),
        field_node("contents", [4, 61.0, 72, 4.2], 2.8),
        field_node("volume", [4, 65.8, 35, 4.0], 2.7),
        field_node("receipt_weight", [40, 65.8, 36, 4.0], 2.7),
        field_node("fee", [4, 70.4, 35, 4.0], 2.7),
        field_node("receipt_fee", [40, 70.4, 36, 4.0], 2.7),
        field_node("payment", [4, 74.8, 35, 3.8], 2.6),
        field_node("accepting_clerk", [33, 86.5, 43, 4.5], 2.9),
        {"type": "qr", "field": "query", "box": [55, 105, 21, 21]},
    ]
    c_fields = dict(fields)
    c_fields.update({
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    })
    c_fill = copy.deepcopy(fill)
    for n in c_fill:
        if n["type"] == "field":
            n["font"] = "SimSun"
    for key, y in [("recipient_phone", 13), ("sender_phone", 16), ("district", 19), ("branch", 22), ("serial_no", 25), ("counter_date", 28)]:
        c_fill.append(field_node(key, [4, y, 22, 3], 3.0, font="SimSun", stamp_param=True))

    doc["fields"] = fields
    doc["fill_layer"] = fill
    doc["counter"] = {"fields": c_fields, "fill_layer": c_fill}
    save_cpform(320, doc)


def strip_duplicate_vertical_number(num: int, right_x_thresh: float, bc_box: list) -> None:
    """Remove duplicate right-side rotated tracking number and widen vertical barcode."""
    doc = load_cpform(num)
    for layer_name, layer in [("fill_layer", doc["fill_layer"])] + (
        [("counter.fill_layer", doc["counter"]["fill_layer"])] if "counter" in doc else []
    ):
        new_layer = []
        removed = 0
        for n in layer:
            if n.get("type") == "field" and n.get("field") == "tracking_number" and n["box"][0] > right_x_thresh:
                removed += 1
                continue
            if n.get("type") == "barcode" and n.get("field") == "tracking_number":
                n["box"] = list(bc_box)
            new_layer.append(n)
        if layer_name == "fill_layer":
            doc["fill_layer"] = new_layer
        else:
            doc["counter"]["fill_layer"] = new_layer
        print(f"  hd-{num:03} {layer_name}: removed={removed}, barcode={bc_box}")
    save_cpform(num, doc)


def polish_2102(num: int) -> None:
    """Separate counter blue boxes, add HRI to bottom barcode, and keep >=2mm bottom margin."""
    doc = load_cpform(num)
    updates = {
        "payment": [58, 119.5, 24, 4.0],
        "insured_fee": [38, 128.4, 26, 3.8],
        "weight": [66.5, 128.4, 22, 3.8],
        "zi_fei_248_004": [32, 133.0, 42, 4.2],
        "shou_ji_ren_yuan_qian_ming_248_005": [63.5, 142.2, 29, 5.2],
    }
    for n in doc["counter"]["fill_layer"]:
        if n.get("type") == "barcode" and n.get("field") == "tracking_number":
            n["box"] = [30, 148.8, 62, 9.0]
            n["humanReadable"] = True
        elif n.get("type") == "field" and n.get("field") in updates:
            n["box"] = list(updates[n["field"]])
    save_cpform(num, doc)


def align_026() -> None:
    """Align left-leaf recipient row in hd-026 counter mode."""
    doc = load_cpform(26)
    hit = 0
    for n in doc["counter"]["fill_layer"]:
        if n.get("type") == "field" and n.get("field") == "recipient" and n["box"][0] < 100:
            n["box"] = [30, 26.8, 58, 4.2]
            n["size"] = 2.6
            hit += 1
    assert hit == 1, f"expected 1 recipient left-leaf node in hd-026, got {hit}"
    save_cpform(26, doc)


if __name__ == "__main__":
    rebuild_320()
    for n in (18, 20, 22):
        strip_duplicate_vertical_number(n, right_x_thresh=85.0, bc_box=[73, 1, 19, 45.57 if n == 18 else 61.5])
    strip_duplicate_vertical_number(318, right_x_thresh=70.0, bc_box=[61, 14, 15, 56])
    polish_2102(248)
    polish_2102(317)
    align_026()
    print("All 0.9.34 template updates complete.")
