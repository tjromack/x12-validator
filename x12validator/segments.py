"""Segment pass (Phase 3): placement-independent rules from the base segment shape.

For each transaction set with a matching dictionary: recognized segment IDs,
element-count bound, base-standard mandatory elements, and where component /
repetition separators may appear. Rules that depend on loop placement
(required segments, qualifiers, max use) belong to the loop walker (Phase 4).
"""

from __future__ import annotations

from .codes import finding
from .dictionary import Dictionary, DictionarySet, SegmentDef
from .envelope import TransactionSpan
from .model import Anchor, Delimiters, Finding, Segment
from .tokenizer import SEGMENT_ID


def check_segments(segments: tuple[Segment, ...], spans: tuple[TransactionSpan, ...],
                   dictionaries: DictionarySet,
                   delimiters: Delimiters) -> tuple[list[Finding], list[Dictionary]]:
    findings: list[Finding] = []
    used: list[Dictionary] = []
    for span in spans:
        st = segments[span.start - 1]
        d = dictionaries.select({"ST01": span.st01, "ST03": span.st03, "GS08": span.gs08})
        if d is None:
            findings.append(finding("env.unsupported_transaction", st, element=1,
                                    actual=span.label))
            continue
        if d not in used:
            used.append(d)
        for seg in segments[span.start - 1:span.end]:
            findings.extend(_check_segment(seg, d, delimiters))
    return findings, used


def _check_segment(seg: Segment, d: Dictionary, delims: Delimiters) -> list[Finding]:
    if not SEGMENT_ID.fullmatch(seg.id):
        return []  # already tok.malformed_segment_id
    sd = d.segments.get(seg.id)
    if sd is None:
        return [finding("seg.unknown_id", seg, actual=seg.id, detail=d.id)]
    out: list[Finding] = []
    _element_count(seg, sd, out)
    _mandatory(seg, sd, out)
    _separators(seg, sd, delims, out)
    _trailing(seg, out)
    return out


def _element_count(seg: Segment, sd: SegmentDef, out: list[Finding]) -> None:
    if len(seg.elements) > sd.max_elements:
        first_extra = seg.elements[sd.max_elements]
        out.append(finding("ele.too_many_elements", seg, element=sd.max_elements + 1,
                           offset=first_extra.offset, expected=str(sd.max_elements),
                           actual=str(len(seg.elements))))


def _mandatory(seg: Segment, sd: SegmentDef, out: list[Finding]) -> None:
    for n in sorted(sd.mandatory):
        el = seg.element(n)
        if el is None or el.raw == "":
            out.append(finding("ele.missing_mandatory", seg, element=n,
                               offset=seg.offset if el is None else el.offset,
                               actual="absent" if el is None else "empty"))


def _separators(seg: Segment, sd: SegmentDef, delims: Delimiters, out: list[Finding]) -> None:
    for n, el in enumerate(seg.elements, start=1):
        if n > sd.max_elements:
            break  # already reported as too many elements
        if len(el.repetitions) > 1 and n not in sd.repeatable:
            out.append(finding("ele.unexpected_repetition", seg, element=n, repetition=2,
                               offset=el.offset + el.raw.index(delims.repetition),
                               actual=delims.repetition))
        if n not in sd.composites:
            k = next((k for k, r in enumerate(el.repetitions) if len(r) > 1), None)
            if k is not None:
                out.append(finding("ele.unexpected_component", seg, element=n, component=2,
                                   repetition=k + 1 if len(el.repetitions) > 1 else None,
                                   offset=el.offset + el.raw.index(delims.component),
                                   actual=delims.component))


def _trailing(seg: Segment, out: list[Finding]) -> None:
    if not seg.trailing_separator:
        return
    first = len(seg.elements)
    while first > 1 and seg.elements[first - 2].raw == "":
        first -= 1
    el = seg.elements[first - 1]
    out.append(finding("ele.trailing_separator", seg, Anchor.AT, element=first,
                       offset=el.offset - 1))
