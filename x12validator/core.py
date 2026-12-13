"""Core entry point: validate() -- bytes/str in, Report out. Pure; runs the passes.

Passes create findings with positions only; context (envelope now, loops in
Phase 4) is joined here by segment_index, so every finding gets it uniformly.
"""

from __future__ import annotations

from dataclasses import replace

from .envelope import check_envelope
from .model import Finding, Report, Segment, SegmentContext, Severity
from .tokenizer import tokenize


class PositionContractError(AssertionError):
    """A pass produced a finding that violates the position contract (a bug)."""


def validate(data: bytes | str, dictionaries: object | None = None) -> Report:
    # `dictionaries` is reserved for Phase 3/4 (segment/loop rules); unused for now.
    tok = tokenize(data)
    findings: list[Finding] = list(tok.findings)
    transactions: tuple[str, ...] = ()

    if tok.delimiters is not None:
        env = check_envelope(tok.segments)
        transactions = env.transactions
        findings.extend(env.findings)
        _check_positions(findings, tok.segments)  # before the join, which indexes by position
        findings = [_with_context(f, env.contexts) for f in findings]

    findings.sort(key=Finding.sort_key)
    return Report(
        findings=tuple(findings),
        segment_count=len(tok.segments),
        transactions=transactions,
        dictionary=None,
        ok=not any(f.severity == Severity.ERROR for f in findings),
    )


def _with_context(f: Finding, contexts: tuple[SegmentContext, ...]) -> Finding:
    c = contexts[f.segment_index - 1]
    return replace(f, group_control=c.group_control,
                   transaction_control=c.transaction_control,
                   position_in_set=c.position_in_set)


def _check_positions(findings: list[Finding], segments: tuple[Segment, ...]) -> None:
    for f in findings:
        ok = (1 <= f.segment_index <= len(segments)
              and segments[f.segment_index - 1].id == f.segment_id
              and (f.component is None or f.element is not None)
              and (f.repetition is None or f.element is not None))
        if not ok:
            raise PositionContractError(f"finding violates the position contract: {f}")
