"""Verify PostGlass 0.9.35: authentic 邮 2102 peel-off stub, centered * default, baseline alignment, 9 framed stamps."""
from pathlib import Path
import json
import pymupdf as pdf
import numpy as np
import zxingcpp
import jsonschema
from PIL import Image, ImageDraw, ImageFont

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
P = REPO / "out" / "qa035"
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
    layer = d["counter"]["fill_layer"]
    # Check pairwise overlap among all non-overlapping counter fields
    boxes = {}
    for n in layer:
        k = n.get("field")
        name = f"{k}_stub" if (k == "tracking_number" and n["box"][1] > 140) else k
        if n["type"] == "check":
            continue
        boxes[name] = n["box"]

    def overlaps(a, b):
        return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])

    names = list(boxes.keys())
    found = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if overlaps(boxes[names[i]], boxes[names[j]]):
                found.append((names[i], names[j], boxes[names[i]], boxes[names[j]]))
    assert not found, f"hd-248 counter boxes overlap: {found}"

    stub = boxes["tracking_number_stub"]
    assert stub[1] + stub[3] <= d["paper"]["height"] - 2.0, f"stub bottom margin < 2mm: {stub}"

    im = page_img("248-full", dpi=300).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    s = 300.0 / 25.4
    for n in layer:
        x, y, w, h = n["box"]
        col = (0, 120, 210, 38) if n["type"] == "field" else (210, 110, 0, 32)
        bd = (0, 100, 190, 220) if n["type"] == "field" else (190, 90, 0, 220)
        draw.rectangle([round(x * s), round(y * s), round((x + w) * s), round((y + h) * s)], fill=col, outline=bd, width=2)
    out = Image.alpha_composite(im, ov).convert("RGB")
    out.save(P / "248-blueboxes.png")
    return {"checked_boxes": boxes, "overlaps": found, "stub_bottom_margin_mm": round(d["paper"]["height"] - (stub[1] + stub[3]), 2)}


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
                assert abs(pg.rect.width * 25.4 / 72 - paper["width"]) < 0.02
                assert abs(pg.rect.height * 25.4 / 72 - paper["height"]) < 0.02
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

    make_grid(
        "you2102-compare",
        [
            ("新版绿墨 · 正面", "248-blank"),
            ("新版绿墨 · 机打星号+号码下联", "248-full"),
            ("老版黑墨 · 机打星号+号码下联", "317-full"),
            ("微偏模式 · 基线对齐检查", "248-shift"),
            ("可选 · 手画对勾模式", "248-check"),
            ("隐藏号码下联贴纸", "248-nobarcode"),
        ],
        1010,
        1616,
        3,
    )

    # High-res zoom crop (x=5..98mm, y=40..159mm) of 248-full & 248-framed side-by-side
    s = 400.0 / 25.4
    crop_box = (int(5 * s), int(40 * s), int(98 * s), int(159 * s))
    z_full = page_img("248-full", dpi=400).crop(crop_box)
    z_shift = page_img("248-shift", dpi=400).crop(crop_box)
    z_framed = page_img("248-framed", dpi=400).crop(crop_box)
    make_grid("248-zoom", [("默认机打星号+下联(400dpi)", z_full), ("微偏模式(400dpi)", z_shift), ("加填航空框(400dpi)", z_framed)], 1100, 1450, 3)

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
            ("业务副戳 · 九款三色(含挂号/保价/航空)", "290-all"),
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
            ("邮 2102 · 仅机打油墨(含下联)", "248-overlay"),
            ("汇兑 · 测试数据", "188-full"),
            ("邮 1106 · 纵向热敏包裹小票", "320-full"),
        ],
        1180,
        1320,
        3,
    )

    # Barcodes on real barcode forms must ALL decode
    codes = {}
    for k in ["018", "020", "022", "318", "319", "320"]:
        for mode in ("overlay", "full"):
            key = f"{k}-{mode}"
            vals = [s.text for s in zxingcpp.read_barcodes(np.asarray(page_img(key)))]
            print(key, vals)
            assert vals, f"no barcode decoded in {key}"
            if k in ("318", "320"):
                assert len(vals) >= 2, f"expected barcode + QR in {key}, got {vals}"
            codes[key] = vals

    # 邮 2102 MUST have ZERO scannable barcodes (number-only peel-off stub!)
    for key in ["248-full", "248-overlay", "248-shift", "248-check", "248-nobarcode", "317-full", "317-overlay"]:
        vals = [s.text for s in zxingcpp.read_barcodes(np.asarray(page_img(key)))]
        print(key, vals)
        assert vals == [], f"{key} must NOT contain scannable barcodes, got {vals}"
        codes[key] = vals

    # Verify 248-full vs 248-nobarcode differ specifically in the bottom peel-off stub band (y=150..157mm)
    a = np.asarray(page_img("248-full", dpi=254))
    b = np.asarray(page_img("248-nobarcode", dpi=254))
    diff = (np.abs(a.astype(int) - b.astype(int)).max(2) > 20)
    stub_diff = int(diff[1500:1570, 350:920].sum())
    other_diff = int(diff.sum() - stub_diff)
    print(f"248-full vs 248-nobarcode diff pixels: stub_band={stub_diff}, outside={other_diff}")
    assert stub_diff > 500 and other_diff == 0, (stub_diff, other_diff)

    overlap_report = check_overlaps_248()
    layers_report = check_layers()
    report = {
        "version": "0.9.35",
        "codes": codes,
        "stub_toggle_diff": {"stub_band": stub_diff, "outside": other_diff},
        "hd248_blueboxes": overlap_report,
        "layers_count": len(layers_report),
    }
    (P / "counter-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    print("VERIFY_COUNTER035 PASS")


if __name__ == "__main__":
    main()
