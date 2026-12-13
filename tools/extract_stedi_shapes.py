"""Extract base-standard segment shapes from saved Stedi X12 005010 segment pages.

Usage:  python tools/extract_stedi_shapes.py <dir-of-ID.html> tools/sources/005010-segment-shapes.json

Each page (https://www.stedi.com/edi/x12-005010/segment/<ID>) embeds its data in a
__NEXT_DATA__ script. We take only structure: element count, base requirement M,
composite positions, repeatable positions. The page's release must be x12-005010.
Build tool, not part of the validator; stdlib only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

URL = "https://www.stedi.com/edi/x12-005010/segment/{id}"
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def shape(html: str, seg_id: str) -> dict:
    data = json.loads(NEXT_DATA.search(html).group(1))
    props = data["props"]["pageProps"]
    if props.get("release") != "x12-005010":
        raise SystemExit(f"{seg_id}: page release is {props.get('release')!r}, not x12-005010")
    seg = props["seg"]
    if seg["segment_id"] != seg_id:
        raise SystemExit(f"{seg_id}: page is for {seg['segment_id']!r}")
    elements = seg["elements"]
    seqs = [int(e["sequence"]) for e in elements]
    if seqs != list(range(1, len(elements) + 1)):
        raise SystemExit(f"{seg_id}: element sequence has gaps: {seqs}")
    return {
        "max_elements": len(elements),
        "mandatory": [int(e["sequence"]) for e in elements if e.get("requirement") == "M"],
        "composites": [int(e["sequence"]) for e in elements
                       if e.get("composite_data_element_number")],
        "repeatable": [int(e["sequence"]) for e in elements
                       if int(e.get("repetition_count") or 1) > 1],
        "source_url": URL.format(id=seg_id),
    }


def main(src_dir: str, out: str) -> None:
    pages = sorted(Path(src_dir).glob("*.html"))
    shapes = {p.stem: shape(p.read_text(encoding="utf-8"), p.stem) for p in pages}
    doc = {
        "source": "Stedi X12 Release 5010 reference (public), embedded page data",
        "url_template": URL,
        "release": "x12-005010",
        "segments": shapes,
    }
    Path(out).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {len(shapes)} segment shapes to {out}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
