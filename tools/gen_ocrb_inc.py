"""Download public-domain CTAN ocr-b-outline (ocrb10.otf) and generate src/ocrb_glyphs.inc."""
from pathlib import Path
import urllib.request
from fontTools.ttLib import TTFont
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen

REPO = Path(r"d:\Users\Administrator\Documents\ChatGPT\中国邮政全品类单据打印")
OTF_PATH = REPO / "third_party" / "ocr-b" / "ocrb10.otf"
OUT_INC = REPO / "src" / "ocrb_glyphs.inc"

URLS = [
    "https://mirrors.tuna.tsinghua.edu.cn/CTAN/fonts/ocr-b-outline/opentype/ocrb10.otf",
    "https://mirrors.ctan.org/fonts/ocr-b-outline/opentype/ocrb10.otf",
    "https://ctan.math.illinois.edu/fonts/ocr-b-outline/opentype/ocrb10.otf",
]


def download_otf() -> Path:
    if OTF_PATH.exists() and OTF_PATH.stat().st_size > 10000:
        print(f"Using cached {OTF_PATH} ({OTF_PATH.stat().st_size} B)")
        return OTF_PATH
    OTF_PATH.parent.mkdir(parents=True, exist_ok=True)
    last_err = None
    for url in URLS:
        try:
            print(f"Downloading {url} ...")
            req = urllib.request.Request(url, headers={"User-Agent": "PostGlass-Build/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) < 5000:
                raise RuntimeError(f"Unexpected small download: {len(data)} bytes")
            OTF_PATH.write_bytes(data)
            print(f"Saved {OTF_PATH} ({len(data)} bytes)")
            return OTF_PATH
        except Exception as e:
            print(f"  failed: {e}")
            last_err = e
    raise RuntimeError(f"All CTAN mirrors failed: {last_err}")


class CmdPen(BasePen):
    def __init__(self, glyph_set, y0: float, inv_h: float):
        super().__init__(glyph_set)
        self.y0 = y0
        self.inv_h = inv_h
        self.cmds = []

    def _pt(self, p):
        return (p[0] * self.inv_h, (p[1] - self.y0) * self.inv_h)

    def _moveTo(self, p0):
        x, y = self._pt(p0)
        self.cmds.append((0, x, y, 0.0, 0.0, 0.0, 0.0))

    def _lineTo(self, p1):
        x, y = self._pt(p1)
        self.cmds.append((1, x, y, 0.0, 0.0, 0.0, 0.0))

    def _curveToOne(self, p1, p2, p3):
        x1, y1 = self._pt(p1)
        x2, y2 = self._pt(p2)
        x3, y3 = self._pt(p3)
        self.cmds.append((2, x1, y1, x2, y2, x3, y3))

    def _closePath(self):
        self.cmds.append((3, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0))


def main() -> None:
    otf = download_otf()
    font = TTFont(str(otf))
    cmap = font.getBestCmap()
    gset = font.getGlyphSet()
    hmtx = font["hmtx"].metrics

    # Measure exact cap height from '0' (fallback 'H')
    ref_code = ord("0") if ord("0") in cmap else ord("H")
    bp = BoundsPen(gset)
    gset[cmap[ref_code]].draw(bp)
    _, y0, _, y1 = bp.bounds
    cap_h = y1 - y0
    inv_h = 1.0 / cap_h
    print(f"Reference glyph {chr(ref_code)!r}: y0={y0:.1f}, y1={y1:.1f}, capH={cap_h:.1f}, adv={hmtx[cmap[ref_code]][0]/cap_h:.4f}")

    all_cmds = []
    glyph_meta = []
    for code in range(32, 127):
        gname = cmap.get(code)
        offset = len(all_cmds)
        if gname is None or gname not in gset:
            glyph_meta.append((offset, 0, hmtx.get("space", (400, 0))[0] * inv_h))
            continue
        pen = CmdPen(gset, y0, inv_h)
        gset[gname].draw(pen)
        all_cmds.extend(pen.cmds)
        adv = hmtx[gname][0] * inv_h
        glyph_meta.append((offset, len(pen.cmds), adv))

    lines = [
        "// 由 tools/gen_ocrb_inc.py 从 CTAN ocr-b-outline (ocrb10.otf) 自动生成，请勿手动修改。",
        "struct OcrbCmd { unsigned char op; float x1, y1, x2, y2, x3, y3; };",
        "struct OcrbGlyph { unsigned offset; unsigned short count; float adv; };",
        "static const OcrbCmd ocrbCmds[] = {",
    ]
    for op, x1, y1, x2, y2, x3, y3 in all_cmds:
        lines.append(f"  {{{op},{x1:.4f}f,{y1:.4f}f,{x2:.4f}f,{y2:.4f}f,{x3:.4f}f,{y3:.4f}f}},")
    lines.append("};")
    lines.append("static const OcrbGlyph ocrbGlyphs[95] = {")
    for off, cnt, adv in glyph_meta:
        lines.append(f"  {{{off},{cnt},{adv:.4f}f}},")
    lines.append("};")
    OUT_INC.write_text("\n".join(lines) + "\n", "utf8")
    print(f"Wrote {OUT_INC} ({len(all_cmds)} cmds, {OUT_INC.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
