"""The packaged 837P dictionary: loads cleanly, is consistent with its committed sources,
and is held to the release gate (design 02 §2, §5.7)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from helpers import interchange

from x12validator.core import validate
from x12validator.dictionaries import load_default
from x12validator.dictionary import DRAFT

ROOT = Path(__file__).parent.parent
DICT_FILE = ROOT / "x12validator" / "dictionaries" / "837p-005010X222A1.json"
SHAPES_FILE = ROOT / "tools" / "sources" / "005010-segment-shapes.json"
sys.path.insert(0, str(ROOT / "tools"))


@pytest.fixture(scope="module")
def d837():
    (d,) = [d for d in load_default().dictionaries if d.id == "837p-005010X222A1"]
    return d


def test_loads_through_integrity_checks(d837):
    assert d837.transaction_set == "837" and d837.guide_ref == "005010X222A1"
    assert len(d837.loops) == 38
    assert {k: v.loop for k, v in d837.hierarchy.levels.items()} == {
        "20": "2000A", "22": "2000B", "23": "2000C"}


def test_provenance_matches_committed_shapes_snapshot():
    doc = json.loads(DICT_FILE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(SHAPES_FILE.read_bytes()).hexdigest()
    assert digest in doc["provenance"]["sources"]["stedi-005010"]


def test_segment_shapes_match_snapshot_exactly():
    doc = json.loads(DICT_FILE.read_text(encoding="utf-8"))
    shapes = json.loads(SHAPES_FILE.read_text(encoding="utf-8"))["segments"]
    for sid, s in doc["segments"].items():
        snap = shapes[sid]
        assert (s["max_elements"], s["mandatory"], s["composites"], s["repeatable"]) == (
            snap["max_elements"], snap["mandatory"], snap["composites"], snap["repeatable"]), sid


def test_builder_pins_the_hash_cited_in_provenance():
    from build_837p_dictionary import PYX12_SHA256
    doc = json.loads(DICT_FILE.read_text(encoding="utf-8"))
    assert PYX12_SHA256 in doc["provenance"]["sources"]["pyx12-x222a1"]


def test_2300_is_placed_under_both_subscriber_and_patient_levels(d837):
    def placed(loop_id):
        return {lid: u.usage for lid, l in d837.loops.items() for u in l.body
                if getattr(u, "loop", None) == loop_id}
    assert placed("2300") == {"2000B": "S", "2000C": "R"}


def test_real_dictionary_shape_rules_fire_with_positions():
    body = ["BHT*0019*00*0123*20260101*1200*CH",
            "SV1*HC:99213*40*UN*1***1",        # composite SV101 allowed
            "CLM*A:B*100",                     # CLM01 is not a composite
            "LX*1*2"]                          # LX has 1 element
    data = interchange("GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*1*X*005010X222A1",
                       "ST*837*0001*005010X222A1", *body, "SE*6*0001", "GE*1*1",
                       "IEA*1*000000001")
    r = validate(data, load_default())
    shape = {"ele.unexpected_component", "ele.too_many_elements"}
    got = [(f.code, f.segment_index, f.segment_id, f.element, f.component) for f in r.findings
           if f.code in shape]  # the body is not a valid loop structure; the walker says so too
    assert got == [("ele.unexpected_component", 6, "CLM", 1, 2),
                   ("ele.too_many_elements", 7, "LX", 2, None)]
    assert r.dictionary.startswith("837p-005010X222A1@0.1.0+sha256:")


@pytest.mark.release
def test_release_gate_dictionaries_are_verified():
    for d in load_default().dictionaries:
        assert d.status != DRAFT, f"{d.id} is still {DRAFT}"
        assert not any("[TKTK]" in s for s in d.sources.values()), d.id
