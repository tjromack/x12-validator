"""Segment pass (Phase 3): base-shape rules applied through a mini dictionary."""

from __future__ import annotations

import pytest

from helpers import interchange, mini_dictionary

from x12validator.core import validate
from x12validator.dictionary import make_set, parse_dictionary
from x12validator.model import Anchor, Finding, Severity

DICTS = make_set([parse_dictionary(mini_dictionary())])
GS = "GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*1*X*005010X222A1"
ST = "ST*837*0001*005010X222A1"
BHT = "BHT*0019*00"
HL = "HL*1**20"
NM1 = "NM1*85*2*ACME"
VALID = (BHT, HL, NM1)  # structurally complete for the mini dictionary


def run(*body: str):
    se = f"SE*{len(body) + 2}*0001"
    return validate(interchange(GS, ST, *body, se, "GE*1*1", "IEA*1*000000001"), DICTS)


def only(report, code: str) -> Finding:
    matches = [f for f in report.findings if f.code == code]
    assert len(matches) == 1, f"expected one {code}, got {[f.code for f in report.findings]}"
    return matches[0]


def test_clean_body_has_no_findings_and_names_the_dictionary():
    r = run(*VALID, "HI*ABK:A00*ABF:B00", "DMG*D8*1***A^B")
    assert r.findings == ()
    assert r.dictionary.startswith("test-837@0.0.1+sha256:")


def test_unknown_segment():
    f = only(run(BHT, "ZZZ*1"), "seg.unknown_id")
    assert (f.segment_index, f.segment_id, f.anchor, f.element) == (5, "ZZZ", Anchor.AT, None)
    assert f.transaction_control == "0001" and f.position_in_set == 3


def test_malformed_id_is_not_also_unknown():
    r = run(*VALID, "zz*1")
    assert [f.code for f in r.findings] == ["tok.malformed_segment_id"]


def test_too_many_elements_points_at_first_extra_element():
    data_seg = "HL*1**20*1*X*Y"
    r = run(BHT, data_seg)
    f = only(r, "ele.too_many_elements")
    assert (f.segment_index, f.element, f.expected, f.actual) == (5, 5, "4", "6")


def test_missing_mandatory_absent_and_empty():
    r = run(BHT, "HL*1")  # HL03 absent
    f = only(r, "ele.missing_mandatory")
    assert (f.segment_index, f.element, f.actual) == (5, 3, "absent")
    r = run(BHT, "HL***20")  # HL01 empty
    f = only(r, "ele.missing_mandatory")
    assert (f.element, f.actual) == (1, "empty")


def test_component_separator_in_simple_element():
    r = run(BHT, "NM1*85*2*AC:ME")
    f = only(r, "ele.unexpected_component")
    assert (f.segment_index, f.element, f.component, f.repetition) == (5, 3, 2, None)


def test_component_in_second_repetition_names_the_repetition():
    r = run(BHT, "NM1*85*2*A^B:C")
    f = only(r, "ele.unexpected_component")
    assert (f.element, f.component, f.repetition) == (3, 2, 2)


def test_repetition_separator_in_non_repeating_element():
    r = run(BHT, "NM1*85*2*A^B")
    f = only(r, "ele.unexpected_repetition")
    assert (f.segment_index, f.element, f.repetition) == (5, 3, 2)


def test_composites_and_repeats_where_allowed_are_clean():
    assert run(*VALID, "HI*ABK:A00", "DMG*D8*1***A:1^B:2").findings == ()


def test_trailing_separator_is_a_warning_at_first_trailing_empty():
    r = run(BHT, HL, "NM1*85*2*ACME**")
    f = only(r, "ele.trailing_separator")
    assert f.severity == Severity.WARNING and r.ok
    assert (f.segment_index, f.element) == (6, 4)


def test_unsupported_transaction_skips_dictionary_rules_but_not_envelope():
    data = interchange(GS, "ST*835*0001*005010X221A1", "ZZZ*1", "SE*3*0009", "GE*1*1",
                       "IEA*1*000000001")
    r = validate(data, DICTS)
    assert [f.code for f in r.findings] == ["env.unsupported_transaction",
                                            "env.st_se_control_mismatch"]
    f = r.findings[0]
    assert (f.segment_index, f.segment_id, f.element, f.actual) == (3, "ST", 1, "835:005010X221A1")
    assert r.dictionary is None


def test_segments_outside_a_set_are_not_dictionary_checked():
    data = interchange(GS, "ZZZ*1", ST, *VALID, "SE*5*0001", "GE*1*1", "IEA*1*000000001")
    r = validate(data, DICTS)
    assert [f.code for f in r.findings] == ["env.segment_outside_transaction"]


def test_cut_off_set_is_still_checked_up_to_the_cut():
    data = interchange(GS, ST, "ZZZ*1", "GE*1*1", "IEA*1*000000001")
    codes = [f.code for f in validate(data, DICTS).findings]
    assert codes == ["seg.unknown_id", "env.missing_se"]


def test_without_dictionaries_only_envelope_runs():
    data = interchange(GS, ST, "ZZZ*1", "SE*3*0001", "GE*1*1", "IEA*1*000000001")
    assert validate(data).findings == ()
