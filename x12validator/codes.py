"""Finding-code registry: code -> (severity, message template).

A code is added here only together with a test that proves it fires
(enforced by tests/test_codes.py). Templates are formatted with the
finding's evidence fields; tests assert on code + position, never on text.
"""

from __future__ import annotations

from .model import Severity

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
}


def severity(code: str) -> Severity:
    return REGISTRY[code][0]


def render(code: str, **evidence: object) -> str:
    template = REGISTRY[code][1]
    return template.format_map(_Defaulting(evidence))


class _Defaulting(dict):
    def __missing__(self, key: str) -> str:
        return "?"
