"""Core entry point: validate() -- bytes/str in, Report out. Pure; runs the passes.

Passes create findings with positions only; context (envelope and loop path)
is joined here by segment_index, so every finding gets it uniformly: a finding's
loop is the loop of the segment it points at.
"""

from __future__ import annotations

from dataclasses import replace

from .codes import finding
from .dictionary import Dictionary, DictionarySet
from .envelope import TransactionSpan, check_envelope
from .hierarchy import check_hierarchy
from .loops import walk
from .model import Delimiters, Finding, Report, Segment, SegmentContext, Severity
from .segments import check_segments
from .tokenizer import tokenize


class PositionContractError(AssertionError):
    """A pass produced a finding that violates the position contract (a bug)."""


def validate(data: bytes | str, dictionaries: DictionarySet | None = None) -> Report:
    """Validate one interchange. With dictionaries=None only tokenizer and envelope
    checks run (library use); the CLI passes the packaged default set."""
    tok = tokenize(data)
    findings: list[Finding] = list(tok.findings)
    transactions: tuple[str, ...] = ()
    used_labels: list[str] = []
    paths: dict[int, tuple[str, ...]] = {}

    if tok.delimiters is not None:
        env = check_envelope(tok.segments)
        transactions = env.transactions
        findings.extend(env.findings)
        if dictionaries is not None:
            used = _check_transactions(tok.segments, env.spans, dictionaries,
                                       tok.delimiters, findings, paths)
            used_labels = [d.label for d in used]
        _check_positions(findings, tok.segments)  # before the join, which indexes by position
        findings = [_with_context(f, env.contexts, paths) for f in findings]

    findings.sort(key=Finding.sort_key)
    return Report(
        findings=tuple(findings),
        segment_count=len(tok.segments),
        transactions=transactions,
        dictionary=", ".join(used_labels) or None,
        ok=not any(f.severity == Severity.ERROR for f in findings),
    )


def _check_transactions(segments: tuple[Segment, ...], spans: tuple[TransactionSpan, ...],
                        dictionaries: DictionarySet, delimiters: Delimiters,
                        findings: list[Finding],
                        paths: dict[int, tuple[str, ...]]) -> list[Dictionary]:
    """Dictionary passes per transaction set: shape, loop walk, HL pointers."""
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
        segs = segments[span.start - 1:span.end]
        findings.extend(check_segments(segs, d, delimiters))
        w = walk(segs, d, span.closed)
        findings.extend(w.findings)
        paths.update(w.paths)
        if d.hierarchy is not None:
            findings.extend(check_hierarchy(segs, d.hierarchy, span.closed))
    return used


def _with_context(f: Finding, contexts: tuple[SegmentContext, ...],
                  paths: dict[int, tuple[str, ...]]) -> Finding:
    c = contexts[f.segment_index - 1]
    path = paths.get(f.segment_index, ())
    return replace(f, group_control=c.group_control,
                   transaction_control=c.transaction_control,
                   position_in_set=c.position_in_set,
                   loop=path[-1] if path else None, loop_path=path)


def _check_positions(findings: list[Finding], segments: tuple[Segment, ...]) -> None:
    for f in findings:
        ok = (1 <= f.segment_index <= len(segments)
              and segments[f.segment_index - 1].id == f.segment_id
              and (f.component is None or f.element is not None)
              and (f.repetition is None or f.element is not None))
        if not ok:
            raise PositionContractError(f"finding violates the position contract: {f}")
