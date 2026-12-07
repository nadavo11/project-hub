"""Build a blocked Irma collection; --refresh-index audits only CDRP's public table."""
import argparse
import csv
import html
import io
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PORTAL = "https://cdrp.crasar.org/"
INDEX = ROOT / "static/readiness/irma-sorties.csv"


def refresh():
    import requests
    # Preserve each column position, but never copy a merged value onto the
    # subsequent sorties that share it.
    response = requests.get(PORTAL + "dataset-overview/", timeout=30)
    response.raise_for_status()
    table = response.content.decode("utf-8")
    rows = []
    section = "Mission inventory"
    spans = {}
    for number, row in enumerate(re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.I | re.S)):
        slots = {i: "" for i, end in spans.items() if end >= number}
        col = 0
        for attrs, cell in re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.I | re.S):
            while col in slots:
                col += 1
            value = " ".join(html.unescape(re.sub("<[^>]+>", "", cell)).split())
            width = int((re.search(r"colspan=(\d+)", attrs) or [None, 1])[1])
            height = int((re.search(r"rowspan=(\d+)", attrs) or [None, 1])[1])
            for offset in range(width):
                slots[col + offset] = value if not offset else ""
                spans[col + offset] = number + height - 1
            col += width
        cells = [slots[i] for i in range(29)]
        if "No Mission Video/Images" in cells:
            section = "No Mission Video/Images"
        ids = [x for x in cells if re.match(r"09\d{6}_", x)]
        if not ids:
            continue
        if re.search(r"<a\s", row, re.I):
            raise ValueError("The public mission table now links assets; review access and rights before updating.")
        # Do not duplicate the mission-wide counts on continuation sortie rows.
        fields = cells[6:11]
        if not all(x in {"✔", "✖", ""} for x in fields[:3]) or not all(x == "" or x.isdecimal() for x in fields[3:]):
            raise ValueError("Unrecognized data-product columns")
        lat, lon = (x.strip() for x in cells[19].split(",")) if cells[19] else ("", "")
        rows.append([ids[-1], section, *fields, lat, lon, cells[12], cells[13], cells[18], cells[17],
                     cells[14], cells[21], cells[23], cells[27]])
    if not rows or len(set(row[0] for row in rows)) != len(rows):
        raise ValueError("Invalid or ambiguous CDRP inventory")
    if any(any(c in field for c in ',"\r\n') for row in rows for field in row):
        raise ValueError("Projected field now requires CSV quoting; update the mission viewer before publishing.")
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["record_id", "section", "image_flag", "video_flag", "photogrammetry_flag", "pictures", "videos",
                     "mission_lat", "mission_lon", "platform", "control", "day", "start_time", "duration_hms",
                     "travel_m", "max_speed_ms", "max_altitude_m"])
    writer.writerows(rows)
    INDEX.write_text(buffer.getvalue())


def build():
    with INDEX.open() as f:
        rows = list(csv.DictReader(f))
    readiness = json.loads((ROOT / "static/readiness/irma.json").read_text())
    manifest = dict(id="irma", title="CRASAR / CDRP Hurricane Irma", source=PORTAL,
                    description=f"{len(rows)} public CDRP mission/sortie records, not imagery scenes. Original data require approval.",
                    credit="Center for Disaster Risk Policy (2017), Hurricane Irma UAS Dataset; NSF 1762137.",
                    license="Scientific and technology-transfer purposes only. Public redistribution permission not established.",
                    blocker=readiness["blocker"], scenes=[])
    out = ROOT / "data/irma"
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{len(rows)} public CDRP metadata records; no original imagery installed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-index", action="store_true", help="Read the public CDRP overview (no access requests).")
    args = parser.parse_args()
    if args.refresh_index:
        refresh()
    build()
