"""PostGlass 0.9.36 template polish matching real 邮 2102 photo (airmail) & video (surface mail) 1:1."""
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
    c_fields.update({
        "district": "电子日戳区划",
        "branch": "收寄局简称",
        "serial_no": "日戳序号",
        "counter_date": "收寄时间 YYYY.MM.DD.HH",
    })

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
        # Number-only peel-off lower stub sticker directly ABOVE the No. line (over 贴挂号条码标签下联)
        {"type": "field", "field": "tracking_number", "box": [28.0, 54.0, 59.0, 5.4], "size": 3.0, "align": "center", "font": "Arial", "format": "s10", "postal_rule": "cn04-s10"},
        # Machine-printed code + destination on the No. underline (y=64.2) right below the stub
        {"type": "field", "field": "tracking_number", "box": [18.5, 59.8, 36.0, 4.2], "size": 3.0, "valign": "bottom", "font": "SimSun", "postal_rule": "cn04-s10"},
        {"type": "field", "field": "destination", "box": [55.5, 59.8, 30.4, 4.2], "size": 3.0, "valign": "bottom", "font": "SimSun"},
        # Transport method (航空 / 水陆路 / 空运水陆路) directly below framed [信函 / Letter] box and above 特别提款权
        {"type": "field", "field": "transport", "box": [58.5, 95.0, 26.0, 4.6], "size": 2.9, "align": "center", "valign": "bottom", "font": "SimSun"},
        # Insured value & SDR
        {"type": "field", "field": "bao_jia_jin_e_ren_min_bi_248_002", "box": [21.5, 108.0, 21.4, 4.2], "size": 2.9, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "te_bie_ti_kuan_quan_248_003", "box": [55.5, 108.0, 21.4, 4.2], "size": 2.9, "align": "center", "valign": "bottom", "font": "SimSun"},
        # Payment method (自贴票 / 现结)
        {"type": "field", "field": "payment", "box": [58.0, 119.4, 26.0, 4.2], "size": 2.9, "valign": "bottom", "font": "SimSun"},
        # Postage + insured fee aligned horizontally on Taxe percue line (y=137.5)
        {"type": "field", "field": "zi_fei_248_004", "box": [33.5, 132.8, 23.0, 4.4], "size": 3.1, "align": "center", "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "insured_fee", "box": [58.0, 132.8, 29.0, 4.4], "size": 2.8, "valign": "bottom", "font": "SimSun"},
        # Weight & clerk signature cleanly stacked at bottom right
        {"type": "field", "field": "weight", "box": [63.0, 140.4, 25.0, 4.2], "size": 2.8, "valign": "bottom", "font": "SimSun"},
        {"type": "field", "field": "shou_ji_ren_yuan_qian_ming_248_005", "box": [63.0, 146.2, 25.0, 4.4], "size": 3.0, "align": "center", "valign": "bottom", "font": "SimSun"},
    ]
    for key, y in [("district", 18), ("branch", 21), ("serial_no", 24), ("counter_date", 27)]:
        new_layer.append({"type": "field", "field": key, "box": [4, y, 22, 3], "size": 3.0, "font": "SimSun", "stamp_param": True})
    for key, box in check_boxes.items():
        new_layer.append({"type": "check", "field": key, "box": box})

    doc["counter"] = {"fields": c_fields, "fill_layer": new_layer}
    save_cpform(num, doc)


if __name__ == "__main__":
    polish_2102(248)
    polish_2102(317)
    print("All 0.9.36 template updates complete.")
