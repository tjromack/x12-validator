"""Tokenizer contract tests: one group per point in docs/design/01-parsing-contract.md §2-§4."""

from __future__ import annotations

import pytest

from helpers import SIMPLE, codes, interchange, isa, only

from x12validator.model import Anchor, Severity
from x12validator.tokenizer import ISA_LENGTH


# --- §3 delimiter discovery ---------------------------------------------

def test_delimiters_read_from_fixed_isa_offsets(tok):
    r = tok(interchange(*SIMPLE))
    d = r.delimiters
    assert (d.element, d.repetition, d.component, d.segment) == ("*", "^", ":", "~")
    assert d.repetition_source == "isa11"
    assert r.findings == ()


def test_custom_delimiters_including_newline_terminator(tok):
    data = interchange("GS|HC|A", "ST|837|0001", elem="|", comp=">", rep="!", term="\n")
    r = tok(data)
    assert (r.delimiters.element, r.delimiters.component, r.delimiters.segment) == ("|", ">", "\n")
    assert [s.id for s in r.segments] == ["ISA", "GS", "ST"]
    assert r.findings == ()


def test_pre_5010_isa11_disables_repetition(tok):
    r = tok(interchange("N3*A^B", rep="U"))
    assert r.delimiters.repetition is None
    assert r.delimiters.repetition_source.startswith("disabled:")
    assert r.segments[1].elements[0].repetitions == (("A^B",),)


def test_fallback_when_isa_widths_are_wrong(tok):
    # Unpadded ISA: fixed offsets miss, but 16 separators are still findable.
    r = tok(interchange(*SIMPLE, widths_ok=False))
    assert (r.delimiters.element, r.delimiters.component, r.delimiters.segment) == ("*", ":", "~")
    assert [s.id for s in r.segments][:2] == ["ISA", "GS"]
    assert not any(c.startswith("tok.") for c in codes(r))  # width is env.isa_width, not tok


def test_input_not_starting_with_isa_is_fatal(tok):
    r = tok("GS*HC~ST*837~")
    assert r.delimiters is None and r.segments == ()
    f = only(r, "tok.no_isa")
    assert (f.segment_index, f.segment_id, f.actual) == (1, "GS*", "GS*")


def test_leading_whitespace_is_not_isa(tok):
    assert codes(tok("\n" + interchange(*SIMPLE))) == ["tok.no_isa"]


@pytest.mark.parametrize("kw, element", [
    ({"comp": "A"}, 16),     # alphanumeric component separator
    ({"comp": "*"}, 16),     # component reuses the element separator
    ({"term": ":"}, None),   # terminator reuses the component separator
    ({"term": "Z"}, None),   # alphanumeric terminator
])
def test_bad_delimiters_are_fatal_and_name_their_source(tok, kw, element):
    r = tok(isa(**kw) + "GS*HC~")
    f = only(r, "tok.bad_delimiters")
    assert r.delimiters is None and r.segments == ()
    assert (f.segment_index, f.segment_id, f.element) == (1, "ISA", element)


def test_truncated_isa_is_fatal(tok):
    r = tok(isa()[:60])
    f = only(r, "tok.bad_delimiters")
    assert f.element == 16


def test_isa_missing_its_terminator_is_fatal(tok):
    r = tok(isa()[:-1])
    assert codes(r) == ["tok.bad_delimiters"]


# --- §2 input and decoding ----------------------------------------------

def test_bytes_and_str_give_identical_offsets(tok):
    text = interchange(*SIMPLE, sep="\r\n")
    a, b = tok(text), tok(text.encode("latin-1"))
    assert a.segments == b.segments


def test_utf8_bom_is_skipped_with_warning_and_offsets_stay_byte_offsets(tok):
    data = b"\xef\xbb\xbf" + interchange(*SIMPLE).encode("ascii")
    r = tok(data)
    f = only(r, "tok.bom")
    assert f.severity == Severity.WARNING and f.segment_index == 1
    assert r.segments[0].offset == 3
    assert r.segments[1].offset == 3 + ISA_LENGTH


def test_non_ascii_byte_is_reported_with_element_and_offset(tok):
    data = interchange("NM1*85*2*ACME\xe9CO").encode("latin-1")
    f = only(tok(data), "tok.invalid_character")
    assert (f.segment_index, f.segment_id, f.element) == (2, "NM1", 3)
    assert f.actual == "U+00E9"
    assert f.offset == ISA_LENGTH + len("NM1*85*2*ACME")


# --- §4 segments and positions ------------------------------------------

def test_segment_index_is_1_based_with_isa_first(tok):
    r = tok(interchange(*SIMPLE))
    assert [(s.index, s.id) for s in r.segments] == [
        (1, "ISA"), (2, "GS"), (3, "ST"), (4, "SE"), (5, "GE"), (6, "IEA")]


def test_line_breaks_between_segments_get_no_index(tok):
    flat, lined = tok(interchange(*SIMPLE)), tok(interchange(*SIMPLE, sep="\r\n"))
    assert [s.id for s in flat.segments] == [s.id for s in lined.segments]
    assert lined.findings == ()
    assert lined.segments[1].offset == ISA_LENGTH + 2  # after "\r\n"


def test_segment_offsets_and_ends_are_literal(tok):
    data = interchange("N3*ADDR LINE", "N4*CITY*ST*00000")
    r = tok(data)
    n3, n4 = r.segments[1], r.segments[2]
    assert data[n3.offset:n3.end] == "N3*ADDR LINE~"
    assert data[n4.offset:n4.end] == "N4*CITY*ST*00000~"


def test_element_numbering_matches_reference_designators(tok):
    seg = tok(interchange("NM1*85*2*ACME")).segments[1]
    assert seg.element(1).raw == "85"   # NM101
    assert seg.element(3).raw == "ACME"  # NM103
    with pytest.raises(ValueError):
        seg.element(0)


def test_absent_is_not_empty(tok):
    seg = tok(interchange("NM1*85*2**")).segments[1]
    assert seg.element(3).raw == "" and seg.element(4).raw == ""  # present, empty
    assert seg.element(5) is None                                  # absent
    assert seg.trailing_separator is True


def test_segment_with_no_elements(tok):
    seg = tok(interchange("LX")).segments[1]
    assert seg.elements == () and seg.element(1) is None and not seg.trailing_separator


def test_element_offsets_point_at_element_start(tok):
    data = interchange("NM1*85**ACME")
    seg = tok(data).segments[1]
    assert [data[e.offset:e.offset + len(e.raw)] for e in seg.elements] == ["85", "", "ACME"]
    assert seg.elements[1].offset == seg.elements[2].offset - 1


def test_components_and_repetitions_split(tok):
    seg = tok(interchange("HI*ABK:A00^ABF:B00*ABF:C00")).segments[1]
    assert seg.element(1).repetitions == (("ABK", "A00"), ("ABF", "B00"))
    assert seg.element(2).repetitions == (("ABF", "C00"),)


def test_isa_is_never_split_on_its_own_separators(tok):
    s = tok(interchange(*SIMPLE)).segments[0]
    assert len(s.elements) == 16
    assert s.element(11).repetitions == (("^",),)
    assert s.element(16).repetitions == ((":",),)
    assert s.element(6).raw == "SUBMITTERID    "  # fixed-width padding preserved


# --- §4 empty / unterminated / malformed --------------------------------

def test_empty_segment_gets_no_index_and_is_anchored_before_next(tok):
    data = interchange("N3*A") + "~" + "N4*B~"
    r = tok(data)
    assert [s.id for s in r.segments] == ["ISA", "N3", "N4"]
    f = only(r, "tok.empty_segment")
    assert (f.segment_index, f.segment_id, f.anchor) == (3, "N4", Anchor.BEFORE)
    assert f.offset == data.index("~~") + 1


def test_trailing_empty_segment_is_anchored_after_last(tok):
    r = tok(interchange(*SIMPLE) + "~")
    f = only(r, "tok.empty_segment")
    assert (f.segment_index, f.segment_id, f.anchor) == (6, "IEA", Anchor.AFTER)


def test_unterminated_final_segment_is_still_a_segment(tok):
    data = interchange(*SIMPLE[:3]) + "SE*2*00"
    r = tok(data)
    last = r.segments[-1]
    assert (last.index, last.id, last.terminated, last.end) == (5, "SE", False, len(data))
    f = only(r, "tok.unterminated_segment")
    assert (f.segment_index, f.anchor, f.expected, f.offset) == (5, Anchor.AT, "~", last.offset)


def test_terminated_segments_say_so(tok):
    assert all(s.terminated for s in tok(interchange(*SIMPLE)).segments)


@pytest.mark.parametrize("seg_id", ["n3", "N", "N3X4", "3N", "N-3"])
def test_malformed_segment_id(tok, seg_id):
    r = tok(interchange(f"{seg_id}*A"))
    f = only(r, "tok.malformed_segment_id")
    assert (f.segment_index, f.segment_id, f.element) == (2, seg_id, None)


def test_unrecognized_but_well_formed_id_is_not_a_tokenizer_finding(tok):
    assert tok(interchange("ZZZ*A")).findings == ()  # seg.unknown_id is a dictionary rule


# --- §4.1 missing terminator mid-stream ---------------------------------

@pytest.mark.parametrize("brk", ["\n", "\r\n"])
def test_missing_terminator_in_one_segment_per_line_layout(tok, brk):
    data = isa() + brk + f"N3*ADDR LINE~{brk}N4*CITY*ST*00000{brk}REF*EI*000000000~{brk}"
    r = tok(data)
    assert [s.id for s in r.segments] == ["ISA", "N3", "N4"]  # not repaired, not split
    f = only(r, "tok.missing_terminator_suspected")
    assert (f.segment_index, f.segment_id, f.element, f.actual) == (3, "N4", 3, "REF")
    assert data[f.offset] == brk[0]


def test_line_break_inside_element_without_following_id_is_invalid_character(tok):
    f = only(tok(interchange("N3*ADDR\nLINE TWO*X")), "tok.invalid_character")
    assert (f.segment_index, f.element, f.actual) == (2, 1, "U+000A")


def test_control_character_reports_component_position(tok):
    f = only(tok(interchange("CLM*X*1***11:B\x01:1")), "tok.invalid_character")
    assert (f.element, f.component, f.repetition) == (5, 2, None)


def test_control_character_reports_repetition_position(tok):
    f = only(tok(interchange("HI*ABK:A00^ABF:B\x0200")), "tok.invalid_character")
    assert (f.element, f.repetition, f.component) == (1, 2, 2)


# --- ordering -----------------------------------------------------------

def test_findings_are_deterministically_ordered(tok):
    data = interchange("N3*A\x01", "n4*B") + "~" + "N4*\x02"
    r1, r2 = tok(data), tok(data)
    assert r1.findings == r2.findings
    assert [(f.segment_index, f.code) for f in r1.findings] == [
        (2, "tok.invalid_character"),
        (3, "tok.malformed_segment_id"),
        (4, "tok.empty_segment"),         # BEFORE sorts first
        (4, "tok.unterminated_segment"),  # segment-level (no element) ...
        (4, "tok.invalid_character"),     # ... before element-level
    ]
