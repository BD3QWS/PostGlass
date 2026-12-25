"""Fix 邮 1101 甲/乙/丙 (hd-018, hd-020, hd-022) dual-side vertical tracking numbers flanking the barcode.
Matches official 《国内邮件处理规则（试行）2021》 appendix P206-208:
- Left vertical number (receipt stub):  x = 67.5..71.5 mm
- Center vertical Code 128 barcode:     x = 72.5..88.8 mm (width 16.3 mm)
- Right vertical number (label sticker): x = 89.6..93.6 mm (clear of right color bar at 94.5..100.0 mm)
"""
from pathlib import Path
import json

ATLAS = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印\atlas")

SPECS = [
    (18, 47.57, "letter", True),
    (20, 63.50, "print", True),
    (22, 63.50, "appointment", False),
]


def rebuild_layer(nodes: list[dict], height: float, rule: str, use_dom_reg: bool, is_counter: bool) -> list[dict]:
    kept = [n for n in nodes if not (n.get("field") == "tracking_number" and n.get("type") in ("barcode", "field"))]
    span = round(height - 4.0, 2)
    font_size = 2.85 if height > 55 else 2.75

    left_num = {
        "type": "field",
        "field": "tracking_number",
        "box": [67.5, 2.0, 4.0, span],
        "rotation": 270,
        "align": "center",
        "size": font_size,
        "font": "Arial",
        "bold": True,
        "postal_rule": rule,
    }
    barcode = {
        "type": "barcode",
        "field": "tracking_number",
        "box": [72.5, 2.0, 16.3, span],
        "symbology": "code128",
        "encoding": "raw",
        "humanReadable": False,
        "minModule": 0.14,
        "rotation": 270,
        "postal_rule": rule,
    }
    right_num = {
        "type": "field",
        "field": "tracking_number",
        "box": [89.6, 2.0, 4.0, span],
        "rotation": 270,
        "align": "center",
        "size": font_size,
        "font": "Arial",
        "bold": True,
        "postal_rule": rule,
    }
    if use_dom_reg:
        left_num["format"] = "domestic-reg"
        right_num["format"] = "domestic-reg"
    return [barcode, left_num, right_num] + kept


def main() -> None:
    for num, h, rule, use_dom_reg in SPECS:
        path = ATLAS / f"{num:03}.cpform"
        doc = json.loads(path.read_bytes())
        doc["fill_layer"] = rebuild_layer(doc["fill_layer"], h, rule, use_dom_reg, False)
        if "counter" in doc:
            doc["counter"]["fill_layer"] = rebuild_layer(doc["counter"]["fill_layer"], h, rule, use_dom_reg, True)
        path.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
        print(f"OK {path.name} ({doc['id']}): barcode=[72.5..88.8], left=[67.5..71.5], right=[89.6..93.6], H={h}")


if __name__ == "__main__":
    main()
