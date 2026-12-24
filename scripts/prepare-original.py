"""Prepare a candidate from source bytes. This tool never admits a catalog item."""
import argparse
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from math import dist
from pathlib import Path
import xml.etree.ElementTree as et

SVG = "http://www.w3.org/2000/svg"
XLINK = "{http://www.w3.org/1999/xlink}href"
et.register_namespace("", SVG)


def encoded(data):
    return b64encode(data).decode("ascii")


def outlines(svg):
    """Expand MuPDF glyph instances into the source path, preserving paint and transforms."""
    root = et.fromstring(svg)
    definitions = {node.attrib["id"]: node for defs in root.findall(f"{{{SVG}}}defs")
                   for node in defs if node.tag == f"{{{SVG}}}path" and "id" in node.attrib}

    def visit(element):
        tag = element.tag.split("}")[-1]
        if tag == "use":
            reference = element.attrib.get(XLINK, "")
            glyph = definitions.get(reference[1:]) if reference.startswith("#") else None
            if glyph is None or set(element.attrib) - {XLINK, "transform", "fill", "data-text"}:
                raise ValueError("SVG glyph use cannot be expanded faithfully")
            path = deepcopy(glyph)
            path.attrib.pop("id", None)
            if "transform" in path.attrib or len(path):
                raise ValueError("Nested glyph transforms require independent review")
            path.attrib.update({k: element.attrib[k] for k in ("transform", "fill") if k in element.attrib})
            return visit(path)
        if tag not in {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}:
            raise ValueError(f"Unverified native vector construct: {tag}")
        copied = et.Element(tag, dict(element.attrib))
        for child in element:
            if child.tag.split("}")[-1] != "defs":
                copied.append(visit(child))
        return copied

    flattened = visit(root)
    flattened.set("xmlns", SVG)
    return et.tostring(flattened, encoding="utf-8")


def pdf_layer(args):
    import pymupdf

    source = pymupdf.open(args.source)
    page = source[args.page - 1]
    clip = pymupdf.Rect(args.crop) if args.crop else page.rect
    if not page.rect.contains(clip) or clip.is_empty:
        raise ValueError("Crop must be inside the source page")
    w, h = args.mm
    if abs((clip.width * 25.4 / 72) - w) > 0.8 or abs((clip.height * 25.4 / 72) - h) > 0.8:
        raise ValueError("PDF crop dimensions differ from the verified paper size")
    if page.get_image_info():
        raise ValueError("Source page contains raster artwork. Inspect native pixels separately; no automatic fallback.")
    # Crop using the existing registered page and keep an independently renderable PDF crop.
    cropped = pymupdf.open()
    new = cropped.new_page(width=clip.width, height=clip.height)
    new.show_pdf_page(new.rect, source, args.page - 1, clip=clip)
    # Render paths from the unmodified page; SVG viewBox and the Windows physical paper clip
    # reproduce the same crop without inferring or creating any stationery elements.
    svg = et.fromstring(outlines(page.get_svg_image(text_as_path=True)))
    svg.set("viewBox", f"{clip.x0} {clip.y0} {clip.width} {clip.height}")
    svg.set("width", str(clip.width))
    svg.set("height", str(clip.height))
    if not args.proof:
        raise ValueError("PDF candidates require an independent source proof path")
    page.get_pixmap(clip=clip, dpi=300).save(args.proof)
    return {"format": "pdf", "content": encoded(cropped.tobytes(garbage=4, deflate=True, no_new_id=True)),
            "render_svg": encoded(et.tostring(svg, encoding="utf-8"))}


def rectify(photo, corners):
    from PIL import Image

    points = list(zip(corners[::2], corners[1::2]))
    if any(not (0 <= x < photo.width and 0 <= y < photo.height) for x, y in points):
        raise ValueError("Corners must be inside the source pixels")
    edges = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:] + points[:1])]
    if any(ax * by - ay * bx <= 0 for (ax, ay), (bx, by) in zip(edges, edges[1:] + edges[:1])):
        raise ValueError("Corners must describe a convex page in TL, TR, BR, BL order")

    tl, tr, br, bl = points
    # Use the shorter measured edge on each axis rather than estimating lost detail.
    width = int(min(dist(tl, tr), dist(bl, br)))
    height = int(min(dist(tl, bl), dist(tr, br)))
    if min(width, height) < 2:
        raise ValueError("Source crop is too small")
    x0, y0 = tl
    x1, y1 = tr
    x2, y2 = br
    x3, y3 = bl
    # Invert the camera projection by mapping the destination rectangle back to the quad.
    dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    determinant = dx1 * dy2 - dx2 * dy1
    g = (dx3 * dy2 - dx2 * dy3) / determinant
    h = (dx1 * dy3 - dx3 * dy1) / determinant
    transform = (
        (x1 - x0 + g * x1) / width, (x3 - x0 + h * x3) / height, x0,
        (y1 - y0 + g * y1) / width, (y3 - y0 + h * y3) / height, y0,
        g / width, h / height,
    )
    return photo.transform((width, height), Image.Transform.PERSPECTIVE, transform, Image.Resampling.BICUBIC)


def raster_layer(args):
    from PIL import Image, ImageOps, ImageFilter
    from io import BytesIO

    photo = ImageOps.exif_transpose(Image.open(args.source))
    color_mode = "RGBA" if "A" in photo.getbands() or "transparency" in photo.info else "RGB"
    photo = photo.convert(color_mode)
    if args.corners:
        photo = rectify(photo, args.corners)
    px, py = (pixels * 25.4 / mm for pixels, mm in zip(photo.size, args.mm))
    if min(px, py) < 300:
        raise ValueError(f"Source resolution is {px:.0f} × {py:.0f} effective DPI; upsampling is prohibited")
    if args.white_point:
        channels = list(photo.split())
        for index, target in enumerate(args.white_point):
            if not (200 <= target <= 255):
                raise ValueError("White-point adjustment must be based on neutral paper")
            channels[index] = channels[index].point(lambda sample: min(255, round(sample * 255 / target)))
        photo = Image.merge(color_mode, channels)
    if args.sharpen:
        photo = photo.filter(ImageFilter.UnsharpMask(radius=0.8, percent=75, threshold=3))
    buffer = BytesIO()
    photo.save(buffer, format="PNG", dpi=(px, py))
    if args.proof:
        args.proof.write_bytes(buffer.getvalue())
    return {"format": "png", "content": encoded(buffer.getvalue())}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path, help="candidate .cpform outside the built-in directory")
    p.add_argument("--id", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--source-url", required=True)
    p.add_argument("--mm", nargs=2, type=float, required=True)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--crop", type=float, nargs=4, help="PDF source crop in points (left, top, right, bottom)")
    p.add_argument("--corners", type=float, nargs=8, help="raster TL, TR, BR, BL, in source pixels")
    p.add_argument("--white-point", type=int, nargs=3, help="optional measured neutral paper RGB")
    p.add_argument("--sharpen", action="store_true")
    p.add_argument("--proof", type=Path)
    args = p.parse_args()
    if any(dim < 10 or dim > 2000 for dim in args.mm):
        p.error("paper dimensions must be 10–2000 mm")
    if args.source.suffix.lower() == ".pdf":
        layer = pdf_layer(args)
    elif args.source.suffix.lower() == ".svg":
        layer = {"format": "svg", "content": encoded(args.source.read_bytes())}
    else:
        layer = raster_layer(args)
    dims = dict(zip(("width", "height"), args.mm))
    document = dict(version=2, units="mm", id=args.id, name=args.name, category="本地原件",
                    paper=dims, recommended_paper_size_mm=dims, feed_edge="short",
                    paper_material="按实物确认", printer_type_hint="按实物确认",
                    provenance=dict(status="user-original", note="待人工复验，禁止自动归入内置目录。",
                                    sources=[args.source_url], source_sha256=sha256(args.source.read_bytes()).hexdigest()),
                    blank_layer=layer, fields={}, fill_layer=[])
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(document, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
