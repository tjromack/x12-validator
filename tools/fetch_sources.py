"""Download the public sources the 837P dictionary is built from.

Usage:  python tools/fetch_sources.py <dest-dir>

Writes <dest>/pyx12/837.5010.X222.A1.xml (pinned commit; sha256 checked by the builder)
and <dest>/stedi/<ID>.html for every segment in the shapes snapshot. Stdlib only.
Build tool, not part of the validator; the validator itself never touches the network.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_837p_dictionary import PYX12_URL  # noqa: E402

SHAPES = Path(__file__).parent / "sources" / "005010-segment-shapes.json"
HEADERS = {"User-Agent": "x12validator-source-fetch/0.1"}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main(dest: str) -> None:
    out = Path(dest)
    (out / "pyx12").mkdir(parents=True, exist_ok=True)
    (out / "stedi").mkdir(parents=True, exist_ok=True)
    (out / "pyx12" / "837.5010.X222.A1.xml").write_bytes(get(PYX12_URL))
    shapes = json.loads(SHAPES.read_text(encoding="utf-8"))
    for sid, s in sorted(shapes["segments"].items()):
        (out / "stedi" / f"{sid}.html").write_bytes(get(s["source_url"]))
        time.sleep(0.2)  # be polite to the public site
    print(f"fetched pyx12 map and {len(shapes['segments'])} Stedi pages into {out}")


if __name__ == "__main__":
    main(sys.argv[1])
