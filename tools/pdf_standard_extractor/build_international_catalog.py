"""Generate the machine-readable 2022 appendix 19 catalogue from the reviewed transcription."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "templates/INTERNATIONAL_2022_INDEX.md"
OUTPUT = ROOT / "templates/catalog_international_118.json"
ORIGINALS = {
    4: ("int-2022-cn04", 23),
    9: ("int-2022-you-2111", 22),
    15: ("int-2022-you-2122", 21),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extraction", type=Path, help="Extraction ledger for the same 2022 attachment")
    args = parser.parse_args()
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    if extraction["edition"] != "international-2022":
        raise ValueError("Expected the 2022 international extraction ledger")
    extracted = {row["id"]: row for row in extraction["entries"]}
    entries = []
    for line in INDEX.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| \d+ \|", line):
            continue
        number, internal, international, name, _ = (cell.strip() for cell in line.strip("|").split("|"))
        number = int(number)
        if number != len(entries) + 1:
            raise ValueError(f"Unexpected appendix sequence at {number}")
        page = 140 if number <= 30 else 141 if number <= 71 else 142 if number <= 109 else 143
        entry = {"index": number, "domestic_code": internal, "international_code": international or None,
                 "name": name, "catalogue_pdf_page": page, "catalogue_printed_page": page - 7,
                 "status": "[待补充官方原件扫描图]", "template_id": None}
        if number in ORIGINALS:
            key, artwork_page = ORIGINALS[number]
            path = ROOT / "templates/builtin" / f"{key}.cpform"
            if not path.is_file() or extracted[key]["sides"][0]["pdf_page"] != artwork_page:
                raise ValueError(f"Unpublished or mismatched artwork: {key}")
            entry.update(status="[已原件入库]", template_id=key, artwork_pdf_page=artwork_page,
                         physical_dimensions_verified=extracted[key]["dimensions_documented"],
                         print_policy=extracted[key]["policy"])
        if number == 12:
            entry["related_edition_template_id"] = "you-1616"
        entries.append(entry)
    if len(entries) != 118:
        raise ValueError("Appendix 19 must contain exactly 118 indexed entries")
    data = {"title": "国际及台港澳 118 种单式总目录", "source": extraction["source"],
            "source_sha256": extraction["sha256"], "appendix": 19, "pdf_pages": [140,141,142,143],
            "printed_pages": [133,134,135,136], "entries": entries}
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
