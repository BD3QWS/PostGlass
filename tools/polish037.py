"""PostGlass 0.9.37 idempotent script: rescale 邮 2102 (hd-248 & hd-317) to official physical size 70 x 110 mm."""
from pathlib import Path
import base64
import json
import re
import jsonschema

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
ATLAS = REPO / "atlas"
SCHEMA = jsonschema.Draft202012Validator(json.loads((REPO / "templates" / "cpform.schema.json").read_bytes()))


def load_cpform(num: int) -> dict:
    return json.loads((ATLAS / f"{num:03}.cpform").read_bytes())


def save_cpform(num: int, doc: dict) -> None:
    SCHEMA.validate(doc)
    (ATLAS / f"{num:03}.cpform").write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf8"
    )
    print(f"OK hd-{num:03} validated & saved (paper={doc['paper']})")


def scale_svg_to_70x110(b64_content: str, sx: float, sy: float) -> str:
    svg = base64.b64decode(b64_content).decode("utf8")
    m = re.match(r"^(<svg[^>]*>)(.*)(</svg>)\s*$", svg, re.S)
    assert m, "unexpected SVG structure"
    inner = m.group(2)
    new_svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="70mm" height="110mm" viewBox="0 0 70 110"><g transform="scale({sx} {sy})">{inner}</g></svg>'
    return base64.b64encode(new_svg.encode("utf8")).decode("ascii")


def scale_layer(layer: list, sx: float, sy: float) -> None:
    for n in layer:
        x, y, w, h = n["box"]
        n["box"] = [round(x * sx, 3), round(y * sy, 3), round(w * sx, 3), round(h * sy, 3)]
        if "size" in n:
            n["size"] = round(n["size"] * sy, 2)


def polish_2102(num: int) -> None:
    doc = load_cpform(num)
    old_w = float(doc["paper"]["width"])
    old_h = float(doc["paper"]["height"])
    if abs(old_w - 70.0) > 0.05 or abs(old_h - 110.0) > 0.05:
        sx = 70.0 / old_w
        sy = 110.0 / old_h
        doc["blank_layer"]["content"] = scale_svg_to_70x110(doc["blank_layer"]["content"], sx, sy)
        scale_layer(doc["fill_layer"], sx, sy)
        if "back" in doc:
            doc["back"]["blank_layer"]["content"] = scale_svg_to_70x110(doc["back"]["blank_layer"]["content"], sx, sy)
            scale_layer(doc["back"]["fill_layer"], sx, sy)
        doc["paper"] = {"width": 70.0, "height": 110.0}
        doc["recommended_paper_size_mm"] = {"width": 70.0, "height": 110.0}

    c_fields = dict(doc["counter"]["fields"])
    c_fields["tracking_number"] = "函件号码 S10"
    c_fields.update({
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    })

    check_boxes = {
        "gua_hao_248_006": [7.56, 29.56, 2.73, 2.68],
        "bao_jia_248_007": [7.56, 33.55, 2.73, 2.68],
        "xin_han_248_008": [7.56, 55.21, 2.73, 2.68],
        "yin_shua_pin_248_009": [21.81, 55.21, 2.73, 2.68],
        "xiao_bao_248_010": [39.31, 55.21, 2.73, 2.68],
        "mang_ren_du_wu_248_011": [7.56, 61.60, 2.73, 2.68],
        "yin_shua_pin_zhuan_dai_248_012": [28.11, 61.60, 2.73, 2.68],
        "hang_kong_248_013": [7.56, 82.23, 2.73, 2.68],
        "kuai_di_248_014": [26.46, 82.23, 2.73, 2.68],
    }

    new_layer = [
        {"type": "field", "field": "tracking_number", "box": [19.6, 37.1, 41.3, 3.8], "size": 2.15, "align": "center", "font": "Arial", "format": "s10", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "tracking_number", "box": [13.0, 41.1, 25.2, 2.9], "size": 2.1, "valign": "bottom", "font": "SimSun", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "destination", "box": [38.8, 41.1, 21.3, 2.9], "size": 2.1, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "transport", "box": [41.0, 65.3, 18.2, 3.2], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "bao_jia_jin_e_ren_min_bi_248_002", "box": [15.0, 74.2, 15.0, 2.9], "size": 2.0, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "te_bie_ti_kuan_quan_248_003", "box": [38.8, 74.2, 15.0, 2.9], "size": 2.0, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "payment", "box": [40.6, 82.1, 18.2, 2.9], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "zi_fei_248_004", "box": [23.4, 91.3, 16.1, 3.0], "size": 2.2, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "insured_fee", "box": [40.6, 91.3, 20.5, 3.0], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "weight", "box": [44.1, 96.5, 17.5, 2.9], "size": 2.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "shou_ji_ren_yuan_qian_ming_248_005", "box": [44.1, 100.5, 17.5, 3.0], "size": 2.1, "align": "center", "valign": "bottom", "font": "SimSun"},
    ]
    for key, y in [("district", 12), ("branch", 15), ("serial_no", 18), ("counter_date", 21)]:
        new_layer.append({"type": "field", "field": key, "box": [3, y, 16, 2.2], "size": 2.0, "font": "SimSun", "stamp_param": True})
    for key, box in check_boxes.items():
        new_layer.append({"type": "check", "field": key, "box": box})

    doc["counter"] = {"fields": c_fields, "fill_layer": new_layer}
    save_cpform(num, doc)


if __name__ == "__main__":
    polish_2102(248)
    polish_2102(317)
    print("All 0.9.37 template updates complete.")
