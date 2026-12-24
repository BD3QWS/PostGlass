"""PostGlass 0.9.35 template polish for authentic 邮 2102 (hd-248 green / hd-317 black)."""
from pathlib import Path
import json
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
    print(f"OK hd-{num:03} validated & saved")


def polish_2102(num: int) -> None:
    doc = load_cpform(num)
    c_fields = dict(doc["counter"]["fields"])
    c_fields["tracking_number"] = "函件号码 S10"

    check_boxes = {
        "gua_hao_248_006": [10.80, 43.00, 3.9, 3.9],
        "bao_jia_248_007": [10.80, 48.80, 3.9, 3.9],
        "xin_han_248_008": [10.80, 80.30, 3.9, 3.9],
        "yin_shua_pin_248_009": [31.15, 80.30, 3.9, 3.9],
        "xiao_bao_248_010": [56.15, 80.30, 3.9, 3.9],
        "mang_ren_du_wu_248_011": [10.80, 89.60, 3.9, 3.9],
        "yin_shua_pin_zhuan_dai_248_012": [40.15, 89.60, 3.9, 3.9],
        "hang_kong_248_013": [10.80, 119.60, 3.9, 3.9],
        "kuai_di_248_014": [37.80, 119.60, 3.9, 3.9],
    }

    new_layer = [
        {"type": "field", "field": "tracking_number", "box": [18.5, 59.6, 36.0, 4.4], "size": 3.1, "valign": "bottom", "font": "SimSun", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "destination", "box": [55.5, 59.6, 30.4, 4.4], "size": 3.0, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "bao_jia_jin_e_ren_min_bi_248_002", "box": [21.5, 108.0, 21.4, 4.2], "size": 2.9, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "te_bie_ti_kuan_quan_248_003", "box": [55.5, 108.0, 21.4, 4.2], "size": 2.9, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "transport", "box": [60.0, 94.5, 24.0, 5.2], "size": 2.8, "align": "center", "font": "SimSun"},
        {"type": "field", "field": "payment", "box": [58.0, 119.6, 24.0, 4.0], "size": 2.9, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "zi_fei_248_004", "box": [33.5, 132.8, 23.0, 4.4], "size": 3.2, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "insured_fee", "box": [58.0, 133.0, 28.0, 4.2], "size": 2.8, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "weight", "box": [63.0, 138.8, 25.0, 3.8], "size": 2.8, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "shou_ji_ren_yuan_qian_ming_248_005", "box": [63.0, 143.4, 25.0, 4.2], "size": 3.0, "align": "center", "valign": "bottom", "font": "SimSun"},
        # Number-only peel-off lower stub sticker (no scannable barcode bars on receipt!)
        {"type": "field", "field": "tracking_number", "box": [35.0, 150.2, 57.0, 6.0], "size": 3.1, "align": "center", "font": "Arial", "format": "s10", "postal_rule": "cn04-s10"},
    ]
    for key, box in check_boxes.items():
        new_layer.append({"type": "check", "field": key, "box": box})

    doc["counter"] = {"fields": c_fields, "fill_layer": new_layer}
    save_cpform(num, doc)


if __name__ == "__main__":
    polish_2102(248)
    polish_2102(317)
    print("All 0.9.35 template updates complete.")
