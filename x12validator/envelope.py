"""Envelope pass: ISA/IEA, GS/GE, ST/SE nesting, control numbers, counts, ISA widths.

Pure function over tokenized segments. Positions stay literal: when a trailer is
missing, the finding is anchored BEFORE the segment that proves it is missing
(or AFTER the last segment at EOF), and checking resumes in the outer level.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .codes import finding
from .model import Anchor, Finding, Segment, SegmentContext
from .tokenizer import ISA_WIDTHS

ENVELOPE_IDS = frozenset({"ISA", "IEA", "GS", "GE", "ST", "SE"})


@dataclass(frozen=True, slots=True)
class TransactionSpan:
    """One ST-opened transaction set: segments start..end inclusive (1-based)."""
    start: int                 # index of ST
    end: int                   # index of SE, or of the last segment before the set was cut off
    closed: bool               # True when ended by its own SE
    st01: str | None
    st02: str | None
    st03: str | None
    gs08: str | None           # version of the enclosing group, None if outside a group

    @property
    def label(self) -> str:
        return f"{self.st01 or ''}:{self.st03 or ''}"


@dataclass(frozen=True, slots=True)
class EnvelopeResult:
    findings: tuple[Finding, ...]
    contexts: tuple[SegmentContext, ...]   # contexts[i] belongs to segment index i+1
    spans: tuple[TransactionSpan, ...]

    @property
    def transactions(self) -> tuple[str, ...]:
        return tuple(s.label for s in self.spans)


def _value(seg: Segment, n: int) -> str | None:
    el = seg.element(n)
    return None if el is None else el.raw


def _el_offset(seg: Segment, n: int) -> int:
    el = seg.element(n)
    return seg.offset if el is None else el.offset


@dataclass
class _Group:
    gs: Segment
    sets: int = 0


@dataclass
class _Set:
    st: Segment
    gs08: str | None
    count: int = 0  # segments seen so far, ST included


@dataclass
class _State:
    findings: list[Finding] = field(default_factory=list)
    group: _Group | None = None
    tset: _Set | None = None
    groups: int = 0
    closed: bool = False        # IEA seen
    after_iea_reported: bool = False
    spans: list[TransactionSpan] = field(default_factory=list)

    def end_set(self, end: int, closed: bool) -> None:
        t = self.tset
        assert t is not None
        self.spans.append(TransactionSpan(t.st.index, end, closed, _value(t.st, 1),
                                          _value(t.st, 2), _value(t.st, 3), t.gs08))
        self.tset = None


def check_envelope(segments: tuple[Segment, ...]) -> EnvelopeResult:
    st = _State()
    contexts: list[SegmentContext] = []
    isa = segments[0]  # tokenizer guarantees segment 1 is ISA when segments exist
    _check_isa_widths(isa, st.findings)

    for seg in segments[1:]:
        if st.closed:
            if not st.after_iea_reported:
                st.findings.append(finding("env.content_after_iea", seg))
                st.after_iea_reported = True
            contexts.append(SegmentContext())
            continue

        sid = seg.id
        if sid == "ST":
            _close_set_missing(st, seg)
            if st.group is None:
                st.findings.append(finding("env.unexpected_envelope_segment", seg,
                                           actual="ST", detail="ST outside a GS..GE group"))
            else:
                st.group.sets += 1
            st.tset = _Set(seg, _value(st.group.gs, 8) if st.group else None)
        elif sid == "SE":
            if st.tset is None:
                st.findings.append(finding("env.unexpected_envelope_segment", seg,
                                           actual="SE", detail="SE without a matching ST"))
            else:
                st.tset.count += 1
                contexts.append(_ctx(st))
                _close_set(st, seg)
                continue
        elif sid == "GS":
            _close_set_missing(st, seg)
            _close_group_missing(st, seg)
            st.group = _Group(seg)
            st.groups += 1
        elif sid == "GE":
            _close_set_missing(st, seg)
            if st.group is None:
                st.findings.append(finding("env.unexpected_envelope_segment", seg,
                                           actual="GE", detail="GE without a matching GS"))
            else:
                contexts.append(_ctx(st))
                _close_group(st, seg)
                continue
        elif sid == "IEA":
            _close_set_missing(st, seg)
            _close_group_missing(st, seg)
            _check_iea(isa, seg, st)
            st.closed = True
        elif sid == "ISA":
            st.findings.append(finding("env.unexpected_envelope_segment", seg, actual="ISA",
                                       detail="a second ISA before IEA"))
        elif st.tset is None:
            st.findings.append(finding("env.segment_outside_transaction", seg, actual=sid))

        if st.tset is not None:
            st.tset.count += 1
        contexts.append(_ctx(st))

    # EOF: close whatever is still open, anchored after the last segment.
    last = segments[-1]
    if st.tset is not None:
        st.findings.append(_missing("env.missing_se", last, Anchor.AFTER, st.tset.st))
        st.end_set(last.index, closed=False)
    if st.group is not None:
        st.findings.append(_missing("env.missing_ge", last, Anchor.AFTER, st.group.gs))
        st.group = None
    if not st.closed:
        st.findings.append(finding("env.missing_iea", last, Anchor.AFTER, expected="IEA"))

    isa_ctx = SegmentContext()
    return EnvelopeResult(tuple(st.findings), (isa_ctx, *contexts), tuple(st.spans))


def _ctx(st: _State) -> SegmentContext:
    return SegmentContext(
        group_control=_value(st.group.gs, 6) if st.group else None,
        transaction_control=_value(st.tset.st, 2) if st.tset else None,
        position_in_set=st.tset.count if st.tset else None,
    )


# --- closing levels ------------------------------------------------------

_TRAILER = {"env.missing_se": ("SE", 2), "env.missing_ge": ("GE", 6)}


def _missing(code: str, anchor_seg: Segment, anchor: Anchor, header: Segment) -> Finding:
    trailer, control_el = _TRAILER[code]
    ctl = _value(header, control_el)
    return finding(code, anchor_seg, anchor, expected=trailer,
                   detail=f"{ctl!r} (opened at segment {header.index})")


def _close_set_missing(st: _State, at: Segment) -> None:
    if st.tset is not None:
        st.findings.append(_missing("env.missing_se", at, Anchor.BEFORE, st.tset.st))
        st.end_set(at.index - 1, closed=False)


def _close_group_missing(st: _State, at: Segment) -> None:
    if st.group is not None:
        st.findings.append(_missing("env.missing_ge", at, Anchor.BEFORE, st.group.gs))
        st.group = None


def _close_set(st: _State, se: Segment) -> None:
    tset = st.tset
    assert tset is not None
    _check_count(se, 1, tset.count, "env.se_count_mismatch", st.findings)
    _check_control(se, 2, _value(tset.st, 2), "env.st_se_control_mismatch", st.findings)
    st.end_set(se.index, closed=True)


def _close_group(st: _State, ge: Segment) -> None:
    group = st.group
    assert group is not None
    _check_count(ge, 1, group.sets, "env.ge_set_count", st.findings)
    _check_control(ge, 2, _value(group.gs, 6), "env.gs_ge_control_mismatch", st.findings)
    st.group = None


def _check_iea(isa: Segment, iea: Segment, st: _State) -> None:
    _check_count(iea, 1, st.groups, "env.iea_group_count", st.findings)
    _check_control(iea, 2, _value(isa, 13), "env.isa_iea_control_mismatch", st.findings)


# --- element checks ------------------------------------------------------

def _check_count(seg: Segment, n: int, actual_count: int, code: str,
                 out: list[Finding]) -> None:
    declared = _value(seg, n)
    if declared is not None and declared.isdigit() and int(declared) == actual_count:
        return
    out.append(finding(code, seg, element=n, offset=_el_offset(seg, n),
                       expected=str(actual_count),
                       actual="absent" if declared is None else declared))


def _check_control(seg: Segment, n: int, header_value: str | None, code: str,
                   out: list[Finding]) -> None:
    declared = _value(seg, n)
    if declared is not None and declared == header_value:
        return
    out.append(finding(code, seg, element=n, offset=_el_offset(seg, n),
                       expected=header_value, actual=declared))


def _check_isa_widths(isa: Segment, out: list[Finding]) -> None:
    for n, width in enumerate(ISA_WIDTHS, start=1):
        value = _value(isa, n)
        if value is not None and len(value) != width:
            out.append(finding("env.isa_width", isa, element=n, offset=_el_offset(isa, n),
                               expected=str(width), actual=str(len(value))))
