"""Generate x12validator/dictionaries/837p-005010X222A1.json from pinned public sources.

Usage:
  python tools/build_837p_dictionary.py <pyx12 837.5010.X222.A1.xml> \
      [--shapes tools/sources/005010-segment-shapes.json] \
      [--out x12validator/dictionaries/837p-005010X222A1.json]

Inputs (see tools/README.md for how to fetch them):
  * pyx12 map 837.5010.X222.A1.xml at a pinned commit (BSD-style license, attribution
    below). Its sha256 is checked; a different file is refused.
  * tools/sources/005010-segment-shapes.json (from extract_stedi_shapes.py).

Only the structural skeleton is taken: loop ids, segment order and position, usage,
max use / repeat, and identifying qualifiers where the walker needs them. Element names,
descriptions, code lists and situational rules are NOT copied.

Transformations, each deliberate (design 02, DECISIONS.md 2026-12-12):
  1. pyx12's HEADER/DETAIL/FOOTER wrapper loops are flattened into the transaction body;
     usage "N" (not used) entries are dropped; envelope loops are not part of the dictionary.
  2. Same-ID segments at the same position whose qualifiers do not tell them apart are
     merged into one entry: usage R if any is R, max_use summed (unbounded if any is).
  3. Qualifier values are kept only where needed to tell occurrences apart: on a loop's
     trigger, and on same-ID siblings within one body. Everything else is code-set
     content (pin 4) and is dropped.
  4. HL04 values are dropped; the hierarchy block covers child codes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PYX12_COMMIT = "e180324eeb2abab4e29dee181f4f053f134652de"
PYX12_URL = (f"https://raw.githubusercontent.com/azoner/pyx12/{PYX12_COMMIT}"
             "/pyx12/map/837.5010.X222.A1.xml")
PYX12_SHA256 = "f05e32206aa2301ecfe9509534a2f152be5ada626244d44dc6e6636da4090436"
PYX12_LICENSE = ("pyx12 (c) John Holland, BSD-style license: "
                 f"https://github.com/azoner/pyx12/blob/{PYX12_COMMIT}/LICENSE.txt")

WRAPPERS = {"HEADER", "DETAIL", "FOOTER"}
TRIGGER_ELEMENT = {"NM1": 1, "HL": 3, "LQ": 1, "ST": 1}   # identifying element per segment
SIBLING_ELEMENT = {"REF": 1, "DTP": 1, "AMT": 1, "QTY": 1, "NTE": 1, "CRC": 1, "PWK": 1,
                   "NM1": 1, "PER": 1, "PRV": 1, "MEA": 1}


def text(e: ET.Element, tag: str) -> str | None:
    x = e.find(tag)
    return x.text.strip() if x is not None and x.text else None


def count(v: str | None) -> int | None:
    return None if v in (None, ">1") else int(v)


def codes(seg: ET.Element, n: int) -> list[str] | None:
    for el in seg.findall("element"):
        if text(el, "seq") == f"{n:02d}":
            vc = el.find("valid_codes")
            return [c.text for c in vc.findall("code")] if vc is not None else None
    return None


class Builder:
    def __init__(self, shapes: dict):
        self.shapes = shapes
        self.loops: dict[str, dict] = {}
        self.levels: dict[str, dict] = {}
        self.used_segments: set[str] = set()

    # Raw extraction: ordered children with all candidate qualifiers.
    def raw_body(self, node: ET.Element) -> list[dict]:
        out = []
        for c in node:
            if c.tag == "segment":
                if text(c, "usage") == "N":
                    continue
                sid = c.get("xid")
                q = {}
                for n in {TRIGGER_ELEMENT.get(sid), SIBLING_ELEMENT.get(sid)} - {None}:
                    vals = codes(c, n)
                    if vals:
                        q[n] = vals
                out.append({"segment": sid, "usage": text(c, "usage"),
                            "max_use": count(text(c, "max_use")), "pos": text(c, "pos"),
                            "_q": q})
            elif c.tag == "loop":
                lid = c.get("xid")
                if text(c, "usage") == "N":
                    continue
                if lid in WRAPPERS:
                    out.extend(self.raw_body(c))
                    continue
                out.append({"loop": lid, "usage": text(c, "usage"),
                            "repeat": count(text(c, "repeat")), "_node": c})
        return out

    def define_loop(self, node: ET.Element, parent_level: str | None) -> None:
        lid = node.get("xid")
        body = self.finish_body(self.raw_body(node), lid, parent_level)
        first = body[0]
        trig_el = TRIGGER_ELEMENT.get(first["segment"])
        trigger = {"segment": first["segment"]}
        if "values" in first:
            trigger["values"] = [v for v in first["values"] if v["element"] == trig_el]
            first["values"] = trigger["values"]
        loop = {"name": text(node, "name"), "trigger": trigger, "body": body}
        if lid in self.loops:
            if self.loops[lid] != loop:
                raise SystemExit(f"loop {lid} appears twice with different structure")
            return
        self.loops[lid] = loop

    def finish_body(self, raw: list[dict], owner: str, parent_level: str | None) -> list[dict]:
        level = None
        if raw and raw[0].get("segment") == "HL":
            level = raw[0]["_q"].get(3, [None])[0]
            if level is not None:
                self.levels[level] = {"loop": owner,
                                      "parents": [parent_level] if parent_level else []}
        items = self.merge(raw)
        counts: dict[str, int] = {}
        for it in items:
            if "segment" in it:
                counts[it["segment"]] = counts.get(it["segment"], 0) + 1
        out = []
        for k, it in enumerate(items):
            if "loop" in it:
                self.define_loop(it["_node"], level or parent_level)
                out.append({"loop": it["loop"], "usage": it["usage"], "repeat": it["repeat"]})
                continue
            sid = it["segment"]
            self.used_segments.add(sid)
            entry = {"segment": sid, "usage": it["usage"], "max_use": it["max_use"],
                     "pos": it["pos"]}
            keep: dict[int, list[str]] = {}
            if k == 0 and TRIGGER_ELEMENT.get(sid) in it["_q"]:
                keep[TRIGGER_ELEMENT[sid]] = it["_q"][TRIGGER_ELEMENT[sid]]
            if counts[sid] > 1 and SIBLING_ELEMENT.get(sid) in it["_q"]:
                keep[SIBLING_ELEMENT[sid]] = it["_q"][SIBLING_ELEMENT[sid]]
            if keep:
                entry["values"] = [{"element": n, "in": v} for n, v in sorted(keep.items())]
            out.append(entry)
        return out

    @staticmethod
    def merge(raw: list[dict]) -> list[dict]:
        """Merge same-ID, same-pos segment variants that qualifiers cannot tell apart."""
        out: list[dict] = []
        i = 0
        while i < len(raw):
            it = raw[i]
            if "segment" not in it:
                out.append(it)
                i += 1
                continue
            j = i + 1
            while j < len(raw) and raw[j].get("segment") == it["segment"] \
                    and raw[j].get("pos") == it["pos"]:
                j += 1
            group = raw[i:j]
            el = SIBLING_ELEMENT.get(it["segment"])
            sets = [set(g["_q"].get(el, [])) for g in group]
            distinct = all(sets) and all(not (a & b) for x, a in enumerate(sets)
                                         for b in sets[x + 1:])
            if len(group) == 1 or distinct:
                out.extend(group)
            else:
                out.append({"segment": it["segment"],
                            "usage": "R" if any(g["usage"] == "R" for g in group) else "S",
                            "max_use": None if any(g["max_use"] is None for g in group)
                            else sum(g["max_use"] for g in group),
                            "pos": it["pos"], "_q": {}, "_merged": len(group)})
            i = j
        return out


def build(xml_path: str, shapes_path: str) -> dict:
    raw = Path(xml_path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != PYX12_SHA256:
        raise SystemExit(f"pyx12 map sha256 {digest} != pinned {PYX12_SHA256}")
    shapes_raw = Path(shapes_path).read_bytes()
    shapes = json.loads(shapes_raw)
    root = ET.fromstring(raw)
    st_loop = root.find(".//loop[@xid='ST_LOOP']")
    b = Builder(shapes["segments"])
    transaction = b.finish_body(b.raw_body(st_loop), "transaction", None)
    transaction[0]["values"] = [{"element": 1, "in": ["837"]}]

    missing = sorted(b.used_segments - set(shapes["segments"]))
    if missing:
        raise SystemExit(f"no segment shape for {missing}")
    segments = {}
    for sid in sorted(b.used_segments):
        s = shapes["segments"][sid]
        segments[sid] = {"max_elements": s["max_elements"], "mandatory": s["mandatory"],
                         "composites": s["composites"], "repeatable": s["repeatable"],
                         "src": "stedi-005010", "url": s["source_url"]}

    return {
        "format": 1,
        "id": "837p-005010X222A1",
        "version": "0.1.0",
        "status": "draft-unverified",
        "transaction_set": "837",
        "x12_release": "005010",
        "guide_ref": "005010X222A1",
        "match": {"ST01": "837", "ST03": "005010X222A1"},
        "provenance": {
            "generated_by": "tools/build_837p_dictionary.py",
            "sources": {
                "stedi-005010": ("Stedi X12 Release 5010 public segment reference, "
                                 "https://www.stedi.com/edi/x12-005010/segment/<ID>; "
                                 "snapshot tools/sources/005010-segment-shapes.json sha256 "
                                 + hashlib.sha256(shapes_raw).hexdigest()),
                "pyx12-x222a1": (f"pyx12 map {PYX12_URL} sha256 {PYX12_SHA256}. "
                                 + PYX12_LICENSE),
            },
            "cross_checks": ["Loop usage/repeat and segment usage/max_use compared against "
                             "Stedi public HIPAA page https://www.stedi.com/edi/hipaa/"
                             "transaction-set/837-Q1 (labelled X222A2): all matched."],
            "scope_note": ("Structural skeleton only: loop IDs, segment order and position, "
                           "usage, repeats, identifying qualifiers. Not a transcription of "
                           "the implementation guide and not a conformance claim."),
        },
        "segments": segments,
        "loops": b.loops,
        "hierarchy": {"levels": dict(sorted(b.levels.items()))},
        "transaction": {"body": transaction},
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pyx12_xml")
    ap.add_argument("--shapes", default="tools/sources/005010-segment-shapes.json")
    ap.add_argument("--out", default="x12validator/dictionaries/837p-005010X222A1.json")
    a = ap.parse_args(argv)
    doc = build(a.pyx12_xml, a.shapes)
    Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {a.out}: {len(doc['segments'])} segments, {len(doc['loops'])} loops",
          file=sys.stderr)


if __name__ == "__main__":
    main()
