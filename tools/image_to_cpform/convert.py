"""Extract grid and OCR evidence from photographed originals and build review candidates."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from jsonschema import Draft202012Validator
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/template_harvester"))
from harvest import fetch, public_url, read_json, write_json
from harvest import original

LABELS = {
    "寄件人": "sender", "收件人": "recipient", "汇款人": "remitter",
    "收款人": "payee", "金额": "amount", "邮政编码": "postcode",
    "地址": "address", "姓名": "name", "重量": "weight", "电话": "phone",
    "发报人": "telegram_sender", "收报人": "telegram_recipient", "报号": "telegram_number"
}


def doc_corners(rgb, size):
    height, width = rgb.shape[:2]
    ratio = min(1, 1600 / max(height, width))
    small = cv2.resize(rgb, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 45, 125)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:30]:
        if cv2.contourArea(contour) < 0.30 * small.shape[0] * small.shape[1]:
            break
        approx = cv2.approxPolyDP(contour, 0.018 * cv2.arcLength(contour, True), True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        quad = np.asarray(approx.reshape(4, 2), dtype=float) / ratio
        order = np.argsort(quad[:, 1])
        top = sorted(quad[order[:2]].tolist())
        bottom = sorted(quad[order[2:]].tolist(), reverse=True)
        points = top + bottom
        top_w, right_h, bottom_w, left_h = [np.linalg.norm(np.subtract(a, b))
                                            for a, b in zip(points, points[1:] + points[:1])]
        ratio_observed = (top_w + bottom_w) / (right_h + left_h)
        if 0.75 < ratio_observed / (size[0] / size[1]) < 1.33:
            return [coordinate for point in points for coordinate in point]
    raise ValueError("No unambiguous paper contour. Supply corners_px (TL, TR, BR, BL) or a verified full-sheet scan.")


def extract_grid(gray):
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 35, 14)
    masks = []
    segments = []
    for axis in (0, 1):
        length = max(20, gray.shape[1 - axis] // 28)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (length, 1) if axis == 0 else (1, length))
        mask = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
        _, _, components, _ = cv2.connectedComponentsWithStats(mask)
        lines = []
        for x, y, width, height, _ in components[1:]:
            span, thickness = (width, height) if axis == 0 else (height, width)
            if span >= length and span >= 6 * thickness:
                axis_at = y + height // 2 if axis == 0 else x + width // 2
                start = x if axis == 0 else y
                lines.append((int(axis_at), int(start), int(start + span)))
        segments.append(sorted(lines))
        masks.append(mask)
    return segments, cv2.bitwise_or(*masks)


def ocr_tokens(proof, entry, manifest_dir, tesseract):
    if "ocr_tsv" in entry:
        tsv = (manifest_dir / entry["ocr_tsv"]).read_text(encoding="utf-8-sig")
    elif tesseract:
        args = [tesseract, str(proof), "stdout", "-l", entry.get("ocr_language", "chi_sim+eng"),
                "--psm", "11", "tsv"]
        tsv = subprocess.run(args, check=True, capture_output=True, encoding="utf-8").stdout
    else:
        return []
    tokens = []
    groups = {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t"):
        value = (row["text"] or "").strip()
        if not value or float(row["conf"]) < 45:
            continue
        left, top, width, height = [int(row[key]) for key in ("left", "top", "width", "height")]
        item = {"text": value, "box": [left, top, left + width, top + height]}
        groups.setdefault(tuple(row[key] for key in ("page_num", "block_num", "par_num", "line_num")), []).append(item)
        tokens.append(item)
    # Tesseract can split a Chinese label into adjacent glyph tokens.
    for group in groups.values():
        for i, left in enumerate(group):
            text, (x, y, right, bottom) = left["text"], left["box"]
            for item in group[i + 1:i + 4]:
                x1, y1, x2, y2 = item["box"]
                if not 0 <= x1 - right <= max(2, (bottom - y) * 0.6):
                    break
                text += item["text"]
                y, right, bottom = min(y, y1), x2, max(bottom, y2)
                tokens.append({"text": text, "box": [x, y, right, bottom]})
    return tokens


def proposals(tokens, segments, gray, grid_mask, size):
    horizontal, vertical = segments
    height, width = gray.shape
    x_mm, y_mm = size[0] / width, size[1] / height
    results = []
    seen = set()
    for token in tokens:
        kind = LABELS.get(token["text"].strip(":： "))
        if kind is None:
            continue
        x, y, right, bottom = token["box"]
        gap = max(2, int(0.4 / x_mm))
        above = [line for line in horizontal if line[0] <= y and line[1] <= x < right < line[2]]
        below = [line for line in horizontal if line[0] >= bottom and line[1] <= x < right < line[2]]
        if not above or not below:
            continue
        top, end = above[-1][0], below[0][0]
        candidates = [line[0] for line in vertical if line[0] > right + 4 * gap and line[1] <= (top + y) / 2 and
                      line[2] >= (end + bottom) / 2 and line[0] <= min(above[-1][2], below[0][2]) + gap]
        if not candidates or (end - top) * y_mm > 18:
            continue
        l, t, r, b = right + gap, top + gap, min(candidates) - gap, end - gap
        box = [round(v, 3) for v in (l * x_mm, t * y_mm, (r - l) * x_mm, (b - t) * y_mm)]
        if box[2] < 5 or not 2 <= box[3] <= 18:
            continue
        if any(a < r and l < c and d > t and b > e for a, e, c, d in seen):
            continue
        patch = gray[t:b, l:r]
        pixels = (patch < max(0, int(np.median(patch)) - 30)) & (grid_mask[t:b, l:r] == 0)
        if np.mean(pixels) > 0.015:
            continue
        seen.add((l, t, r, b))
        results.append({"field": f"{kind}_{len(results) + 1}", "type": "field", "box": box,
                        "size": round(min(3.1, box[3] * 0.7), 2), "label": token["text"]})
    return results


def convert(entry, manifest_dir, output, tesseract):
    source = (manifest_dir / entry["source"]).resolve()
    url = public_url(entry["source_url"])
    data = source.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != entry["sha256"]:
        raise ValueError("Raw photo differs from the source hash")
    size = entry["mm"]
    if len(size) != 2 or any(not 10 <= axis <= 2000 for axis in size) or not entry["dimension_basis"].strip():
        raise ValueError("Documented width and height are required")
    with Image.open(source) as opened:
        photo = ImageOps.exif_transpose(opened).convert("RGB")
    if entry.get("full_sheet_scan"):
        if "corners_px" in entry:
            raise ValueError("A full-sheet scan and manual crop cannot both be declared")
        corners = None
    else:
        corners = entry.get("corners_px") or doc_corners(np.asarray(photo), size)
        photo = original.rectify(photo, corners)
    width, height = photo.size
    if abs((width / height) / (size[0] / size[1]) - 1) > 0.12:
        raise ValueError("Photo aspect differs from the documented paper. Check crop and format.")
    dpi = [n * 25.4 / mm for n, mm in zip(photo.size, size)]
    path = output / entry["id"]
    path.mkdir()
    proof = path / "original.png"
    photo.save(proof, dpi=dpi)

    rgb = np.asarray(photo)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    lab[:, :, 0] = cv2.createCLAHE(clipLimit=1.7, tileGridSize=(8, 8)).apply(lab[:, :, 0])
    cleaned = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    Image.fromarray(cleaned).save(path / "enhanced-reference.png", dpi=dpi)
    gray = cv2.cvtColor(cleaned, cv2.COLOR_RGB2GRAY)
    segments, mask = extract_grid(gray)
    tokens = ocr_tokens(proof, entry, manifest_dir, tesseract)
    suggested = proposals(tokens, segments, gray, mask, size)
    grid_proof = rgb.copy()
    for index, lines in enumerate(segments):
        for stable, start, end in lines:
            a, b = ((start, stable), (end, stable)) if index == 0 else ((stable, start), (stable, end))
            cv2.line(grid_proof, a, b, (0, 140, 210), 1)
    for item in suggested:
        x, y, w, h = item["box"]
        cv2.rectangle(grid_proof, (round(x * width / size[0]), round(y * height / size[1])),
                      (round((x + w) * width / size[0]), round((y + h) * height / size[1])), (212, 70, 0), 2)
    Image.fromarray(grid_proof).save(path / "grid-review.png")
    write_json(path / "review.json", {"source_url": url, "sha256": sha, "size_mm": size, "dpi": dpi,
                                     "corners_px": corners, "original_px": photo.size,
                                     "horizontal_px": segments[0], "vertical_px": segments[1],
                                     "ocr": tokens, "proposed_fields": suggested,
                                     "printable_candidate": min(dpi) >= 300 and entry.get("blank_verified") is True})
    if min(dpi) < 300 or entry.get("blank_verified") is not True:
        print(f"{entry['id']}: evidence only, {dpi[0]:.0f} × {dpi[1]:.0f} effective DPI")
        return
    plate = path / ("enhanced-reference.png" if entry.get("use_enhanced_plate") else "original.png")
    fill = entry.get("accepted_fields", [{k: v for k, v in item.items() if k != "label"} for item in suggested])
    dims = dict(zip(("width", "height"), size))
    form = dict(version=2, units="mm", id=entry["id"], name=entry["name"], category=entry["category"], paper=dims,
                recommended_paper_size_mm=dims, paper_material=entry["paper_material"],
                printer_type_hint=entry["printer_type_hint"], feed_edge=entry["feed_edge"],
                blank_layer={"format": "png", "content": original.encoded(plate.read_bytes())},
                fields={item["field"]: "" for item in fill}, fill_layer=fill,
                provenance={"status": "user-original", "sources": [url], "source_sha256": sha,
                            "note": f"{entry['dimension_basis']}。图像标定初稿，核对候选填空区后方可入库。"})
    if entry.get("catalog"):
        form["catalog"] = entry["catalog"]
    Draft202012Validator(read_json(ROOT / "templates/cpform.schema.json")).validate(form)
    write_json(path / f"{entry['id']}.cpform", form)
    print(f"{entry['id']}: candidate, {len(fill)} field(s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "convert"])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tesseract", help="Tesseract executable with Chinese trained data")
    args = parser.parse_args()
    output = args.output.resolve()
    builtin = (ROOT / "templates/builtin").resolve()
    if output == builtin or builtin in output.parents:
        parser.error("Image processing writes review candidates outside the built-in catalog")
    entries = read_json(args.manifest)
    if args.action == "fetch":
        fetch(entries, output)
        return
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    import re
    for entry in entries:
        try:
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", entry["id"]):
                raise ValueError("Invalid identifier")
            convert(entry, args.manifest.resolve().parent, output, args.tesseract)
        except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
            print(f"{entry.get('id', '?')}: {error}", file=sys.stderr)
            errors.append(entry.get("id"))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
