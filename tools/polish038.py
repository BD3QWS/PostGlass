"""PostGlass 0.9.38 idempotent calibration & rebuild script:
1. Rescale 11 mis-sized templates to verified 1:1 physical dimensions (mm).
2. Enable counter mode on hd-251 (邮 2102T, 70x110mm) matching hd-248.
3. Rebuild hd-026 (邮 1106 甲) left-leaf sender row & right-leaf dynamic counter receipt fields.
4. Rebuild hd-320 (邮件交寄单(收据) 62x127mm ruler-measured standalone leaf).
5. Fix hd-242 (旧版 邮 1106 甲) receipt_fee vs 回执费 collision.
"""
from pathlib import Path
import base64
import json
import re
import jsonschema

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
ATLAS = REPO / "atlas"
SCHEMA = jsonschema.Draft202012Validator(
    json.loads((REPO / "templates" / "cpform.schema.json").read_bytes())
)


def load_cpform(num: int) -> dict:
    return json.loads((ATLAS / f"{num:03}.cpform").read_bytes())


def save_cpform(num: int, doc: dict) -> None:
    SCHEMA.validate(doc)
    (ATLAS / f"{num:03}.cpform").write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf8"
    )
    print(f"OK hd-{num:03} validated & saved (paper={doc['paper']['width']}x{doc['paper']['height']})")


def scale_svg(b64_content: str, target_w: float, target_h: float, sx: float, sy: float) -> str:
    svg = base64.b64decode(b64_content).decode("utf8")
    m = re.match(r"^(<svg[^>]*>)(.*)(</svg>)\s*$", svg, re.S)
    assert m, "unexpected SVG structure"
    inner = m.group(2)
    tw = int(target_w) if abs(target_w - round(target_w)) < 1e-6 else target_w
    th = int(target_h) if abs(target_h - round(target_h)) < 1e-6 else target_h
    new_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}mm" height="{th}mm" '
        f'viewBox="0 0 {tw} {th}"><g transform="scale({sx} {sy})">{inner}</g></svg>'
    )
    return base64.b64encode(new_svg.encode("utf8")).decode("ascii")


def scale_layer(layer: list, sx: float, sy: float) -> None:
    for n in layer:
        x, y, w, h = n["box"]
        n["box"] = [
            round(x * sx, 3),
            round(y * sy, 3),
            round(w * sx, 3),
            round(h * sy, 3),
        ]
        if "size" in n:
            n["size"] = round(n["size"] * sy, 2)
        if "digit_pitch" in n:
            rot = n.get("rotation", 0)
            n["digit_pitch"] = round(n["digit_pitch"] * (sy if rot in (90, 270) else sx), 3)


def rescale_form(num: int, target_w: float, target_h: float) -> dict:
    doc = load_cpform(num)
    old_w = float(doc["paper"]["width"])
    old_h = float(doc["paper"]["height"])
    if abs(old_w - target_w) > 0.05 or abs(old_h - target_h) > 0.05:
        sx = target_w / old_w
        sy = target_h / old_h
        doc["blank_layer"]["content"] = scale_svg(
            doc["blank_layer"]["content"], target_w, target_h, sx, sy
        )
        scale_layer(doc["fill_layer"], sx, sy)
        if "counter" in doc:
            scale_layer(doc["counter"]["fill_layer"], sx, sy)
        if "back" in doc:
            doc["back"]["blank_layer"]["content"] = scale_svg(
                doc["back"]["blank_layer"]["content"], target_w, target_h, sx, sy
            )
            scale_layer(doc["back"]["fill_layer"], sx, sy)
        doc["paper"] = {"width": float(target_w), "height": float(target_h)}
        doc["recommended_paper_size_mm"] = {"width": float(target_w), "height": float(target_h)}
        print(f"Rescaled hd-{num:03}: {old_w}x{old_h} -> {target_w}x{target_h}")
    else:
        print(f"Skip rescale hd-{num:03}: already {old_w}x{old_h}")
    return doc


def polish_251() -> None:
    doc = rescale_form(251, 70.0, 110.0)
    c_fields = dict(doc["fields"])
    c_fields.update({
        "tracking_number": "函件号码 S10",
        "destination": "寄达国/地",
        "transport": "邮路标志（航空/水陆路）",
        "payment": "邮资方式（如自贴票）",
        "insured_fee": "保价费（元）",
        "weight": "重量（克）",
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    })
    check_boxes = {
        "gua_hao_251_006": [7.56, 29.56, 2.73, 2.68],
        "bao_jia_251_007": [7.56, 33.55, 2.73, 2.68],
        "xin_han_251_008": [7.56, 55.21, 2.73, 2.68],
        "yin_shua_pin_251_009": [21.81, 55.21, 2.73, 2.68],
        "xiao_bao_251_010": [39.31, 55.21, 2.73, 2.68],
        "mang_ren_du_wu_251_011": [7.56, 61.60, 2.73, 2.68],
        "yin_shua_pin_zhuan_dai_251_012": [28.11, 61.60, 2.73, 2.68],
        "hang_kong_251_013": [7.56, 82.23, 2.73, 2.68],
        "kuai_di_251_014": [26.46, 82.23, 2.73, 2.68],
    }
    new_layer = [
        {"type": "field", "field": "tracking_number", "box": [19.6, 37.1, 41.3, 3.8], "size": 2.15, "align": "center", "font": "Arial", "format": "s10", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "tracking_number", "box": [13.0, 41.1, 25.2, 2.9], "size": 2.1, "valign": "bottom", "font": "SimSun", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "destination", "box": [38.8, 41.1, 21.3, 2.9], "size": 2.1, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "transport", "box": [41.0, 65.3, 18.2, 3.2], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "bao_jia_jin_e_ren_min_bi_251_002", "box": [15.0, 74.2, 15.0, 2.9], "size": 2.0, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "te_bie_ti_kuan_quan_251_003", "box": [38.8, 74.2, 15.0, 2.9], "size": 2.0, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "payment", "box": [40.6, 82.1, 18.2, 2.9], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "zi_fei_251_004", "box": [23.4, 91.3, 16.1, 3.0], "size": 2.2, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "insured_fee", "box": [40.6, 91.3, 20.5, 3.0], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "weight", "box": [44.1, 96.5, 17.5, 2.9], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "shou_ji_ren_yuan_qian_ming_251_005", "box": [44.1, 100.5, 17.5, 3.0], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun"},
    ]
    for key, y in [("district", 12), ("branch", 15), ("serial_no", 18), ("counter_date", 21)]:
        new_layer.append({"type": "field", "field": key, "box": [3, y, 16, 2.2], "size": 2.0, "font": "SimSun", "stamp_param": True})
    for key, box in check_boxes.items():
        new_layer.append({"type": "check", "field": key, "box": box})
    doc["counter"] = {"fields": c_fields, "fill_layer": new_layer}
    save_cpform(251, doc)


def polish_026() -> None:
    doc = load_cpform(26)
    c_fields = {
        "recipient": "收件人",
        "recipient_phone": "收件人电话",
        "recipient_postcode": "收件人邮编",
        "recipient_company": "收件人单位",
        "recipient_address": "收件人地址",
        "sender": "寄件人",
        "sender_phone": "寄件人电话",
        "sender_postcode": "寄件人邮编",
        "sender_company": "寄件人单位",
        "sender_address": "寄件人地址",
        "service_express_parcel": "快递包裹",
        "service_parcel": "普通包裹",
        "service_ems": "标准特快",
        "return_to_sender": "退回寄件人",
        "abandon_item": "抛弃处理",
        "insured_yes": "保价",
        "insured_no": "不保价",
        "insured_value": "保价金额（元，不保价留空）",
        "insured_fee": "保价费（元，不保价留空）",
        "sender_signature": "寄件人签字",
        "contents": "内件名称及数量",
        "receipt_code": "邮件号码",
        "counter_service": "业务种类（如外埠普通包裹）",
        "volume": "计泡重量（克）",
        "receipt_weight": "计重重量（克）",
        "fee": "资费（元）",
        "receipt_fee": "总资费（元）",
        "payment": "付款后缀（如自贴票）",
        "receipt_date": "收寄日期",
        "service_qr": "微邮局二维码",
        "accepting_clerk": "收寄人",
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    }
    # Left leaf fields + stamp_param placeholders for right-leaf dynamic receipt renderer
    new_layer = [
        {"type": "field", "field": "recipient", "box": [30, 26.8, 58, 4.2], "size": 2.6, "font": "SimSun"},
        {"type": "field", "field": "recipient_phone", "box": [54, 30, 14, 4.0], "size": 2.6, "stamp_param": True, "font": "SimSun"},
        {"type": "field", "field": "recipient_postcode", "box": [77, 30, 10, 4.0], "size": 2.6, "stamp_param": True, "font": "SimSun"},
        {"type": "field", "field": "recipient_company", "box": [36, 43, 50, 6], "size": 3, "font": "SimSun"},
        {"type": "field", "field": "recipient_address", "box": [36, 56, 50, 10], "size": 2.8, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "field", "field": "sender", "box": [30, 78.8, 58, 4.2], "size": 2.6, "font": "SimSun"},
        {"type": "field", "field": "sender_phone", "box": [54, 82, 14, 4.0], "size": 2.6, "stamp_param": True, "font": "SimSun"},
        {"type": "field", "field": "sender_postcode", "box": [77, 82, 10, 4.0], "size": 2.6, "stamp_param": True, "font": "SimSun"},
        {"type": "field", "field": "sender_company", "box": [36, 95, 50, 6], "size": 3, "font": "SimSun"},
        {"type": "field", "field": "sender_address", "box": [36, 108, 50, 10], "size": 2.8, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "check", "field": "service_express_parcel", "box": [29.21, 20.36, 3.88, 3.88]},
        {"type": "check", "field": "service_parcel", "box": [49.71, 20.36, 3.88, 3.88]},
        {"type": "check", "field": "service_ems", "box": [70.21, 20.36, 3.88, 3.88]},
        {"type": "check", "field": "return_to_sender", "box": [89.06, 21.96, 3.88, 3.88]},
        {"type": "check", "field": "abandon_item", "box": [106.31, 21.96, 3.88, 3.88]},
        {"type": "check", "field": "insured_yes", "box": [104.96, 80.41, 3.88, 3.88]},
        {"type": "check", "field": "insured_no", "box": [113.01, 80.41, 3.88, 3.88]},
        {"type": "field", "field": "insured_value", "box": [103, 87, 15, 5], "size": 3.1, "font": "SimSun"},
        {"type": "field", "field": "sender_signature", "box": [98, 41, 23, 9], "size": 3.1, "font": "SimSun"},
        {"type": "field", "field": "contents", "box": [90, 60, 31, 16], "size": 3.1, "multiline": True, "valign": "top", "font": "SimSun"},
        {"type": "field", "field": "volume", "box": [15, 131, 29, 5], "size": 3, "font": "SimSun"},
        {"type": "field", "field": "receipt_weight", "box": [44, 131, 35, 5], "size": 3, "font": "SimSun"},
        {"type": "field", "field": "receipt_fee", "box": [79, 131, 26, 5], "size": 3, "font": "SimSun"},
        {"type": "field", "field": "payment", "box": [105, 131, 18, 5], "size": 3, "font": "SimSun"},
    ]
    # Right-leaf fields are rendered sequentially by renderParcelReceipt() in src/forms.cpp.
    # Register stamp_param placeholders so overlay/print validation sees all bound fields.
    right_params = [
        ("receipt_code", 19.0),
        ("counter_service", 22.5),
        ("fee", 26.0),
        ("insured_fee", 29.5),
        ("accepting_clerk", 33.0),
        ("district", 36.5),
        ("branch", 40.0),
        ("serial_no", 43.5),
        ("counter_date", 47.0),
    ]
    for key, y in right_params:
        new_layer.append({
            "type": "field", "field": key, "box": [130, y, 60, 3.0],
            "size": 2.6, "font": "SimSun", "stamp_param": True
        })
    doc["counter"] = {"fields": c_fields, "fill_layer": new_layer}
    save_cpform(26, doc)


def text_to_svg_path(text: str, font_path: str, size_mm: float, cx_mm: float, baseline_y_mm: float) -> str:
    from fontTools.ttLib import TTFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen

    font = TTFont(font_path, fontNumber=0)
    cmap = font.getBestCmap()
    glyf = font.getGlyphSet()
    hmtx = font["hmtx"]
    upm = float(font["head"].unitsPerEm)
    scale = size_mm / upm
    advances = [hmtx[cmap[ord(ch)]][0] for ch in text]
    total_w_mm = sum(advances) * scale
    x_cursor = cx_mm - total_w_mm * 0.5
    parts = []
    for ch, adv in zip(text, advances):
        gname = cmap[ord(ch)]
        svg_pen = SVGPathPen(glyf)
        tpen = TransformPen(svg_pen, (scale, 0, 0, -scale, x_cursor, baseline_y_mm))
        glyf[gname].draw(tpen)
        d = svg_pen.getCommands()
        if d:
            parts.append(d)
        x_cursor += adv * scale
    return " ".join(parts)


def polish_320() -> None:
    doc = load_cpform(320)
    doc["name"] = "邮 1106 甲 (收据联) 邮件交寄单(收据)（62×127mm 实测版）"
    doc["paper"] = {"width": 62.0, "height": 127.0}
    doc["recommended_paper_size_mm"] = {"width": 62.0, "height": 127.0}
    doc["paper_material"] = "白色薄型针打/收据纸（裁切单联 62×127mm）"
    doc["printer_type_hint"] = "针式/热敏收据打印机"
    doc["provenance"] = {
        "status": "user-original",
        "sources": ["实物直尺测量 62×127mm 与 4 张柜台机打实拍（PostGlass 0.9.38）"],
        "note": "依据邮 1106 甲 右侧撕离收据联实物测量（62×127mm）及 4 张真实柜台机打小票 1:1 复刻，不含顶部条码与底部二维码。",
    }
    title_d = text_to_svg_path("邮件交寄单(收据)", r"C:\Windows\Fonts\simhei.ttf", 4.4, 31.8, 9.8)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="62mm" height="127mm" viewBox="0 0 62 127">'
        '<rect x="0" y="0" width="62" height="127" fill="#ffffff"/>'
        '<g stroke="#222222" stroke-width="0.24" fill="none">'
        '<circle cx="1.05" cy="1.75" r="0.62"/>'
        '<circle cx="2.55" cy="1.75" r="0.62"/>'
        '<line x1="1.35" y1="2.25" x2="2.65" y2="4.45"/>'
        '<line x1="2.25" y1="2.25" x2="0.95" y2="4.45"/>'
        '</g>'
        '<line x1="1.8" y1="5.0" x2="1.8" y2="126.2" stroke="#444444" stroke-width="0.25" stroke-dasharray="1.3 1.1"/>'
        f'<path d="{title_d}" fill="#111111" stroke="none"/>'
        '</svg>'
    )
    doc["blank_layer"] = {
        "format": "svg",
        "content": base64.b64encode(svg.encode("utf8")).decode("ascii"),
    }
    fields = {
        "tracking_number": "邮件号码",
        "counter_service": "业务种类（如外埠普通包裹）",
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
        "insured_fee": "保价费（元，不保价留空）",
        "insured_value": "保价金额（元，不保价留空）",
        "receipt_fee": "总资费（元）",
        "payment": "付款后缀（如自贴票）",
        "receipt_date": "收寄日期",
        "service_qr": "微邮局二维码",
        "accepting_clerk": "收寄人",
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    }
    doc["fields"] = fields
    doc["fill_layer"] = [
        {"type": "field", "field": "tracking_number", "box": [5.0, 13.5, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "counter_service", "box": [5.0, 17.2, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "recipient", "box": [5.0, 21.0, 28.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "recipient_phone", "box": [33.5, 21.0, 25.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "recipient_address", "box": [5.0, 24.8, 53.5, 7.2], "size": 2.65, "multiline": True, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "sender", "box": [5.0, 32.5, 28.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "sender_phone", "box": [33.5, 32.5, 25.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "sender_address", "box": [5.0, 36.3, 53.5, 7.2], "size": 2.65, "multiline": True, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "contents", "box": [5.0, 44.0, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "volume", "box": [5.0, 47.8, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "receipt_weight", "box": [5.0, 51.6, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "fee", "box": [5.0, 55.4, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "insured_fee", "box": [5.0, 59.2, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "insured_value", "box": [5.0, 63.0, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "receipt_fee", "box": [5.0, 66.8, 36.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "payment", "box": [41.5, 66.8, 17.0, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
        {"type": "field", "field": "accepting_clerk", "box": [5.0, 102.0, 53.5, 3.4], "size": 2.65, "font": "SimSun", "valign": "top"},
    ]
    # Counter mode renders every line + centered Ø25mm postmark dynamically via renderParcelReceipt().
    c_layer = []
    y = 13.5
    for key in fields:
        c_layer.append({
            "type": "field", "field": key, "box": [5.0, round(y, 1), 53.5, 3.0],
            "size": 2.6, "font": "SimSun", "stamp_param": True
        })
        y += 3.5
    doc["counter"] = {"fields": dict(fields), "fill_layer": c_layer}
    save_cpform(320, doc)


def polish_242() -> None:
    doc = load_cpform(242)
    doc["counter"]["fields"]["hui_zhi_fei_242"] = "回执费（元）"
    changed = 0
    for n in doc["counter"]["fill_layer"]:
        bx, by, bw, bh = n["box"]
        if n.get("field") == "receipt_fee" and bx > 150 and 80 < by < 87:
            n["field"] = "hui_zhi_fei_242"
            changed += 1
    print(f"hd-242 fixed receipt_fee collision count={changed}")
    save_cpform(242, doc)


def main() -> None:
    targets = [
        (218, 125.0, 150.0),  # 邮 1125
        (220, 130.0, 75.0),   # 邮 1127
        (221, 215.0, 125.0),  # 邮 1128 (横向分户账 215x125)
        (222, 130.0, 95.0),   # 邮 1129
        (223, 110.0, 150.0),  # 邮 1130
        (224, 180.0, 150.0),  # 邮 1131 (横向清单 180x150)
        (209, 275.0, 195.0),  # 邮 1602
        (210, 150.0, 105.0),  # 邮 1608 长春版
        (111, 210.0, 148.0),  # UPU CP 72 Part 3
        (274, 68.0, 68.0),    # 邮 2608 / CN 15 现行白纸
    ]
    for num, tw, th in targets:
        doc = rescale_form(num, tw, th)
        save_cpform(num, doc)
    polish_251()
    polish_026()
    polish_320()
    polish_242()
    print("ALL 0.9.38 TEMPLATE UPDATES COMPLETE.")


if __name__ == "__main__":
    main()
