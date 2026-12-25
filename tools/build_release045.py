"""PostGlass 0.9.45 release & QA acceptance package builder.

Outputs:
  docs/images/01..05 showcase PNGs (for README.md)
  out/release-0.9.45/PostGlass-0.9.45-QA.zip
  out/release-0.9.45/SHA256SUMS.txt
"""
from pathlib import Path
import csv
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
import pymupdf
import zxingcpp
from PIL import Image, ImageDraw

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
REL = REPO / "out" / "release-0.9.45"
QA_SRC = REPO / "out" / "qa045"
QA_STAGE = REL / "_qa_stage"
DOCS_IMG = REPO / "docs" / "images"
CHECKER = REPO / "out" / "v30-x64" / "PostalFormChecks.exe"

GROUP_META = {
    "domestic": "国内邮件业务单式",
    "international": "国际及台港澳与 UPU 单式",
    "special": "特种·汇兑·报刊及通用单式",
    "historical": "历史档案单式",
}


def collect_active_forms() -> list[tuple[Path, dict]]:
    ui = (REPO / "src" / "ui.cpp").read_text("utf8").split("constexpr AtlasAlias atlasAliases[] = {")[1].split("};")[0]
    aliases = dict(re.findall(r'\{"([^"]+)",\s*"([^"]+)"\}', ui))
    entries = []
    for p in sorted(list((REPO / "templates").rglob("*.cpform")) + list((REPO / "atlas").glob("*.cpform"))):
        d = json.loads(p.read_bytes())
        if d["id"] in aliases or d.get("catalog", {}).get("merged_into"):
            continue
        entries.append((p, d))
    entries.sort(key=lambda x: (x[1].get("catalog", {}).get("group", "domestic"), x[1]["id"]))
    return entries


def fit_to_box(im: Image.Image, max_w: int, max_h: int) -> Image.Image:
    im = im.convert("RGB")
    r = min(max_w / im.width, max_h / im.height)
    nw, nh = max(1, int(round(im.width * r))), max(1, int(round(im.height * r)))
    return im.resize((nw, nh), Image.LANCZOS)


def make_showcase_images() -> None:
    DOCS_IMG.mkdir(parents=True, exist_ok=True)
    # 1. Triptych: 邮 1101 甲 (green+batch), 邮 1101 乙 (yellow+batch), 邮 1101 丙 (red blank)
    p18 = fit_to_box(Image.open(QA_SRC / "018-full.png"), 560, 360)
    p20 = fit_to_box(Image.open(QA_SRC / "020-full.png"), 560, 360)
    p22 = fit_to_box(Image.open(QA_SRC / "022-full.png"), 560, 360)
    canvas = Image.new("RGB", (p18.width + p20.width + p22.width + 64, max(p18.height, p20.height, p22.height) + 40), (242, 245, 247))
    x = 16
    for img in (p18, p20, p22):
        y = 20 + (canvas.height - 40 - img.height) // 2
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([x - 1, y - 1, x + img.width, y + img.height], outline=(198, 206, 212))
        canvas.paste(img, (x, y))
        x += img.width + 16
    canvas.save(DOCS_IMG / "01-you1101-green-yellow-red.png", optimize=True)

    # 2. 2x2 grid: CN 04, 挂信大宗, 挂刷大宗, 平信条码
    tiles = [
        fit_to_box(Image.open(QA_SRC / "048-full.png"), 560, 260),
        fit_to_box(Image.open(QA_SRC / "322-full.png"), 560, 260),
        fit_to_box(Image.open(QA_SRC / "323-full.png"), 560, 260),
        fit_to_box(Image.open(QA_SRC / "017-full.png"), 560, 260),
    ]
    c2 = Image.new("RGB", (1200, 580), (242, 245, 247))
    d2 = ImageDraw.Draw(c2)
    coords = [(20, 20, 570, 270), (610, 20, 570, 270), (20, 300, 570, 260), (610, 300, 570, 260)]
    for img, (bx, by, bw, bh) in zip(tiles, coords):
        d2.rectangle([bx, by, bx + bw, by + bh], fill=(255, 255, 255), outline=(198, 206, 212))
        c2.paste(img, (bx + (bw - img.width) // 2, by + (bh - img.height) // 2))
    c2.save(DOCS_IMG / "02-bulk-and-cn04-barcodes.png", optimize=True)

    # 3. 邮 2102 international counter-printed receipt
    fit_to_box(Image.open(QA_SRC / "248-full.png"), 1200, 760).save(DOCS_IMG / "03-counter-2102-international.png", optimize=True)

    # 4. 邮 1106 甲 insured + red slim business stamp
    fit_to_box(Image.open(QA_SRC / "321-insured.png"), 1200, 760).save(DOCS_IMG / "04-counter-1106-parcel.png", optimize=True)

    # 5. Standard postmark + stamps proof
    pm = QA_STAGE / "postmark-standard-proof.png"
    if pm.exists():
        fit_to_box(Image.open(pm), 1200, 800).save(DOCS_IMG / "05-postmark-stamps.png", optimize=True)
    print("Generated README showcase PNGs in docs/images/.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    REL.mkdir(parents=True, exist_ok=True)
    if QA_STAGE.exists():
        shutil.rmtree(QA_STAGE)
    QA_STAGE.mkdir(parents=True, exist_ok=True)

    # Render all PDFs in out/qa045/ to 400 DPI PNG and verify barcodes/QRs
    expected = {
        "017-full.pdf": ["7000740212651"],
        "018-full.pdf": ["XA77905204533"],
        "018-xc.pdf": ["XD12345678511"],
        "018-back.pdf": ["http://yjcx.chinapost.com.cn/"],
        "020-full.pdf": ["SA01591203023"],
        "020-sf.pdf": ["SF12345678523"],
        "020-back.pdf": ["http://yjcx.chinapost.com.cn/"],
        "022-full.pdf": ["8810120728152"],
        "022-back.pdf": ["http://yjcx.chinapost.com.cn/"],
        "048-full.pdf": ["RC238336013CN"],
        "322-full.pdf": ["XB19740001513"],
        "323-full.pdf": ["SB69809281331"],
    }
    report = ["PostGlass 0.9.45 — 400 DPI zxingcpp Barcode/QR Verification Report", ""]
    all_ok = True
    for pdf in sorted(QA_SRC.glob("*.pdf")):
        doc = pymupdf.open(pdf)
        png = pdf.with_suffix(".png")
        doc[0].get_pixmap(dpi=400).save(png)
        doc.close()
        shutil.copy2(png, QA_STAGE / png.name)
        if pdf.name in expected:
            got = [r.text for r in zxingcpp.read_barcodes(Image.open(png))]
            ok = all(e in got for e in expected[pdf.name])
            line = f"{'PASS' if ok else 'FAIL'}  {pdf.name:16s}  expected={expected[pdf.name]}  got={got}"
            report.append(line)
            print(line)
            if not ok:
                all_ok = False
    if not all_ok:
        raise SystemExit("Barcode scan verification FAILED!")
    (QA_STAGE / "zxingcpp_scan_report.txt").write_text("\n".join(report) + "\n", "utf8")

    # Standard postmark proof
    pm_proof = QA_STAGE / "postmark-standard-proof.png"
    subprocess.run([str(CHECKER), "--postmark-proof", str(pm_proof)], cwd=str(REPO), check=True)

    # Full 281-form catalog manifest CSV + MD
    forms = collect_active_forms()
    csv_path = QA_STAGE / f"单式全量清单_{len(forms)}套.csv"
    md_path = QA_STAGE / f"单式全量清单_{len(forms)}套.md"
    md_lines = [
        f"# PostGlass 0.9.45 全品类单式清单（共 {len(forms)} 套）",
        "",
        "| 序号 | 编号 | 分类 | 全称 | 尺寸 (mm) | 方向 | 正反面 | 纸质材料 | 机打 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "编号", "分类", "全称", "宽(mm)", "高(mm)", "方向", "正反面", "纸质材料", "柜台机打", "模板路径"])
        for i, (p, d) in enumerate(forms, 1):
            pw, ph = float(d["paper"]["width"]), float(d["paper"]["height"])
            orient = "横向" if pw > ph else ("方形" if abs(pw - ph) < 0.5 else "竖向")
            grp = GROUP_META.get(d.get("catalog", {}).get("group", "domestic"), "其他")
            has_back = "back" in d
            has_cp = "counter" in d
            mat = d.get("paper_material", "")
            w.writerow([i, d["id"], grp, d["name"], f"{pw:.1f}", f"{ph:.1f}", orient, "双面" if has_back else "单面", mat, "支持" if has_cp else "否", str(p.relative_to(REPO))])
            md_lines.append(f"| {i} | `{d['id']}` | {grp} | {d['name'].replace('|','/')} | {pw:.1f}×{ph:.1f} | {orient} | {'双面' if has_back else '单面'} | {mat.replace('|','/')} | {'✓' if has_cp else '—'} |")
    md_path.write_text("\n".join(md_lines) + "\n", "utf8")

    # Copy startup.json if present
    st = QA_SRC / "startup.json"
    if st.exists():
        shutil.copy2(st, QA_STAGE / "startup.json")

    # Build showcase PNGs for README
    make_showcase_images()

    # Zip QA acceptance package
    qa_zip = REL / "PostGlass-0.9.45-QA.zip"
    if qa_zip.exists():
        qa_zip.unlink()
    with zipfile.ZipFile(qa_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file in sorted(QA_STAGE.rglob("*")):
            if file.is_file():
                zf.write(file, file.relative_to(QA_STAGE))
    shutil.rmtree(QA_STAGE, ignore_errors=True)
    print(f"Saved QA package: {qa_zip.name} ({qa_zip.stat().st_size/1024/1024:.2f} MB)")

    # Write SHA256SUMS.txt covering all release artifacts present in REL
    targets = [
        "PostGlass-0.9.45-ModernPreview-Setup.exe",
        "PostGlass-0.9.45-QA.zip",
        "PostGlass-0.9.45-中国邮政及UPU条码图鉴.pdf",
        "PostGlass-0.9.45-条码图鉴PNG.zip",
    ]
    lines = []
    for name in targets:
        p = REL / name
        if p.exists():
            lines.append(f"{sha256_file(p)}  {name}")
    sums = REL / "SHA256SUMS.txt"
    sums.write_text("\n".join(lines) + "\n", "utf8")
    print("Wrote SHA256SUMS.txt:\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
