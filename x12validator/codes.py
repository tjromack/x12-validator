"""Finding-code registry: code -> (severity, message template).

A code is added here only together with a test that proves it fires
(enforced by tests/test_codes.py). Templates are formatted with the
finding's evidence fields; tests assert on code + position, never on text.
"""

from __future__ import annotations

from .model import Anchor, Finding, Segment, Severity

E, W = Severity.ERROR, Severity.WARNING

REGISTRY: dict[str, tuple[Severity, str]] = {
    # --- tokenizer ---
    "tok.no_isa": (E, "Input must begin with an ISA segment; found {actual!r}."),
    "tok.bad_delimiters": (E, "Unusable delimiters declared in ISA: {detail}."),
    "tok.bom": (W, "Input begins with a byte-order mark; it was skipped."),
    "tok.unterminated_segment": (
        E, "Final segment has no segment terminator ({expected!r}); input may be truncated."),
    "tok.empty_segment": (E, "Empty segment (two terminators in a row); it was not counted."),
    "tok.missing_terminator_suspected": (
        E, "Line break inside an element followed by {actual!r}: a segment terminator "
           "is probably missing, merging two segments."),
    "tok.malformed_segment_id": (E, "Segment ID {actual!r} is not a valid X12 segment ID."),
    "tok.invalid_character": (E, "Character {actual} is not allowed in X12 content."),
    # --- envelope ---
    "env.isa_width": (E, "ISA element is {actual} characters wide; fixed width is {expected}."),
    "env.missing_iea": (E, "Interchange has no IEA trailer."),
    "env.missing_ge": (E, "Functional group {detail} has no GE trailer."),
    "env.missing_se": (E, "Transaction set {detail} has no SE trailer."),
    "env.isa_iea_control_mismatch": (
        E, "IEA02 {actual!r} does not match ISA13 {expected!r}."),
    "env.gs_ge_control_mismatch": (E, "GE02 {actual!r} does not match GS06 {expected!r}."),
    "env.st_se_control_mismatch": (E, "SE02 {actual!r} does not match ST02 {expected!r}."),
    "env.se_count_mismatch": (
        E, "SE01 declares {actual} segments; the transaction set contains {expected} "
           "(ST..SE inclusive)."),
    "env.ge_set_count": (
        E, "GE01 declares {actual} transaction sets; the group contains {expected}."),
    "env.iea_group_count": (
        E, "IEA01 declares {actual} functional groups; the interchange contains {expected}."),
    "env.unexpected_envelope_segment": (E, "{actual} is not valid here: {detail}."),
    "env.segment_outside_transaction": (
        E, "Segment {actual} is outside any ST..SE transaction set."),
    "env.content_after_iea": (
        E, "Content after IEA; one interchange per input is supported."),
    "env.unsupported_transaction": (
        E, "No dictionary for transaction set {actual} (ST01:ST03); only envelope "
           "checks were applied to it."),
    # --- segment shape (base standard, placement-independent) ---
    "seg.unknown_id": (E, "Segment {actual!r} is not recognized in {detail}."),
    "ele.too_many_elements": (
        E, "Segment has {actual} elements; at most {expected} are defined."),
    "ele.missing_mandatory": (E, "Mandatory element is {actual}."),
    "ele.unexpected_component": (
        E, "Component separator {actual!r} in an element that is not a composite."),
    "ele.unexpected_repetition": (
        E, "Repetition separator {actual!r} in an element that does not repeat."),
    "ele.trailing_separator": (
        W, "Segment ends with empty trailing element(s); trailing separators should be "
           "omitted."),
    # --- loop walker (placement-dependent) ---
    "seg.not_allowed_here": (
        E, "Segment {actual} has no place in any open loop here (innermost: {detail})."),
    "seg.out_of_order": (
        E, "Segment {actual} belongs earlier in {detail}; it appears after a later segment."),
    "seg.missing_required": (
        E, "Required segment {expected} of {detail} is missing before this segment."),
    "seg.max_use_exceeded": (
        E, "Segment {actual} in {detail} occurs more than its maximum of {expected}."),
    "ele.bad_qualifier": (
        E, "Qualifier {actual!r} does not identify any segment or loop allowed here; "
           "expected one of {expected}."),
    "loop.out_of_order": (
        E, "Loop {actual} belongs earlier in {detail}; it appears after a later loop or "
           "segment."),
    "loop.missing_required": (
        E, "Required loop {expected} ({detail}) is missing before this segment."),
    "loop.max_repeat_exceeded": (
        E, "Loop {actual} in {detail} repeats more than its maximum of {expected}."),
    # --- HL hierarchy ---
    "hl.non_sequential_id": (E, "HL01 is {actual}; the next hierarchical ID is {expected}."),
    "hl.unknown_parent": (
        E, "HL02 is {actual}; it must name an earlier HL01 for this level."),
    "hl.invalid_parent_level": (
        E, "HL02 points at a level {actual} HL; this level's parent must be level "
           "{expected}."),
    "hl.child_code_mismatch": (
        E, "HL04 is {actual!r} but should be {expected!r}: whether a child HL follows does "
           "not match."),
}


def severity(code: str) -> Severity:
    return REGISTRY[code][0]


def render(code: str, **evidence: object) -> str:
    template = REGISTRY[code][1]
    return template.format_map(_Defaulting(evidence))


class _Defaulting(dict):
    def __missing__(self, key: str) -> str:
        return "?"


def finding(code: str, seg: Segment, anchor: Anchor = Anchor.AT, *,
            detail: str | None = None, **fields: object) -> Finding:
    """Build a positioned finding at `seg`; the message is rendered from the evidence."""
    evidence = {k: fields.get(k) for k in ("expected", "actual")}
    if fields.get("offset") is None:
        fields["offset"] = seg.offset
    return Finding(code=code, severity=severity(code), segment_index=seg.index,
                   segment_id=seg.id, anchor=anchor,
                   message=render(code, detail=detail, **evidence), **fields)
