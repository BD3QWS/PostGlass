"""Audit active CPFORM files, production approval hashes, and three native render modes."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess
import tempfile

from jsonschema import Draft202012Validator
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_INK = {
    "int-2022-cn04": {"tracking_number"},
    "you-1106-b-express": {"sorting_code", "recipient", "sender"},
    "you-1106-b-parcel": {"tracking_number", "recipient"},
    "you-1126": {"registration_number"},
    "you-te-2001": {"tracking_number", "ems_row_3", "ems_main"},
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def values_for(form):
    values = {}
    for node in form["fill_layer"]:
        kind = node["type"]
        if kind == "field" and node["field"] in values:
            continue
        value = "测"
        if kind == "check":
            value = "1"
        elif kind == "qr":
            value = "1"
        elif kind == "barcode":
            value = {"s10": "EA12345678CN", "domestic13": "1234567890123",
                     "domestic-mod10": "123456789012", "cn04-s10": "RR00000901CN"}.get(node.get("encoding"), "12")
            if node["symbology"] == "itf14" and node.get("encoding", "raw") == "raw":
                value = "1234567890123"
        elif node.get("format") == "ibrs-licence":
            value = "000-000000"
        elif node.get("format") == "cn04-s10":
            value = "RR00000901CN"
        elif node["field"] in {"postage_due", "handling_fee"}:
            value = "12.34"
        values[node["field"]] = value
    return values


def audit(form, native, source, destination):
    width, height = (form["paper"][axis] for axis in ("width", "height"))
    faces = [("", form)]
    if "back" in form:
        faces.append(("back-", form["back"]))
    values = {}
    for _, face in faces:
        values.update(values_for(face))
    samples = destination / "sample-values.json"
    samples.write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    subprocess.run([str(native), "--three-modes", str(source), str(samples), str(destination)], check=True)

    expected_ink = set()
    if (source.parent == ROOT / "templates/builtin" and
            form.get("standard", {}).get("print_policy") in {"overlay-only", "reference"}):
        expected_ink = EXAMPLE_INK.get(source.stem, set())
    overlaps = []
    for prefix, face in faces:
        overlaps.extend(audit_face(face, form["fields"], width, height, destination, prefix,
                                   expected_ink if not prefix else set()))
    return overlaps


def audit_face(face, fields, width, height, destination, prefix, expected_ink):
    boxes = []
    for node in face["fill_layer"]:
        x, y, w, h = node["box"]
        if x + w > width + 0.001 or y + h > height + 0.001:
            raise ValueError(f"{node['field']} is outside the physical sheet")
        if node["field"] not in fields:
            raise ValueError(f"{node['field']} is undeclared")
        boxes.append((x, y, x + w, y + h, node["field"]))
    for (l, t, r, b, name), (l2, t2, r2, b2, other) in combinations(boxes, 2):
        if min(r, r2) - max(l, l2) > 0.05 and min(b, b2) - max(t, t2) > 0.05:
            raise ValueError(f"Overlay boxes intersect: {name} and {other}")
    masks = {}
    for mode in ("blank", "overlay", "full"):
        with Image.open(destination / f"{prefix}{mode}.png") as image:
            masks[mode] = np.asarray(image.convert("L")) < 140
    blank, overlay, full = (masks[mode] for mode in ("blank", "overlay", "full"))
    if not blank.any() or bool(overlay.any()) != bool(boxes):
        raise ValueError("Original or overlay mode has unexpected ink")
    if np.count_nonzero((blank | overlay) & ~full) > np.count_nonzero(blank | overlay) * 0.005 + 8:
        raise ValueError("Composite lost ink present in its component layers")
    pixels_y, pixels_x = overlay.shape
    allowed = np.zeros_like(overlay)
    overlaps = []
    for left, top, right, bottom, key in boxes:
        x0, x1 = max(0, int(left / width * pixels_x) - 1), min(pixels_x, int(right / width * pixels_x) + 2)
        y0, y1 = max(0, int(top / height * pixels_y) - 1), min(pixels_y, int(bottom / height * pixels_y) + 2)
        mask = overlay[y0:y1, x0:x1]
        if not mask.any():
            raise ValueError(f"Sample did not render within field box: {key}")
        if np.count_nonzero(mask & blank[y0:y1, x0:x1]) > np.count_nonzero(mask) * 0.02 + 4:
            if key not in expected_ink:
                raise ValueError(f"Sample overlaps original printed ink: {key}")
            overlaps.append(key)
        allowed[y0:y1, x0:x1] = True
    if np.any(overlay & ~allowed):
        raise ValueError("Overlay ink extends outside the declared fields")
    return overlaps


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", type=Path, required=True)
    cli.add_argument("--proof-dir", type=Path, required=True)
    cli.add_argument("--additional", type=Path, action="append", default=[])
    args = cli.parse_args()
    schema = read(ROOT / "templates/cpform.schema.json")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    templates = ROOT / "templates"
    builtins = sorted((templates / "builtin").glob("*.cpform"))
    archive = sorted((ROOT / "archive/upu_reference/cpform").glob("*.cpform"))
    retired = sorted((templates / "retired-v1").glob("*.cpform"))
    approved = {item["id"]: item for item in read(templates / "approved-cn.json")["entries"]}
    errors = []
    if sorted(approved) != sorted(path.stem for path in builtins):
        errors.append("Built-in files differ from the China Post approval index")
    for path in builtins:
        record = approved.get(path.stem, {})
        proof = templates / "verified-previews" / f"{path.stem}.png"
        if (not proof.exists() or sha256(proof.read_bytes()).hexdigest() != record.get("preview_sha256") or
                sha256(path.read_bytes()).hexdigest() != record.get("template_sha256")):
            errors.append(f"{path.name}: approval hash mismatch")
        if "back" in read(path):
            proof = templates / "verified-previews" / f"{path.stem}-back.png"
            if not proof.exists() or sha256(proof.read_bytes()).hexdigest() != record.get("back_preview_sha256"):
                errors.append(f"{path.name}: back proof hash mismatch")
    with tempfile.TemporaryDirectory() as temp:
        rejected = 0
        for path in retired:
            result = subprocess.run([str(args.native.resolve()), str(path), str(Path(temp) / "retired.png")],
                                    capture_output=True)
            if result.returncode != 0:
                rejected += 1
            else:
                errors.append(f"{path.name}: retired template still renders")

    output = args.proof_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    cases = []
    for path in builtins + archive + [p.resolve() for p in args.additional]:
        source_kind = "builtin" if path in builtins else "upu_reference" if path in archive else "candidate"
        try:
            form = read(path)
            validator.validate(form)
            if source_kind == "builtin" and (form["provenance"].get("operator") != "china-post" or
                                              form["provenance"]["status"] != "official-original"):
                raise ValueError("Built-in operator or status is invalid")
            folder = output / f"{source_kind}-{path.stem}"
            folder.mkdir()
            overlaps = audit(form, args.native.resolve(), path, folder)
            cases.append({"file": str(path), "kind": source_kind, "fill_fields": len(form["fields"]),
                          "expected_sample_overlaps": overlaps, "status": "pass"})
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            errors.append(f"{path.name}: {error}")
        except Exception as error:
            errors.append(f"{path.name}: {type(error).__name__}: {error}")
    result = {"builtin_count": len(builtins), "upu_reference_count": len(archive),
              "retired_rejected": rejected, "cases": cases, "errors": errors}
    (output / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
