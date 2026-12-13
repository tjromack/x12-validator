"""Tokenizer: interchange text -> positioned segments + tokenizer findings.

Contract: docs/design/01-parsing-contract.md §2-§4. Pure function, no I/O.
Positions are literal: the tokenizer never repairs, splits or merges segments.
"""

from __future__ import annotations

import re

from . import codes
from .model import Anchor, Delimiters, Element, Finding, Segment, TokenizeResult

# ISA element widths, ISA01..ISA16.
ISA_WIDTHS = (2, 10, 2, 10, 2, 15, 2, 15, 6, 4, 1, 5, 9, 1, 1, 1)
ISA_LENGTH = 3 + sum(ISA_WIDTHS) + len(ISA_WIDTHS) + 1  # 106, incl. terminator


def _isa_separator_offsets() -> tuple[int, ...]:
    offs, pos = [], 3
    for width in ISA_WIDTHS:
        offs.append(pos)
        pos += 1 + width
    return tuple(offs)  # offset of the separator that precedes ISA01..ISA16


ISA_SEP_OFFSETS = _isa_separator_offsets()
SEGMENT_ID = re.compile(r"[A-Z][A-Z0-9]{1,2}")
BOMS = ("﻿", "\xef\xbb\xbf")  # str BOM; UTF-8 BOM as decoded by latin-1
LINE_BREAKS = "\r\n"


def tokenize(data: bytes | str) -> TokenizeResult:
    text = data.decode("latin-1") if isinstance(data, (bytes, bytearray)) else data
    findings: list[Finding] = []

    start = 0
    bom = False
    for b in BOMS:
        if text.startswith(b):
            start, bom = len(b), True
            break

    if text[start:start + 3] != "ISA":
        return _fatal("tok.no_isa", text[start:start + 3], start, actual=text[start:start + 3])

    found = _discover(text, start)
    if isinstance(found, Finding):
        return TokenizeResult(None, (), (found,))
    delims, isa_end = found

    isa = _make_isa(text, start, isa_end, delims)
    segments: list[Segment] = [isa]
    if bom:
        findings.append(_finding("tok.bom", isa, Anchor.AT, offset=0))

    pending_empty: list[int] = []  # offsets of empty segments awaiting an anchor
    n, term, i = len(text), delims.segment, isa_end
    while i < n:
        while i < n and text[i] in LINE_BREAKS and text[i] != term:
            i += 1
        if i >= n:
            break
        j = text.find(term, i)
        terminated = j != -1
        raw = text[i:j] if terminated else text[i:]
        end = j + 1 if terminated else n
        if raw == "":
            pending_empty.append(i)
            i = end
            continue
        seg = _make_segment(raw, i, end, len(segments) + 1, delims, terminated)
        segments.append(seg)
        for off in pending_empty:
            findings.append(_finding("tok.empty_segment", seg, Anchor.BEFORE, offset=off))
        pending_empty.clear()
        findings.extend(_scan_segment(seg, raw, delims))
        if not terminated:
            findings.append(_finding("tok.unterminated_segment", seg, Anchor.AT,
                                     offset=seg.offset, expected=term))
        i = end

    for off in pending_empty:  # trailing empties: anchor after the last real segment
        findings.append(_finding("tok.empty_segment", segments[-1], Anchor.AFTER, offset=off))

    findings.sort(key=Finding.sort_key)
    return TokenizeResult(delims, tuple(segments), tuple(findings))


# --- delimiter discovery -------------------------------------------------

def _discover(text: str, start: int) -> tuple[Delimiters, int] | Finding:
    """Return (delimiters, end offset of ISA incl. terminator) or a fatal finding.

    An ISA without a terminator is fatal: the terminator is defined by ISA itself."""
    if len(text) < start + 4:
        return _fatal_finding("tok.bad_delimiters", start, element=None,
                              detail="ISA is truncated before its element separator")
    elem = text[start + 3]

    fixed_ok = len(text) >= start + ISA_LENGTH - 1 and all(
        text[start + o] == elem for o in ISA_SEP_OFFSETS)
    if fixed_ok:
        sep16 = start + ISA_SEP_OFFSETS[-1]
    else:
        # Fallback: locate the 16th element separator.
        sep16, pos = -1, start + 3
        for _ in range(16):
            sep16 = text.find(elem, pos)
            if sep16 == -1:
                return _fatal_finding("tok.bad_delimiters", start, element=16,
                                      detail="ISA is truncated; ISA16 not found")
            pos = sep16 + 1

    comp_off, term_off = sep16 + 1, sep16 + 2
    if comp_off >= len(text):
        return _fatal_finding("tok.bad_delimiters", start, element=16,
                              detail="ISA16 (component separator) is missing")
    comp = text[comp_off]
    if term_off >= len(text):
        return _fatal_finding("tok.bad_delimiters", term_off - 1, element=None,
                              detail="segment terminator after ISA16 is missing")
    term = text[term_off]

    # Validity: non-alphanumeric, not whitespace (terminator may be CR/LF), distinct.
    def bad(ch: str, allow_line_break: bool = False) -> bool:
        if allow_line_break and ch in LINE_BREAKS:
            return False
        return ch.isalnum() or ch.isspace()

    if bad(elem):
        return _fatal_finding("tok.bad_delimiters", start + 3, element=None,
                              detail=f"element separator {elem!r} is alphanumeric or whitespace")
    if bad(comp) or comp == elem:
        return _fatal_finding("tok.bad_delimiters", comp_off, element=16,
                              detail=f"component separator {comp!r} is invalid or reused")
    if bad(term, allow_line_break=True) or term in (elem, comp):
        return _fatal_finding("tok.bad_delimiters", term_off, element=None,
                              detail=f"segment terminator {term!r} is invalid or reused")

    isa11 = text[start:term_off].split(elem)[11] if text[start:term_off].count(elem) >= 16 else ""
    if len(isa11) != 1:
        rep, source = None, "disabled:ISA11 is not a single character"
    elif bad(isa11) or isa11 in (elem, comp, term):
        rep, source = None, f"disabled:ISA11 {isa11!r} is not a usable separator"
    else:
        rep, source = isa11, "isa11"

    return Delimiters(elem, comp, rep, term, source), term_off + 1


# --- segment construction ------------------------------------------------

def _make_isa(text: str, start: int, end: int, d: Delimiters) -> Segment:
    raw = text[start:end - 1]
    parts = raw.split(d.element)
    elements, off = [], start + len(parts[0]) + 1
    for value in parts[1:]:
        # ISA is never split: ISA11/ISA16 *are* the repetition/component separators.
        elements.append(Element(value, ((value,),), off))
        off += len(value) + 1
    return Segment(1, parts[0], tuple(elements), start, end, True,
                   trailing_separator=len(parts) > 1 and parts[-1] == "")


def _make_segment(raw: str, offset: int, end: int, index: int, d: Delimiters,
                  terminated: bool) -> Segment:
    parts = raw.split(d.element)
    elements, off = [], offset + len(parts[0]) + 1
    for value in parts[1:]:
        reps = value.split(d.repetition) if d.repetition else [value]
        elements.append(Element(value, tuple(tuple(r.split(d.component)) for r in reps), off))
        off += len(value) + 1
    return Segment(index, parts[0], tuple(elements), offset, end, terminated,
                   trailing_separator=len(parts) > 1 and parts[-1] == "")


# --- per-segment lexical checks ------------------------------------------

def _scan_segment(seg: Segment, raw: str, d: Delimiters) -> list[Finding]:
    out: list[Finding] = []
    if not SEGMENT_ID.fullmatch(seg.id):
        bad = _first_bad_char(seg.id)
        if bad is not None:
            out.append(_char_finding(seg, None, seg.id, bad, seg.offset, d))
        else:
            out.append(_finding("tok.malformed_segment_id", seg, Anchor.AT,
                                offset=seg.offset, actual=seg.id))
    for n, el in enumerate(seg.elements, start=1):
        bad = _first_bad_char(el.raw)
        if bad is None:
            continue
        if el.raw[bad] in LINE_BREAKS:
            rest = el.raw[bad:].lstrip(LINE_BREAKS)
            followed_by_sep = n < len(seg.elements)
            if SEGMENT_ID.fullmatch(rest) and followed_by_sep:
                out.append(_finding("tok.missing_terminator_suspected", seg, Anchor.AT,
                                    element=n, offset=el.offset + bad, actual=rest))
                continue
        out.append(_char_finding(seg, n, el.raw, bad, el.offset, d))
    return out


def _first_bad_char(s: str) -> int | None:
    for k, ch in enumerate(s):
        o = ord(ch)
        if o < 0x20 or o == 0x7F or o > 0x7E:
            return k
    return None


def _char_finding(seg: Segment, element: int | None, raw: str, k: int, base: int,
                  d: Delimiters) -> Finding:
    component = repetition = None
    if element is not None:
        before = raw[:k]
        reps = raw.split(d.repetition) if d.repetition else [raw]
        if len(reps) > 1:
            repetition = before.count(d.repetition) + 1
            before = before.rsplit(d.repetition, 1)[-1]
            comps_in_rep = reps[repetition - 1].split(d.component)
        else:
            comps_in_rep = raw.split(d.component)
        if len(comps_in_rep) > 1:
            component = before.count(d.component) + 1
    return _finding("tok.invalid_character", seg, Anchor.AT, element=element,
                    component=component, repetition=repetition, offset=base + k,
                    actual=f"U+{ord(raw[k]):04X}")


# --- finding helpers -----------------------------------------------------

def _finding(code: str, seg: Segment, anchor: Anchor, *, detail: str | None = None,
             **fields: object) -> Finding:
    evidence = {k: fields.get(k) for k in ("expected", "actual")}
    return Finding(code=code, severity=codes.severity(code), segment_index=seg.index,
                   segment_id=seg.id, anchor=anchor,
                   message=codes.render(code, detail=detail, **evidence), **fields)


def _fatal_finding(code: str, offset: int, *, element: int | None, detail: str) -> Finding:
    return Finding(code=code, severity=codes.severity(code), segment_index=1,
                   segment_id="ISA", anchor=Anchor.AT, element=element, offset=offset,
                   actual=detail, message=codes.render(code, detail=detail))


def _fatal(code: str, seg_id: str, offset: int, *, actual: str) -> TokenizeResult:
    f = Finding(code=code, severity=codes.severity(code), segment_index=1,
                segment_id=seg_id, anchor=Anchor.AT, offset=offset, actual=actual,
                message=codes.render(code, actual=actual))
    return TokenizeResult(None, (), (f,))
