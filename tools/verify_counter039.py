"""PostGlass 0.9.39 verification script:
1. Physical PDF sizes (mm).
2. hd-018 / hd-020 / hd-022 postmark vs dashed circle concentricity (|Δx|, |Δy| < 0.25 mm).
3. hd-248 / hd-317 / hd-251 front & back horizontal symmetry + full-width right edge (>= 62.0 mm).
4. hd-026 & hd-321 zero corner squares, Ø25.0 mm postmark, and back QR code decode.
5. hd-320 Ø25.0 mm postmark & red slim [已提示用户保价] stamp size (~36 x 8 mm).
6. Render all 400 DPI PNG proof images for visual inspection.
"""
from pathlib import Path
import sys
import cv2
import numpy as np
import pymupdf
import zxingcpp
from PIL import Image

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
QA = REPO / "out" / "qa039"
PT_TO_MM = 25.4 / 72.0
DPI = 400
PPM = DPI / 25.4


def pdf_to_rgb(pdf_path: Path) -> np.ndarray:
    doc = pymupdf.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=DPI)
    arr = np.array(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    doc.close()
    return arr


def check_sizes() -> bool:
    print("=== 1. PHYSICAL PDF SIZES (< 0.05 mm) ===")
    expected = {
        "026-blank.pdf": (200.0, 140.0),
        "026-back.pdf": (200.0, 140.0),
        "321-blank.pdf": (200.0, 140.0),
        "321-back.pdf": (200.0, 140.0),
        "320-blank.pdf": (62.0, 127.0),
        "248-blank.pdf": (70.0, 110.0),
        "248-back.pdf": (70.0, 110.0),
        "317-blank.pdf": (70.0, 110.0),
        "317-back.pdf": (70.0, 110.0),
        "251-blank.pdf": (70.0, 110.0),
        "251-back.pdf": (70.0, 110.0),
    }
    ok = True
    for name, (ew, eh) in expected.items():
        doc = pymupdf.open(QA / name)
        r = doc[0].rect
        aw, ah = r.width * PT_TO_MM, r.height * PT_TO_MM
        doc.close()
        good = abs(aw - ew) < 0.05 and abs(ah - eh) < 0.05
        if not good:
            ok = False
        print(f"  [{'OK' if good else 'FAIL'}] {name:16s}: {aw:.2f} x {ah:.2f} mm (exp {ew:.1f} x {eh:.1f})")
    return ok


def find_solid_circle(arr: np.ndarray, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
    """Return (cx, cy, w, h) in mm of largest circular rim component inside ROI."""
    sub = arr[int(y0*PPM):int(y1*PPM), int(x0*PPM):int(x1*PPM)].mean(axis=2) < 120
    n, _, stats, _ = cv2.connectedComponentsWithStats(sub.astype(np.uint8), connectivity=8)
    best = (0.0, 0.0, 0.0, 0.0)
    best_a = 0
    for i in range(1, n):
        cw, ch = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        if cw > 15 * PPM and ch > 15 * PPM and abs(cw - ch) < 2.0 * PPM:
            if cw * ch > best_a:
                best_a = cw * ch
                lx = stats[i, cv2.CC_STAT_LEFT] / PPM + x0
                ty = stats[i, cv2.CC_STAT_TOP] / PPM + y0
                best = (lx + cw / PPM / 2, ty + ch / PPM / 2, cw / PPM, ch / PPM)
    return best


def check_1101_concentricity() -> bool:
    print("\n=== 2. HD-018 / HD-020 / HD-022 POSTMARK CONCENTRICITY (< 0.25 mm) ===")
    ok = True
    for num, y0, y1 in [("018", 14, 38), ("020", 19, 48), ("022", 19, 48)]:
        b = pdf_to_rgb(QA / f"{num}-blank.pdf")
        f = pdf_to_rgb(QA / f"{num}-full.pdf")
        # Dashed circle bbox from blank
        sub = b[int(y0*PPM):int(y1*PPM), int(2*PPM):int(28.5*PPM)]
        dark = (sub[:,:,0] < 80) & (sub[:,:,1] < 80) & (sub[:,:,2] < 80)
        ys, xs = np.where(dark)
        bcx = (xs.min() + xs.max()) / 2.0 / PPM + 2.0
        bcy = (ys.min() + ys.max()) / 2.0 / PPM + y0
        bd = (xs.max() - xs.min()) / PPM
        # Solid circle from full
        fcx, fcy, fw, fh = find_solid_circle(f, 2, y0, 29, y1)
        dx, dy = fcx - bcx, fcy - bcy
        good = abs(dx) < 0.25 and abs(dy) < 0.25
        if not good:
            ok = False
        print(f"  [{'OK' if good else 'FAIL'}] hd-{num}: dashed=({bcx:.2f},{bcy:.2f} Ø{bd:.2f}) | stamp=({fcx:.2f},{fcy:.2f} {fw:.2f}x{fh:.2f}) | Δ=({dx:+.2f}, {dy:+.2f}) mm")
    return ok


def check_2102_symmetry() -> bool:
    print("\n=== 3. HD-248 / HD-317 / HD-251 FULL-WIDTH SYMMETRY ===")
    ok = True
    for num in ["248", "317", "251"]:
        f = pdf_to_rgb(QA / f"{num}-blank.pdf")
        b = pdf_to_rgb(QA / f"{num}-back.pdf")
        # Front body (y=26..108mm)
        sub_f = f[int(26*PPM):int(108*PPM), :]
        ink_f = (sub_f[:,:,0] < 230) | (sub_f[:,:,1] < 230) | (sub_f[:,:,2] < 230)
        _, xs_f = np.where(ink_f)
        fl, fr = xs_f.min() / PPM, 70.0 - xs_f.max() / PPM
        # Back (y=10..106mm)
        sub_b = b[int(10*PPM):int(106*PPM), :]
        ink_b = (sub_b[:,:,0] < 230) | (sub_b[:,:,1] < 230) | (sub_b[:,:,2] < 230)
        _, xs_b = np.where(ink_b)
        bl, br = xs_b.min() / PPM, 70.0 - xs_b.max() / PPM
        good = abs(fl - fr) < 0.5 and (70.0 - fr) >= 62.0 and abs(bl - br) < 0.5
        if not good:
            ok = False
        print(f"  [{'OK' if good else 'FAIL'}] hd-{num} front: L={fl:.2f} R={fr:.2f} (|Δ|={abs(fl-fr):.2f}, right_edge={70-fr:.2f}) | back: L={bl:.2f} R={br:.2f} (|Δ|={abs(bl-br):.2f})")
    return ok


def check_1106_and_320() -> bool:
    print("\n=== 4. HD-026 / HD-321 / HD-320 CORNERS, POSTMARKS, QR & SLIM STAMP ===")
    ok = True
    for num in ["026", "321"]:
        for side in ["blank", "back"]:
            arr = pdf_to_rgb(QA / f"{num}-{side}.pdf")
            h, w, _ = arr.shape
            c = int(4.5 * PPM)
            corners = [arr[:c, :c], arr[:c, w-c:], arr[h-c:, :c], arr[h-c:, w-c:]]
            dark_cnt = sum(int((cn.mean(axis=2) < 200).sum()) for cn in corners)
            good = dark_cnt == 0
            if not good:
                ok = False
            print(f"  [{'OK' if good else 'FAIL'}] hd-{num}-{side}: corner dark px = {dark_cnt} (expected 0)")
        f_full = pdf_to_rgb(QA / f"{num}-full.pdf")
        _, _, pw, ph = find_solid_circle(f_full, 150, 50, 196, 120)
        pm_ok = 24.5 <= pw <= 25.3 and 24.5 <= ph <= 25.3
        if not pm_ok:
            ok = False
        print(f"  [{'OK' if pm_ok else 'FAIL'}] hd-{num}-full narrow right-leaf postmark: {pw:.2f} x {ph:.2f} mm")
        # Back QR check
        b_im = Image.fromarray(pdf_to_rgb(QA / f"{num}-back.pdf"))
        qrs = [r.text for r in zxingcpp.read_barcodes(b_im)]
        qr_ok = len(qrs) > 0
        if not qr_ok:
            ok = False
        print(f"  [{'OK' if qr_ok else 'FAIL'}] hd-{num}-back QR decode: {qrs}")

    # Check hd-320 postmark + red slim [已提示用户保价] stamp
    a320 = pdf_to_rgb(QA / "320-insured.pdf")
    _, _, pw, ph = find_solid_circle(a320, 10, 60, 55, 115)
    pm_ok = 24.5 <= pw <= 25.3 and 24.5 <= ph <= 25.3
    if not pm_ok:
        ok = False
    print(f"  [{'OK' if pm_ok else 'FAIL'}] hd-320-insured postmark: {pw:.2f} x {ph:.2f} mm")
    # Red mask on bottom region y=105..126mm
    sub_r = a320[int(105*PPM):int(126*PPM), :]
    red = (sub_r[:,:,0].astype(int) - sub_r[:,:,1].astype(int) > 80) & (sub_r[:,:,0] > 150)
    ys, xs = np.where(red)
    rw, rh = (xs.max() - xs.min()) / PPM, (ys.max() - ys.min()) / PPM
    st_ok = 34.5 <= rw <= 37.5 and 7.0 <= rh <= 9.0
    if not st_ok:
        ok = False
    print(f"  [{'OK' if st_ok else 'FAIL'}] hd-320-insured red slim stamp: {rw:.2f} x {rh:.2f} mm (exp ~36 x 8 mm)")
    return ok


def render_proofs() -> None:
    print("\n=== 5. RENDERING 400 DPI PROOFS ===")
    targets = [
        "018-full.pdf", "020-full.pdf", "022-full.pdf",
        "026-full.pdf", "026-insured.pdf", "026-back.pdf",
        "321-full.pdf", "321-insured.pdf", "321-back.pdf",
        "320-insured.pdf",
        "248-full.pdf", "248-back.pdf", "317-full.pdf",
        "251-full.pdf", "251-back.pdf",
        "290-all.pdf", "290-extra.pdf",
    ]
    for name in targets:
        doc = pymupdf.open(QA / name)
        pix = doc[0].get_pixmap(dpi=DPI)
        out = QA / name.replace(".pdf", ".png")
        pix.save(out)
        doc.close()
        print(f"  Saved {out.name} ({pix.width}x{pix.height})")


if __name__ == "__main__":
    ok1 = check_sizes()
    ok2 = check_1101_concentricity()
    ok3 = check_2102_symmetry()
    ok4 = check_1106_and_320()
    render_proofs()
    if not (ok1 and ok2 and ok3 and ok4):
        print("\nVERIFICATION FAILED!")
        sys.exit(1)
    print("\nALL 0.9.39 CHECKS PASSED!")
