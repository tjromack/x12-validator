"""HL pointer checks (Phase 4), through validate() with the real 837P dictionary
and directly on check_hierarchy() for cases the loop tree cannot reach."""

from __future__ import annotations

from helpers import CLEAN_837P_BODY as BODY, interchange, interchange_837p

from x12validator.core import validate
from x12validator.dictionaries import load_default
from x12validator.hierarchy import check_hierarchy
from x12validator.tokenizer import tokenize

DICTS = load_default()
H = DICTS.dictionaries[0].hierarchy
HL1, HL2 = 8, 13  # segment indices of the two HLs in the clean body


def run(hl1="HL*1**20*1", hl2="HL*2*1*22*0"):
    body = [hl1 if s == "HL*1**20*1" else hl2 if s == "HL*2*1*22*0" else s for s in BODY]
    return validate(interchange_837p(body), DICTS)


def summary(r):
    return [(f.code, f.segment_index, f.element, f.expected, f.actual) for f in r.findings]


def hl_only(*hls: str):
    return check_hierarchy(tokenize(interchange(*hls)).segments, H)


def test_clean_pointers():
    assert run().findings == ()


def test_non_sequential_id():
    assert summary(run(hl2="HL*3*1*22*0")) == [("hl.non_sequential_id", HL2, 1, "2", "3")]


def test_non_sequential_resyncs_instead_of_cascading():
    fs = hl_only("HL*1**20*1", "HL*3*1*22*1", "HL*4*3*23*0")
    assert [(f.code, f.segment_index) for f in fs] == [("hl.non_sequential_id", 3)]


def test_unknown_parent_and_the_orphaned_child_code():
    assert summary(run(hl2="HL*2*9*22*0")) == [
        ("hl.child_code_mismatch", HL1, 4, "0", "1"),
        ("hl.unknown_parent", HL2, 2, None, "9"),
    ]


def test_missing_parent_pointer_on_a_level_that_needs_one():
    assert summary(run(hl2="HL*2**22*0")) == [
        ("hl.child_code_mismatch", HL1, 4, "0", "1"),
        ("hl.unknown_parent", HL2, 2, None, "empty"),
    ]


def test_child_code_says_children_but_none_follow():
    assert summary(run(hl2="HL*2*1*22*1")) == [("hl.child_code_mismatch", HL2, 4, "0", "1")]


def test_invalid_parent_level():
    # A patient (23) HL whose parent is the billing provider (20), not a subscriber (22).
    fs = hl_only("HL*1**20*1", "HL*2*1*22*0", "HL*3*1*23*0")
    assert [(f.code, f.segment_index, f.element, f.expected, f.actual) for f in fs] == [
        ("hl.invalid_parent_level", 4, 2, "22", "20")]


def test_top_level_with_a_parent_pointer():
    fs = hl_only("HL*1**20*1", "HL*2*1*20*0")
    assert [(f.code, f.segment_index, f.expected, f.actual) for f in fs] == [
        ("hl.invalid_parent_level", 3, "none", "20")]


def test_pointer_forward_is_unknown():
    fs = hl_only("HL*1*2*20*0", "HL*2**20*0")
    assert [(f.code, f.segment_index, f.actual) for f in fs] == [
        ("hl.unknown_parent", 2, "2")]


def test_open_set_does_not_judge_children_past_the_cut():
    segs = tokenize(interchange("HL*1**20*1")).segments
    assert check_hierarchy(segs, H, closed=False) == []
    assert [f.code for f in check_hierarchy(segs, H)] == ["hl.child_code_mismatch"]
