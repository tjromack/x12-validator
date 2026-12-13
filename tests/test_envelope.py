"""Envelope pass (Phase 2): nesting, control numbers, counts, ISA widths, context join."""

from __future__ import annotations

import pytest

from helpers import interchange

import x12validator.core as v
from x12validator.model import Anchor, Finding, Severity

GS = "GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*1*X*005010X222A1"
ST = "ST*837*0001*005010X222A1"
SE = "SE*2*0001"
GE = "GE*1*1"
IEA = "IEA*1*000000001"


@pytest.fixture
def run():
    def go(*segments: str, **kw):
        return v.validate(interchange(*segments, **kw))
    return go


def only(report, code: str) -> Finding:
    matches = [f for f in report.findings if f.code == code]
    assert len(matches) == 1, f"expected one {code}, got {[f.code for f in report.findings]}"
    return matches[0]


def pos(f: Finding) -> tuple:
    return (f.segment_index, f.segment_id, f.anchor, f.element)


# --- clean ---------------------------------------------------------------

def test_clean_envelope_has_no_findings(run):
    r = run(GS, ST, SE, GE, IEA)
    assert r.findings == () and r.ok
    assert r.segment_count == 6
    assert r.transactions == ("837:005010X222A1",)


def test_clean_with_body_segments_and_line_breaks(run):
    r = run(GS, ST, "BHT*0019*00*0123*20260101*1200*CH", "SE*3*0001", GE, IEA, sep="\r\n")
    assert r.findings == ()


def test_multiple_sets_and_groups_reconcile(run):
    r = run(GS, ST, SE, "ST*837*0002*005010X222A1", "SE*2*0002", "GE*2*1",
            "GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*2*X*005010X222A1",
            ST, SE, "GE*1*2", "IEA*2*000000001")
    assert r.findings == ()
    assert len(r.transactions) == 3


# --- ISA widths ----------------------------------------------------------

def test_isa_width_reports_each_wrong_element(run):
    r = run(GS, ST, SE, GE, IEA, widths_ok=False)
    widths = {f.element: (f.expected, f.actual) for f in r.findings if f.code == "env.isa_width"}
    # Unpadded: ISA02/ISA04 empty, ISA06 "SUBMITTERID" (11), ISA08 "RECEIVERID" (10).
    assert widths == {2: ("10", "0"), 4: ("10", "0"), 6: ("15", "11"), 8: ("15", "10")}
    assert all(f.segment_index == 1 and f.segment_id == "ISA"
               for f in r.findings if f.code == "env.isa_width")


# --- control numbers -----------------------------------------------------

def test_st_se_control_mismatch(run):
    f = only(run(GS, ST, "SE*2*0002", GE, IEA), "env.st_se_control_mismatch")
    assert pos(f) == (4, "SE", Anchor.AT, 2)
    assert (f.expected, f.actual) == ("0001", "0002")


def test_gs_ge_control_mismatch(run):
    f = only(run(GS, ST, SE, "GE*1*2", IEA), "env.gs_ge_control_mismatch")
    assert pos(f) == (5, "GE", Anchor.AT, 2)
    assert (f.expected, f.actual) == ("1", "2")


def test_isa_iea_control_mismatch(run):
    data = interchange(GS, ST, SE, GE, "IEA*1*000000002")
    f = only(v.validate(data), "env.isa_iea_control_mismatch")
    assert pos(f) == (6, "IEA", Anchor.AT, 2)
    assert (f.expected, f.actual) == ("000000001", "000000002")
    assert data[f.offset:f.offset + 9] == "000000002"


def test_control_compared_exactly_not_numerically(run):
    f = only(run(GS, ST, SE, GE, "IEA*1*1"), "env.isa_iea_control_mismatch")
    assert (f.expected, f.actual) == ("000000001", "1")


# --- counts --------------------------------------------------------------

def test_se_count_mismatch(run):
    data = interchange(GS, ST, "BHT*0019", "SE*2*0001", GE, IEA)
    f = only(v.validate(data), "env.se_count_mismatch")
    assert pos(f) == (5, "SE", Anchor.AT, 1)
    assert (f.expected, f.actual) == ("3", "2")
    assert data[f.offset] == "2"
    assert f.position_in_set == 3 and f.transaction_control == "0001"


def test_se_count_absent_or_non_numeric(run):
    f = only(run(GS, ST, "SE", GE, IEA), "env.se_count_mismatch")
    assert (f.element, f.actual) == (1, "absent")
    f = only(run(GS, ST, "SE*TWO*0001", GE, IEA), "env.se_count_mismatch")
    assert f.actual == "TWO"


def test_empty_segment_is_not_counted_by_se01(run):
    data = interchange(GS, ST).replace(ST + "~", ST + "~~") + "SE*2*0001~GE*1*1~" + IEA + "~"
    r = v.validate(data)
    assert [f.code for f in r.findings] == ["tok.empty_segment"]


def test_ge_set_count(run):
    f = only(run(GS, ST, SE, "GE*2*1", IEA), "env.ge_set_count")
    assert pos(f) == (5, "GE", Anchor.AT, 1)
    assert (f.expected, f.actual) == ("1", "2")


def test_iea_group_count(run):
    f = only(run(GS, ST, SE, GE, "IEA*3*000000001"), "env.iea_group_count")
    assert pos(f) == (6, "IEA", Anchor.AT, 1)
    assert (f.expected, f.actual) == ("1", "3")


# --- missing trailers ----------------------------------------------------

def test_missing_se_anchored_before_the_ge_that_proves_it(run):
    r = run(GS, ST, "BHT*0019", GE, IEA)
    f = only(r, "env.missing_se")
    assert pos(f) == (5, "GE", Anchor.BEFORE, None)
    assert f.expected == "SE"
    assert [x.code for x in r.findings] == ["env.missing_se"]  # GE/IEA still reconcile


def test_missing_se_before_next_st(run):
    r = run(GS, ST, "ST*837*0002*005010X222A1", "SE*2*0002", "GE*2*1", IEA)
    f = only(r, "env.missing_se")
    assert pos(f) == (4, "ST", Anchor.BEFORE, None)
    assert [x.code for x in r.findings] == ["env.missing_se"]


def test_missing_ge_anchored_before_iea(run):
    f = only(run(GS, ST, SE, IEA), "env.missing_ge")
    assert pos(f) == (5, "IEA", Anchor.BEFORE, None)


def test_missing_ge_before_next_gs(run):
    gs2 = "GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*2*X*005010X222A1"
    r = run(GS, ST, SE, gs2, ST, SE, "GE*1*2", "IEA*2*000000001")
    f = only(r, "env.missing_ge")
    assert pos(f) == (5, "GS", Anchor.BEFORE, None)


def test_missing_iea_anchored_after_last_segment(run):
    f = only(run(GS, ST, SE, GE), "env.missing_iea")
    assert pos(f) == (5, "GE", Anchor.AFTER, None)


def test_truncated_transaction_reports_every_open_level_after_last(run):
    data = interchange(GS, ST) + "BHT*0019*0"
    r = v.validate(data)
    assert [(f.code, f.segment_index, f.anchor) for f in r.findings] == [
        ("tok.unterminated_segment", 4, Anchor.AT),
        ("env.missing_ge", 4, Anchor.AFTER),
        ("env.missing_iea", 4, Anchor.AFTER),
        ("env.missing_se", 4, Anchor.AFTER),
    ]
    se = only(r, "env.missing_se")
    assert se.transaction_control == "0001" and se.position_in_set == 2


# --- out-of-place segments -----------------------------------------------

def test_st_outside_group(run):
    f = only(run(ST, SE, IEA), "env.unexpected_envelope_segment")
    assert pos(f) == (2, "ST", Anchor.AT, None)


def test_se_without_st(run):
    f = only(run(GS, SE, GE, IEA), "env.unexpected_envelope_segment")
    assert pos(f) == (3, "SE", Anchor.AT, None)


def test_ge_without_gs(run):
    r = run(GE, IEA)
    f = only(r, "env.unexpected_envelope_segment")
    assert pos(f) == (2, "GE", Anchor.AT, None)


def test_second_isa_before_iea(run):
    from helpers import isa
    data = interchange(GS, ST, SE, GE) + isa() + IEA + "~"
    f = only(v.validate(data), "env.unexpected_envelope_segment")
    assert pos(f) == (6, "ISA", Anchor.AT, None)


def test_segment_outside_transaction(run):
    f = only(run(GS, "BHT*0019", ST, SE, GE, IEA), "env.segment_outside_transaction")
    assert pos(f) == (3, "BHT", Anchor.AT, None)
    assert f.group_control == "1" and f.transaction_control is None


def test_content_after_iea_reported_once(run):
    r = run(GS, ST, SE, GE, IEA, "GS*HC", "ST*837*0002")
    f = only(r, "env.content_after_iea")
    assert pos(f) == (7, "GS", Anchor.AT, None)
    assert [x.code for x in r.findings] == ["env.content_after_iea"]


# --- context join --------------------------------------------------------

def test_tokenizer_findings_get_envelope_context(run):
    r = run(GS, ST, "BHT*00\x0119", "SE*3*0001", GE, IEA)
    f = only(r, "tok.invalid_character")
    assert (f.group_control, f.transaction_control, f.position_in_set) == ("1", "0001", 2)


def test_findings_outside_sets_have_no_set_context(run):
    f = only(run(GS, ST, SE, "GE*1*9", IEA), "env.gs_ge_control_mismatch")
    assert (f.group_control, f.transaction_control, f.position_in_set) == ("1", None, None)


def test_fatal_tokenizer_result_skips_envelope():
    r = v.validate("not an interchange")
    assert [f.code for f in r.findings] == ["tok.no_isa"]
    assert r.segment_count == 0 and not r.ok


@pytest.mark.parametrize("index, seg_id", [(99, "IEA"), (2, "IEA")])
def test_position_contract_violation_is_a_hard_error(monkeypatch, index, seg_id):
    from x12validator.envelope import EnvelopeResult, check_envelope

    def bogus(segments):
        real = check_envelope(segments)
        bad = Finding(code="env.missing_iea", severity=Severity.ERROR,
                      segment_index=index, segment_id=seg_id, anchor=Anchor.AT)
        return EnvelopeResult((bad,), real.contexts, real.transactions)

    monkeypatch.setattr(v, "check_envelope", bogus)
    with pytest.raises(v.PositionContractError):
        v.validate(interchange(GS, ST, SE, GE, IEA))
