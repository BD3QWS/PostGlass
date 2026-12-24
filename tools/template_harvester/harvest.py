"""Collect public source files and make auditable CPFORM v2 candidates."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as XML
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
POINT_MM = 25.4 / 72
CSS_MM = 25.4 / 96
MAX_BYTES = 32_000_000
SCHEMA = ROOT / "templates/cpform.schema.json"
spec = importlib.util.spec_from_file_location("prepare_original", ROOT / "scripts/prepare-original.py")
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, document):
    with Path(path).open("x", encoding="utf-8", newline="\n") as output:
        json.dump(document, output, ensure_ascii=False, indent=2, allow_nan=False)
        output.write("\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None:
        raise ValueError("Expected a public HTTP(S) source URL")
    return url


def fetch(sources, output):
    output.mkdir(exist_ok=True, parents=True)
    results = []
    for entry in sources:
        name = entry["file"]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+", name):
            raise ValueError(f"Invalid local source filename: {name}")
        url = public_url(entry["source_url"])
        path = output / name
        try:
            if path.exists():
                raise ValueError("Local destination exists. Choose a new capture directory.")
            request = Request(url, headers={"User-Agent": "PostalLabelStudio source audit/1.0"})
            with urlopen(request, timeout=12) as response:
                final_url = public_url(response.geturl())
                data = response.read(MAX_BYTES + 1)
                media_type = response.headers.get_content_type()
            if len(data) > MAX_BYTES or not data:
                raise ValueError("Response is empty or above the source capture limit")
            if path.suffix == ".pdf" and not data.startswith(b"%PDF-"):
                raise ValueError(f"Expected PDF, received {media_type}")
            with path.open("xb") as stream:
                stream.write(data)
            results.append(dict(entry, final_url=final_url, media_type=media_type, bytes=len(data),
                                sha256=digest(path), status="downloaded"))
        except (OSError, ValueError) as error:
            results.append(dict(entry, status="unavailable", error=str(error)))
            print(f"{name}: {error}")
    write_json(output / "fetch-report.json", results)


class Links(HTMLParser):
    def __init__(self, source_url):
        super().__init__()
        self.source_url = source_url
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag not in {"a", "img", "object", "iframe", "embed", "source"}:
            return
        for key, value in attrs:
            if key in {"href", "src", "data"} and value:
                url = urljoin(self.source_url, value)
                if urlsplit(url).scheme in {"http", "https"}:
                    self.links.add(url)


def pdf_inspect(path):
    import pymupdf

    with pymupdf.open(path) as document:
        return {"pages": [
            {"page": n, "media_mm": [page.rect.width * POINT_MM, page.rect.height * POINT_MM],
             "widgets": [{"id": widget.field_name, "type": widget.field_type_string,
                          "box_pt": list(widget.rect)} for widget in (page.widgets() or ())],
             "images": [{"pixels": [item["width"], item["height"]], "box_pt": item["bbox"]}
                        for item in page.get_image_info()],
             "links": sorted({link["uri"] for link in page.get_links() if "uri" in link})}
            for n, page in enumerate(document, 1)]}


def inspect(path, source_url):
    if path.suffix.lower() == ".pdf":
        return pdf_inspect(path)
    if path.suffix.lower() in {".html", ".htm"}:
        parser = Links(public_url(source_url))
        parser.feed(path.read_text(encoding="utf-8-sig"))
        return {"links": sorted(parser.links)}
    if path.suffix.lower() == ".zpl":
        text = path.read_text(encoding="ascii")
        if text.count("^XA") != 1 or text.count("^XZ") != 1:
            raise ValueError("Exactly one ZPL label is required")
        widths = re.findall(r"\^PW(\d+)", text)
        lengths = re.findall(r"\^LL(\d+)", text)
        if len(widths) != 1 or len(lengths) != 1:
            raise ValueError("ZPL requires explicit, unique ^PW and ^LL")
        return {"dots": [int(widths[0]), int(lengths[0])],
                "barcode_commands": sorted(set(re.findall(r"\^(BC|B3|B2|BQ)", text))),
                "field_numbers": sorted(set(re.findall(r"\^FN(\d+)", text)))}
    raise ValueError("Inspect accepts PDF, HTML, or ZPL")


def close_size(measured, declared):
    if len(declared) != 2 or any(abs(a - b) > 0.8 for a, b in zip(measured, declared)):
        raise ValueError(f"Measured dimensions {measured} disagree with documented size {declared}")


def verify_svg_size(source, mm):
    root = XML.fromstring(source.read_bytes())
    units = {"mm": 1, "cm": 10, "in": 25.4, "pt": POINT_MM, "pc": 12 * POINT_MM, "px": CSS_MM}
    dimensions = [re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(mm|cm|in|pt|pc|px)?\s*", root.get(axis, ""))
                  for axis in ("width", "height")]
    if all(dim is not None and dim[2] not in {None, "px"} for dim in dimensions):
        close_size([float(dim[1]) * units[dim[2]] for dim in dimensions], mm)
    else:
        view = root.get("viewBox", "").replace(",", " ").split()
        if len(view) == 4:
            width, height = map(float, view[2:])
        elif all(dim is not None for dim in dimensions):
            width, height = [float(dim[1]) * units[dim[2] or "px"] for dim in dimensions]
        else:
            raise ValueError("SVG has no measurable viewBox or dimensions")
        if width <= 0 or height <= 0:
            raise ValueError("SVG dimensions must be positive")
        close_size([width * mm[1] / height, mm[1]], mm)


def html_to_pdf(source, target, entry):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as runner:
        browser = runner.chromium.launch(channel=os.getenv("POSTAL_HARVEST_BROWSER_CHANNEL"))
        context = browser.new_context(java_script_enabled=False, service_workers="block")
        blocked = []

        def disable_network(route):
            blocked.append(route.request.url)
            route.abort()

        context.route("**/*", disable_network)
        page = context.new_page()
        page.emulate_media(media="print")
        page.set_content(source.read_text(encoding="utf-8-sig"), wait_until="load")
        # The source owns its @page and the selected zero-origin paper root.
        root = page.locator(entry["html_paper_selector"])
        box = root.bounding_box()
        if box is None or abs(box["x"]) > 0.1 or abs(box["y"]) > 0.1:
            raise ValueError("HTML needs a single visible paper root at print origin")
        close_size([box["width"] * CSS_MM, box["height"] * CSS_MM], entry["mm"])
        fields = []
        for field in entry.get("html_fields", []):
            locator = root.locator(field["selector"])
            if locator.count() != 1:
                raise ValueError(f"Ambiguous HTML field selector: {field['selector']}")
            rect = locator.bounding_box()
            if rect is None:
                raise ValueError(f"Invisible HTML field: {field['selector']}")
            item = {key: value for key, value in field.items() if key != "selector"}
            item["box"] = [round(rect[key] * CSS_MM, 4) for key in ("x", "y", "width", "height")]
            fields.append(item)
            # A selector must name only the dynamic content box. Preserve its physical layout.
            locator.evaluate("(element) => { element.style.visibility = 'hidden'; }")
        page.pdf(path=target, print_background=True, prefer_css_page_size=True,
                 width=f"{entry['mm'][0]}mm", height=f"{entry['mm'][1]}mm")
        if blocked:
            raise ValueError("HTML must embed the original styles, fonts and artwork; external URLs were blocked")
    if len(pdf_inspect(target)["pages"]) != 1:
        raise ValueError("HTML print output spans more than one page")
    return fields


def pdf_field_boxes(entry, crop, page):
    fields = []
    for mark in entry.get("pdf_fields", []):
        labels = page.search_for(mark["label"])
        occurrence = mark["occurrence"]
        if not 1 <= occurrence <= len(labels):
            raise ValueError(f"PDF field label not found: {mark['label']} ({occurrence})")
        label = labels[occurrence - 1]
        top, bottom, right = mark["cell_edges_pt"]
        left = label.x1
        if not (top <= label.y0 < label.y1 <= bottom and left < right):
            raise ValueError(f"Label outside the documented cell: {mark['field']}")
        item = {key: value for key, value in mark.items() if key not in {"label", "occurrence", "cell_edges_pt"}}
        item["box"] = [round(value * POINT_MM, 5)
                       for value in (left - crop.x0, top - crop.y0, right - left, bottom - top)]
        fields.append(item)
    return fields


def prepare(entry, manifest_dir, output, layer_work):
    source = (manifest_dir / entry["source"]).resolve()
    if digest(source) != entry["sha256"]:
        raise ValueError("Local source differs from the registered capture")
    public_url(entry["source_url"])
    size = entry["mm"]
    if len(size) != 2 or not entry["dimension_basis"] or any(not 10 <= axis <= 2000 for axis in size):
        raise ValueError("A documented physical paper size is required")
    if "paper_material" not in entry or "printer_type_hint" not in entry or "feed_edge" not in entry:
        raise ValueError("Paper guidance must be supplied from the source or explicitly marked undocumented")
    source_proof = output / f"{entry['id']}.source.png"
    options = SimpleNamespace(source=source, mm=size, page=entry.get("page", 1), crop=entry.get("crop_pt"),
                              corners=entry.get("corners_px"), white_point=None, sharpen=False,
                              proof=source_proof)
    fill = list(entry.get("fill_layer", []))
    suffix = source.suffix.lower()
    if suffix in {".html", ".htm"}:
        options.source = layer_work / "browser.pdf"
        fill.extend(html_to_pdf(source, options.source, entry))
        suffix = ".pdf"
    elif suffix == ".zpl":
        layout = inspect(source, entry["source_url"])
        dpmm = entry["printer_dpmm"]
        if dpmm <= 0:
            raise ValueError("Invalid documented printer density")
        close_size([dots / dpmm for dots in layout["dots"]], size)
        # A faithful render must come from the source producer or a separately verified emulator.
        options.source = (manifest_dir / entry["rendered_pdf"]).resolve()
        if options.source.suffix.lower() != ".pdf" or digest(options.source) != entry["rendered_sha256"]:
            raise ValueError("ZPL render must be an identified and pinned PDF")
        suffix = ".pdf"

    if suffix == ".pdf":
        import pymupdf

        with pymupdf.open(options.source) as pdf:
            if not 1 <= options.page <= len(pdf):
                raise ValueError("PDF source page number out of range")
            page = pdf[options.page - 1]
            if any(True for _ in (page.widgets() or ())):
                raise ValueError("PDF has interactive inputs. Review and export a verified blank plate first.")
            crop = pymupdf.Rect(options.crop) if options.crop else page.rect
            fill.extend(pdf_field_boxes(entry, crop, page))
            raster_dpi = entry.get("html_render_dpi")
            if raster_dpi is not None:
                if source.suffix.lower() not in {".html", ".htm"} or raster_dpi not in {300, 600}:
                    raise ValueError("Browser bitmap output is only supported for HTML at 300 or 600 DPI")
                close_size([crop.width * POINT_MM, crop.height * POINT_MM], size)
                for image in page.get_image_info():
                    a, b, c, d, _, _ = image["transform"]
                    horizontal = (a * a + b * b) ** 0.5
                    vertical = (c * c + d * d) ** 0.5
                    if min(horizontal, vertical) == 0 or min(image["width"] * 72 / horizontal,
                                                            image["height"] * 72 / vertical) < 300:
                        raise ValueError("HTML contains artwork below 300 effective DPI")
                bitmap = page.get_pixmap(clip=crop, dpi=raster_dpi)
                if min(bitmap.width * 25.4 / size[0], bitmap.height * 25.4 / size[1]) < 300:
                    raise ValueError("Browser output is below 300 effective DPI at the documented paper size")
                bitmap.save(source_proof)
                layer = {"format": "png", "content": original.encoded(source_proof.read_bytes())}
        if raster_dpi is None:
            layer = original.pdf_layer(options)
    elif suffix == ".svg":
        verify_svg_size(source, size)
        layer = {"format": "svg", "content": original.encoded(source.read_bytes())}
    elif suffix in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        layer = original.raster_layer(options)
    else:
        raise ValueError("Unsupported source format")

    fields = {item["field"]: "" for item in fill}
    for item in fill:
        x, y, width, height = item["box"]
        if x < 0 or y < 0 or x + width > size[0] or y + height > size[1]:
            raise ValueError(f"Field {item['field']} exceeds the measured page")
    return dict(version=2, units="mm", id=entry["id"], name=entry["name"], category=entry["category"],
                paper=dict(zip(("width", "height"), size)), recommended_paper_size_mm=dict(zip(("width", "height"), size)),
                feed_edge=entry["feed_edge"], paper_material=entry["paper_material"],
                printer_type_hint=entry["printer_type_hint"], fields=fields, fill_layer=fill, blank_layer=layer,
                provenance=dict(status="user-original", sources=[entry["source_url"], *entry.get("supporting_urls", [])],
                                source_sha256=entry["sha256"], note=entry["dimension_basis"] + "。 " + entry.get("note", "")))


def convert(manifest, output, native, selected):
    output = output.resolve()
    builtin = (ROOT / "templates/builtin").resolve()
    if output == builtin or builtin in output.parents:
        raise ValueError("Conversion writes candidates. The reviewed built-in index controls admission.")
    output.mkdir(exist_ok=True, parents=True)
    validator = Draft202012Validator(read_json(SCHEMA))
    entries = read_json(manifest)
    if selected:
        missing = selected - {entry["id"] for entry in entries}
        if missing:
            raise ValueError(f"Unknown candidate IDs: {sorted(missing)}")
        entries = [entry for entry in entries if entry["id"] in selected]
    for entry in entries:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", entry["id"]):
            raise ValueError("Invalid candidate identifier")
        target = output / f"{entry['id']}.cpform"
        if target.exists():
            raise ValueError(f"Candidate already exists: {target}")
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            form = prepare(entry, manifest.parent, work, work)
            validator.validate(form)
            staged = work / target.name
            write_json(staged, form)
            preview = work / f"{entry['id']}.preview.png"
            subprocess.run([str(native.resolve()), str(staged), str(preview)], check=True)
            for image in work.glob("*.png"):
                (output / image.name).write_bytes(image.read_bytes())
            write_json(target, form)
        print(target.name)


def admit(candidate, review, native):
    document = read_json(candidate)
    record = read_json(review)
    form_id = document["id"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,63}", form_id):
        raise ValueError("Built-in template ID must be lowercase with hyphens")
    if record["operator"] != "china-post" or "UPU 通用" in document["category"] or not record["visual_review"].strip():
        raise ValueError("Admission requires a documented China Post original and a completed visual review")
    if digest(candidate) != record["candidate_sha256"]:
        raise ValueError("The candidate changed after review")
    if not re.fullmatch(r"[DISH]\d{2}", record["master_id"]):
        raise ValueError("Provide a stable ID from CATALOG_MASTER.md")
    catalog_path = ROOT / "templates/approved-cn.json"
    catalog = read_json(catalog_path)
    if any(item["id"] == form_id or item.get("master_id") == record["master_id"] for item in catalog["entries"]):
        raise ValueError("This catalog entry already exists")
    document["provenance"].update(status="official-original", operator="china-post")
    if "source_sha256" not in document["provenance"]:
        raise ValueError("The original source hash is required")
    Draft202012Validator(read_json(SCHEMA)).validate(document)
    target = ROOT / "templates/builtin" / f"{form_id}.cpform"
    proof = ROOT / "templates/verified-previews" / f"{form_id}.png"
    if target.exists() or proof.exists():
        raise ValueError("Admission found an existing template or preview")
    proof.parent.mkdir(exist_ok=True, parents=True)
    target.parent.mkdir(exist_ok=True, parents=True)
    # Stage next to the catalog so publication uses a single-volume replacement.
    with tempfile.TemporaryDirectory(dir=catalog_path.parent) as work:
        work = Path(work)
        staged = work / target.name
        image = work / proof.name
        write_json(staged, document)
        subprocess.run([str(native.resolve()), str(staged), str(image)], check=True)
        if digest(image) != record["native_preview_sha256"]:
            raise ValueError("Native preview differs from the reviewed rendering")
        catalog["entries"].append(dict(id=form_id, master_id=record["master_id"],
                                       visual_review=record["visual_review"],
                                       template_sha256=digest(staged), preview_sha256=digest(image)))
        index = work / catalog_path.name
        write_json(index, catalog)
        published = []
        try:
            for source, destination in [(staged, target), (image, proof)]:
                with destination.open("xb") as stream:
                    published.append(destination)
                    stream.write(source.read_bytes())
            index.replace(catalog_path)
        except OSError:
            for destination in published:
                destination.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("fetch")
    download.add_argument("manifest", type=Path)
    download.add_argument("output", type=Path)
    probe = commands.add_parser("inspect")
    probe.add_argument("source", type=Path)
    probe.add_argument("--url", default="https://example.invalid/")
    build = commands.add_parser("convert")
    build.add_argument("manifest", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--native", type=Path, required=True, help="PostalFormChecks.exe")
    build.add_argument("--id", action="append", default=[], help="Convert a single manifest ID; repeat as needed")
    publish = commands.add_parser("admit")
    publish.add_argument("candidate", type=Path)
    publish.add_argument("review", type=Path)
    publish.add_argument("--native", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(read_json(args.manifest), args.output)
    elif args.command == "inspect":
        print(json.dumps(inspect(args.source, args.url), ensure_ascii=True, indent=2))
    elif args.command == "convert":
        convert(args.manifest.resolve(), args.output, args.native, set(args.id))
    else:
        admit(args.candidate, args.review, args.native)


if __name__ == "__main__":
    main()
