"""PostGlass 0.9.41 full release builder:
1. Collect all 279 active forms (matching tools/build_catalog.py exactly).
2. Export every form front (+ back) as 1:1 pure-vector PDF via PostalFormChecks --export-batch.
3. Merge all pages into PostGlass-0.9.41-全品类单式图件总册.pdf with full 4-section bookmarks TOC,
   and update built-in atlas/atlas.pdf.
4. Render every page to 250 DPI PNG grouped by category + include 400 DPI counter-print & 24-stamp sheets
   into PostGlass-0.9.41-全品类单式图件集.zip.
5. Generate 单式全量清单_279套.csv (UTF-8 BOM) and 单式全量清单_279套.md.
"""
from pathlib import Path
import csv
import json
import re
import shutil
import subprocess
import sys
import zipfile
import pymupdf

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
REL = REPO / "out" / "release-0.9.41"
VEC_DIR = REL / "_vec"
PLATES_DIR = REL / "plates"
QA_DIR = REL / "_qa"
CHECKER = REPO / "out" / "v30-x64" / "PostalFormChecks.exe"

GROUP_META = {
    "domestic": ("01-国内单式", "国内邮件业务单式"),
    "international": ("02-国际及台港澳", "国际及台港澳与 UPU 单式"),
    "special": ("03-特种与汇兑", "特种·汇兑·报刊及通用单式"),
    "historical": ("04-历史档案", "历史档案单式"),
}
GROUP_ORDER = ["domestic", "international", "special", "historical"]


def safe_name(s: str, max_len: int = 44) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", s).strip()
    s = re.sub(r"\s+", " ", s)
    return s[:max_len].rstrip(" ._")


def collect_active_forms() -> list[tuple[Path, dict]]:
    ui = (REPO / "src" / "ui.cpp").read_text("utf8").split("constexpr AtlasAlias atlasAliases[] = {")[1].split("};")[0]
    aliases = dict(re.findall(r'\{"([^"]+)",\s*"([^"]+)"\}', ui))
    entries = []
    for p in sorted(list((REPO / "templates").rglob("*.cpform")) + list((REPO / "atlas").glob("*.cpform"))):
        d = json.loads(p.read_bytes())
        if d["id"] in aliases or d.get("catalog", {}).get("merged_into"):
            continue
        entries.append((p, d))

    def sort_key(item):
        _, d = item
        cat = d.get("catalog", {})
        grp = cat.get("group", "domestic")
        gi = GROUP_ORDER.index(grp) if grp in GROUP_ORDER else 9
        fid = d["id"]
        vset = cat.get("variant_set", fid)
        vord = int(cat.get("variant_order", 0))
        return (gi, vset, vord, fid)

    entries.sort(key=sort_key)
    return entries


def main() -> None:
    for d in (REL, VEC_DIR, PLATES_DIR, QA_DIR):
        if d.exists() and d != REL:
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    forms = collect_active_forms()
    print(f"Collected {len(forms)} active forms.")

    # 1. Write manifest & run PostalFormChecks --export-batch
    manifest = REL / "_manifest.txt"
    lines = []
    for idx, (p, d) in enumerate(forms, 1):
        stem = f"{idx:03d}_{d['id']}"
        rel_path = str(p.relative_to(REPO)).replace("/", "\\")
        lines.append(f"{stem}\t{rel_path}")
    manifest.write_text("\n".join(lines), "utf8")

    print("Running PostalFormChecks.exe --export-batch ...")
    res = subprocess.run([str(CHECKER), "--export-batch", str(manifest), str(VEC_DIR)], cwd=str(REPO))
    if res.returncode != 0:
        sys.exit(res.returncode)

    # 2. Merge into 1:1 pure-vector PDF with TOC bookmarks + render 250 DPI PNG plates
    merged = pymupdf.open()
    toc = []
    seen_groups = set()
    csv_rows = []
    md_lines = [
        "# PostGlass 0.9.41 全品类单式清单（共 %d 套）" % len(forms),
        "",
        "| 序号 | 编号 | 分类 | 全称 | 尺寸 (mm) | 方向 | 正反面 | 纸质材料 | 机打 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    png_count = 0

    for idx, (p, d) in enumerate(forms, 1):
        fid = d["id"]
        name = d["name"]
        cat = d.get("catalog", {})
        grp = cat.get("group", "domestic")
        folder_name, section_title = GROUP_META.get(grp, ("03-特种与汇兑", "特种与通用单式"))
        w = float(d["paper"]["width"])
        h = float(d["paper"]["height"])
        orient = "横向" if w > h else ("方形" if abs(w - h) < 0.5 else "竖向")
        has_back = "back" in d
        has_cp = "counter" in d
        mat = d.get("paper_material", "")
        stem = f"{idx:03d}_{fid}"
        front_pdf = VEC_DIR / f"{stem}-front.pdf"
        back_pdf = VEC_DIR / f"{stem}-back.pdf"

        if grp not in seen_groups:
            seen_groups.add(grp)
            toc.append([1, section_title, merged.page_count + 1])

        page_no_start = merged.page_count + 1
        toc.append([2, f"[{fid}] {name} ({w:.1f}×{h:.1f}mm)", page_no_start])

        sec_dir = PLATES_DIR / folder_name
        sec_dir.mkdir(parents=True, exist_ok=True)
        base_png = f"{idx:03d}_{fid}_{safe_name(name)}"

        for side_label, pdf_path in [("正面", front_pdf), ("背面", back_pdf)]:
            if not pdf_path.exists():
                continue
            src = pymupdf.open(pdf_path)
            merged.insert_pdf(src)
            pix = src[0].get_pixmap(dpi=250)
            suffix = "" if not has_back else f"_{side_label}"
            pix.save(sec_dir / f"{base_png}{suffix}.png")
            png_count += 1
            src.close()

        csv_rows.append([
            idx, fid, section_title, name, f"{w:.1f}", f"{h:.1f}", orient,
            "正反双面" if has_back else "单面", mat, "支持" if has_cp else "否",
            d.get("printer_type_hint", ""), str(p.relative_to(REPO)),
        ])
        md_lines.append(
            f"| {idx} | `{fid}` | {section_title} | {name.replace('|','/')} | {w:.1f}×{h:.1f} | {orient} | "
            f"{'双面' if has_back else '单面'} | {mat.replace('|','/')} | {'✓' if has_cp else '—'} |"
        )

    merged.set_toc(toc)
    atlas_out = REL / "PostGlass-0.9.41-全品类单式图件总册.pdf"
    merged.save(atlas_out, garbage=3, deflate=True)
    total_pages = merged.page_count
    merged.close()
    shutil.copy2(atlas_out, REPO / "atlas" / "atlas.pdf")
    print(f"Saved PDF atlas: {atlas_out.name} ({total_pages} pages, {atlas_out.stat().st_size/1024/1024:.2f} MB), updated atlas/atlas.pdf")

    # 3. Copy 400 DPI counter-print showcase & 24-stamp sheets into plates/ and _qa/
    c_dir = PLATES_DIR / "05-营业柜台机打样张"
    c_dir.mkdir(parents=True, exist_ok=True)
    for fn in [
        "026-full.png", "321-insured.png",
        "248-full.png", "248-cross.png", "248-shift.png", "248-nobarcode.png",
        "317-full.png", "251-full.png",
        "188-full.png", "242-full.png",
        "018-full.png", "020-full.png", "022-full.png", "320-insured.png",
    ]:
        src = REPO / "out" / "qa041" / fn
        if src.exists():
            shutil.copy2(src, c_dir / fn)
            shutil.copy2(src, QA_DIR / fn)
    src_318 = REPO / "out" / "qa038" / "318-full.png"
    if src_318.exists():
        shutil.copy2(src_318, c_dir / "318-full.png")
        shutil.copy2(src_318, QA_DIR / "318-full.png")

    s_dir = PLATES_DIR / "06-24枚业务副戳与日戳样张"
    s_dir.mkdir(parents=True, exist_ok=True)
    for fn in ["290-all.png", "290-extra.png"]:
        src = REPO / "out" / "qa039" / fn
        if src.exists():
            shutil.copy2(src, s_dir / fn)
            shutil.copy2(src, QA_DIR / fn)
    pm_proof = s_dir / "标准日戳与水波纹样张.png"
    subprocess.run([str(CHECKER), "--postmark-proof", str(pm_proof)], cwd=str(REPO), check=True)
    shutil.copy2(pm_proof, QA_DIR / "postmark-standard-proof.png")

    # 4. Write CSV (UTF-8 BOM) & Markdown full inventory
    csv_path = REL / "单式全量清单_279套.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "编号", "分类", "全称", "宽(mm)", "高(mm)", "方向", "正反面", "纸质材料", "柜台机打", "打印机提示", "模板路径"])
        w.writerows(csv_rows)
    md_path = REL / "单式全量清单_279套.md"
    md_path.write_text("\n".join(md_lines) + "\n", "utf8")
    shutil.copy2(csv_path, QA_DIR / csv_path.name)
    shutil.copy2(md_path, QA_DIR / md_path.name)

    # 5. Zip all PNG plates
    plates_zip = REL / "PostGlass-0.9.41-全品类单式图件集.zip"
    if plates_zip.exists():
        plates_zip.unlink()
    with zipfile.ZipFile(plates_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file in sorted(PLATES_DIR.rglob("*")):
            if file.is_file():
                zf.write(file, file.relative_to(PLATES_DIR))
    print(f"Saved PNG plates zip: {plates_zip.name} ({png_count} form plates + counter & stamp sheets, {plates_zip.stat().st_size/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
