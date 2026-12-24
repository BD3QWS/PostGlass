"""PostGlass 0.9.38 verification script:
1. Checks physical PDF page dimensions (mm) of all 12 rescaled/rebuilt forms (< 0.05 mm error).
2. Measures electronic circular postmark outer diameter (mm) on hd-026 right leaf and hd-320 (target: 24.5..25.3 mm).
3. Verifies barcodes on hd-018, hd-020, hd-022, hd-318, hd-319 decode via zxingcpp.
4. Renders 400 DPI PNG proof images for visual inspection via read_file.
"""
from pathlib import Path
import sys
import numpy as np
import pymupdf
import zxingcpp
from PIL import Image

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
QA = REPO / "out" / "qa038"
PT_TO_MM = 25.4 / 72.0

EXPECTED_SIZES = {
    "251": (70.0, 110.0),
    "320": (62.0, 127.0),
    "218": (125.0, 150.0),
    "220": (130.0, 75.0),
    "221": (215.0, 125.0),
    "222": (130.0, 95.0),
    "223": (110.0, 150.0),
    "224": (180.0, 150.0),
    "209": (275.0, 195.0),
    "210": (150.0, 105.0),
    "111": (210.0, 148.0),
    "274": (68.0, 68.0),
    "026": (200.0, 140.0),
    "242": (200.0, 110.0),
}

EXPECTED_BARCODES = {
    "018-full.pdf": "XA12345678511",
    "020-full.pdf": "SA12345678511",
    "022-full.pdf": "8812345678901",
    "318-full.pdf": "XA12345678511",
    "319-full.pdf": "8812345678901",
}


def check_sizes() -> bool:
    ok = True
    print("=== 1. PHYSICAL PDF SIZE CHECK (< 0.05 mm) ===")
    for key, (ew, eh) in EXPECTED_SIZES.items():
        p = QA / f"{key}-blank.pdf"
        if not p.exists():
            print(f"  MISSING {p.name}")
            ok = False
            continue
        doc = pymupdf.open(p)
        r = doc[0].rect
        aw, ah = r.width * PT_TO_MM, r.height * PT_TO_MM
        doc.close()
        dw, dh = abs(aw - ew), abs(ah - eh)
        status = "OK" if (dw < 0.05 and dh < 0.05) else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"  [{status}] hd-{key}: {aw:.2f} x {ah:.2f} mm (expected {ew:.1f} x {eh:.1f} mm)")
    return ok


def measure_postmark(pdf_path: Path, x0_mm: float, y0_mm: float, x1_mm: float, y1_mm: float) -> tuple[float, float]:
    dpi = 400
    px_per_mm = dpi / 25.4
    doc = pymupdf.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=dpi)
    im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    arr = np.array(im).mean(axis=2)
    rx0, ry0 = max(0, int(x0_mm * px_per_mm)), max(0, int(y0_mm * px_per_mm))
    rx1, ry1 = min(arr.shape[1], int(x1_mm * px_per_mm)), min(arr.shape[0], int(y1_mm * px_per_mm))
    sub = arr[ry0:ry1, rx0:rx1] < 120
    # Find largest connected component or circle bounds by row/col ink count near rim
    # Better: use cv2 HoughCircles or bounding box of largest external contour
    import cv2
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(sub.astype(np.uint8), connectivity=8)
    best_w = best_h = 0.0
    best_area = 0
    for lbl in range(1, num_labels):
        cw = stats[lbl, cv2.CC_STAT_WIDTH]
        ch = stats[lbl, cv2.CC_STAT_HEIGHT]
        # Circular rim is roughly square and > 20mm
        if cw > 20 * px_per_mm and ch > 20 * px_per_mm and abs(cw - ch) < 2.0 * px_per_mm:
            area = cw * ch
            if area > best_area:
                best_area = area
                best_w = cw / px_per_mm
                best_h = ch / px_per_mm
    return best_w, best_h


def check_postmarks() -> bool:
    ok = True
    print("\n=== 2. ELECTRONIC POSTMARK Ø25.0 MM CHECK (24.5..25.3 mm) ===")
    checks = [
        ("026-full.pdf", 140.0, 55.0, 185.0, 115.0),
        ("026-insured.pdf", 140.0, 60.0, 185.0, 120.0),
        ("320-full.pdf", 10.0, 55.0, 55.0, 110.0),
        ("320-insured.pdf", 10.0, 60.0, 55.0, 115.0),
    ]
    for name, x0, y0, x1, y1 in checks:
        w, h = measure_postmark(QA / name, x0, y0, x1, y1)
        pass_ok = (24.5 <= w <= 25.3) and (24.5 <= h <= 25.3)
        if not pass_ok:
            ok = False
        print(f"  [{'OK' if pass_ok else 'FAIL'}] {name}: {w:.2f} x {h:.2f} mm")
    return ok


def check_barcodes() -> bool:
    ok = True
    print("\n=== 3. BARCODE DECODE CHECK (zxingcpp) ===")
    for name, expected in EXPECTED_BARCODES.items():
        p = QA / name
        doc = pymupdf.open(p)
        pix = doc[0].get_pixmap(dpi=400)
        im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        results = zxingcpp.read_barcodes(im)
        texts = [r.text for r in results]
        hit = expected in texts
        if not hit:
            ok = False
        print(f"  [{'OK' if hit else 'FAIL'}] {name}: decoded={texts} (expected {expected})")
    return ok


def render_proofs() -> None:
    print("\n=== 4. RENDERING 400 DPI PNG PROOFS ===")
    targets = [
        "026-full.pdf",
        "026-insured.pdf",
        "320-full.pdf",
        "320-insured.pdf",
        "251-full.pdf",
        "242-full.pdf",
        "020-full.pdf",
        "022-full.pdf",
        "318-full.pdf",
        "290-all.pdf",
    ]
    for name in targets:
        p = QA / name
        if not p.exists():
            print(f"  MISSING {name}")
            continue
        doc = pymupdf.open(p)
        pix = doc[0].get_pixmap(dpi=400)
        out = QA / name.replace(".pdf", ".png")
        pix.save(out)
        doc.close()
        print(f"  Saved {out.name} ({pix.width}x{pix.height})")


if __name__ == "__main__":
    s_ok = check_sizes()
    p_ok = check_postmarks()
    b_ok = check_barcodes()
    render_proofs()
    if not (s_ok and p_ok and b_ok):
        print("\nVERIFICATION FAILED!")
        sys.exit(1)
    print("\nALL 0.9.38 CHECKS PASSED!")
