"""Verify PostGlass 0.9.34 counter-print polish, barcodes, layers, and blue-box separation."""
from pathlib import Path
import json
import pymupdf as pdf
import numpy as np
import zxingcpp
import jsonschema
from PIL import Image, ImageDraw, ImageFont

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
P = REPO / "out" / "qa034"
FONT_PATH = "C:/Windows/Fonts/msyh.ttc"


def page_img(name: str, dpi: int = 300) -> Image.Image:
    doc = pdf.open(P / (name + ".pdf"))
    assert len(doc) == 1 and not doc[0].get_images(), f"{name}: expected 1 pure vector page"
    px = doc[0].get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", (px.width, px.height), px.samples)
    doc.close()
    return img


def make_grid(name: str, items, w: int, h: int, cols: int) -> None:
    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", ((w + 32) * cols, (h + 90) * rows), "#e8efef")
    draw = ImageDraw.Draw(out)
    font = ImageFont.truetype(FONT_PATH, 29)
    for i, (label, img) in enumerate(items):
        im = page_img(img) if isinstance(img, str) else img.copy()
        x = (i % cols) * (w + 32) + 16
        y = (i // cols) * (h + 90)
        draw.text((x, y + 14), label, font=font, fill="#10382f")
        im.thumbnail((w, h), Image.Resampling.LANCZOS)
        out.paste(im, (x + (w - im.width) // 2, y + 64 + (h - im.height) // 2))
    out.save(P / (name + ".png"))


def check_overlaps_248() -> dict:
    d = json.loads((REPO / "atlas" / "248.cpform").read_bytes())
    target_keys = [
        "payment",
        "insured_fee",
        "weight",
        "zi_fei_248_004",
        "shou_ji_ren_yuan_qian_ming_248_005",
    ]
    boxes = {}
    bc_box = None
    for n in d["counter"]["fill_layer"]:
        k = n.get("field")
        if n.get("type") == "barcode" and k == "tracking_number":
            bc_box = n["box"]
        elif n.get("type") == "field" and k in target_keys:
            boxes[k] = n["box"]
    assert bc_box is not None, "missing hd-248 bottom barcode"
    all_check = dict(boxes)
    all_check["bottom_barcode"] = bc_box

    def overlaps(a, b):
        return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])

    names = list(all_check.keys())
    found = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if overlaps(all_check[names[i]], all_check[names[j]]):
                found.append((names[i], names[j], all_check[names[i]], all_check[names[j]]))
    assert not found, f"hd-248 counter boxes overlap: {found}"
    assert bc_box[1] + bc_box[3] <= d["paper"]["height"] - 2.0, f"barcode bottom margin < 2mm: {bc_box}"

    # Render blue-box proof image (dpi=300)
    im = page_img("248-full", dpi=300).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    s = 300.0 / 25.4
    for n in d["counter"]["fill_layer"]:
        if n.get("stamp_param"):
            continue
        x, y, w, h = n["box"]
        col = (0, 120, 210, 42) if n.get("field") in all_check or n.get("type") == "barcode" else (0, 160, 120, 26)
        bd = (0, 100, 190, 230) if n.get("field") in all_check or n.get("type") == "barcode" else (0, 130, 100, 170)
        draw.rectangle([round(x * s), round(y * s), round((x + w) * s), round((y + h) * s)], fill=col, outline=bd, width=3)
    out = Image.alpha_composite(im, ov).convert("RGB")
    out.save(P / "248-blueboxes.png")
    return {"checked_boxes": all_check, "overlaps": found, "bottom_margin_mm": round(d["paper"]["height"] - (bc_box[1] + bc_box[3]), 2)}


def check_layers() -> dict:
    report = {}
    for file in sorted(P.glob("???-overlay.pdf")):
        k = file.name[:3]
        paper = json.loads((REPO / "atlas" / f"{k}.cpform").read_bytes())["paper"]
        planes = []
        for style in ("blank", "overlay", "full"):
            with pdf.open(P / f"{k}-{style}.pdf") as doc:
                pg = doc[0]
                assert len(doc) == 1 and not pg.get_images() and pg.get_drawings()
                assert abs(pg.rect.width * 25.4 / 72 - paper["width"]) < 0.02, (k, style, pg.rect.width * 25.4 / 72, paper["width"])
                assert abs(pg.rect.height * 25.4 / 72 - paper["height"]) < 0.02, (k, style, pg.rect.height * 25.4 / 72, paper["height"])
                px = pg.get_pixmap(dpi=180)
                planes.append(np.frombuffer(px.samples, dtype=np.uint8).reshape(px.height, px.width, 3).min(2) < 150)
        a, b, c = planes
        missing = (c & ~(a | b)).sum()
        report[k] = dict(
            blank=int(a.sum()),
            overlay=int(b.sum()),
            full=int(c.sum()),
            new_pixels=int((b & ~a).sum()),
            intersection=int((a & b).sum()),
            unexplained=int(missing),
        )
        assert (b & ~a).sum() > 60 and missing < 0.005 * c.sum(), (k, report[k])
    (P / "layers.json").write_text(json.dumps(report, indent=2), "utf8")
    return report


def main() -> None:
    schema = jsonschema.Draft202012Validator(json.loads((REPO / "templates" / "cpform.schema.json").read_bytes()))
    for num in (18, 20, 22, 26, 248, 290, 317, 318, 319, 320):
        schema.validate(json.loads((REPO / "atlas" / f"{num:03}.cpform").read_bytes()))

    # Proof grids
    make_grid(
        "you2102-compare",
        [
            ("新版绿墨 · 正面", "248-blank"),
            ("新版绿墨 · 背面", "248-back"),
            ("机打 · 含HRI与留白", "248-full"),
            ("老版黑墨 · 正面", "317-blank"),
            ("微偏 · 星号(*Lettre/*Avion)", "248-star"),
            ("隐藏底边条码下联", "248-nobarcode"),
        ],
        1010,
        1616,
        3,
    )

    blue = page_img("290-blank")
    draw = ImageDraw.Draw(blue, "RGBA")
    for n in json.loads((REPO / "atlas" / "290.cpform").read_bytes())["fill_layer"]:
        x, y, w, h = n["box"]
        draw.rectangle([round(z * 300 / 25.4) for z in (x, y, x + w, y + h)], fill=(0, 130, 230, 30), outline=(0, 120, 190, 220), width=3)
    make_grid(
        "hd290-clean",
        [
            ("清除后 · 空白原件", "290-blank"),
            ("字段范围 · 门牌整行 118 mm", blue),
            ("独立图层 · 信函与盲人邮件", "290-full"),
            ("业务副戳 · 六款三色留白加宽", "290-all"),
        ],
        1450,
        1020,
        2,
    )

    make_grid(
        "counter-print-proof",
        [
            ("邮 1101 甲 · 单侧条码号", "018-full"),
            ("邮 1101 · 热敏单侧条码号", "318-full"),
            ("邮 1106 甲 · 收件行居中对齐", "026-full"),
            ("邮 2102 · 仅机打油墨(含HRI)", "248-overlay"),
            ("汇兑 · 测试数据", "188-full"),
            ("邮 1106 · 纵向热敏包裹小票", "320-full"),
        ],
        1180,
        1320,
        3,
    )

    # Barcode decode assertions
    codes = {}
    for k in ["018", "020", "022", "248", "317", "318", "319", "320"]:
        for mode in ("overlay", "full"):
            key = f"{k}-{mode}"
            vals = [s.text for s in zxingcpp.read_barcodes(np.asarray(page_img(key)))]
            print(key, vals)
            assert vals, f"no barcode decoded in {key}"
            if k in ("318", "320"):
                assert len(vals) >= 2, f"expected barcode + QR in {key}, got {vals}"
            if k in ("248", "317"):
                assert "RD893919020CN" in vals, f"expected RD893919020CN in {key}, got {vals}"
            codes[key] = vals

    nobc = [s.text for s in zxingcpp.read_barcodes(np.asarray(page_img("248-nobarcode")))]
    print("248-nobarcode", nobc)
    assert nobc == [], f"expected 0 barcodes in 248-nobarcode, got {nobc}"
    codes["248-nobarcode"] = nobc

    # Check 018/020/022/318 have no duplicate right-side tracking number box
    dup_check = {}
    for num, thresh in [(18, 85), (20, 85), (22, 85), (318, 70)]:
        d = json.loads((REPO / "atlas" / f"{num:03}.cpform").read_bytes())
        right_hits = [
            n for layer in (d["fill_layer"], d["counter"]["fill_layer"])
            for n in layer if n.get("type") == "field" and n.get("field") == "tracking_number" and n["box"][0] > thresh
        ]
        assert not right_hits, f"hd-{num:03} still has right-side tracking_number: {right_hits}"
        dup_check[f"hd-{num:03}"] = "single-left-only"

    overlap_report = check_overlaps_248()
    layers_report = check_layers()
    report = {
        "version": "0.9.34",
        "codes": codes,
        "vertical_barcode_numbers": dup_check,
        "hd248_blueboxes": overlap_report,
        "layers_count": len(layers_report),
    }
    (P / "counter-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    print("VERIFY_COUNTER034 PASS")


if __name__ == "__main__":
    main()
