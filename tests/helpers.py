"""Builders for synthetic interchanges used by unit tests.

All values are obviously synthetic (SUBMITTERID / RECEIVERID / all-zero control
numbers). No real identifiers, per CLAUDE.md pin 1.
"""

from __future__ import annotations

from x12validator.model import Finding, TokenizeResult
from x12validator.tokenizer import ISA_LENGTH, ISA_WIDTHS


def isa(elem: str = "*", rep: str = "^", comp: str = ":", term: str = "~",
        control: str = "000000001", widths_ok: bool = True) -> str:
    values = ["00", "", "00", "", "ZZ", "SUBMITTERID", "ZZ", "RECEIVERID",
              "260101", "1200", rep, "00501", control, "0", "T", comp]
    if widths_ok:
        values = [v.ljust(w) for v, w in zip(values, ISA_WIDTHS)]
    s = "ISA" + "".join(elem + v for v in values) + term
    if widths_ok:
        assert len(s) == ISA_LENGTH
    return s


def interchange(*segments: str, elem: str = "*", rep: str = "^", comp: str = ":",
                term: str = "~", sep: str = "", **kw: object) -> str:
    """ISA + the given segments (written with `elem`/`comp`/`rep`), joined by term+sep."""
    head = isa(elem=elem, rep=rep, comp=comp, term=term, **kw)
    return head + sep + "".join(s + term + sep for s in segments)


SIMPLE = ("GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*1*X*005010X222A1",
          "ST*837*0001*005010X222A1",
          "SE*2*0001",
          "GE*1*1",
          "IEA*1*000000001")


def codes(result: TokenizeResult) -> list[str]:
    return [f.code for f in result.findings]


def only(result: TokenizeResult, code: str) -> Finding:
    matches = [f for f in result.findings if f.code == code]
    assert len(matches) == 1, f"expected exactly one {code}, got {codes(result)}"
    return matches[0]


def check_invariants(result: TokenizeResult) -> None:
    """Contract §5 invariants; called on every tokenizer result in the suite."""
    segs = result.segments
    for i, s in enumerate(segs, start=1):
        assert s.index == i
    keys = [f.sort_key() for f in result.findings]
    assert keys == sorted(keys), "findings must be deterministically ordered"
    for f in result.findings:
        assert f.segment_index >= 1
        if result.delimiters is None:  # fatal: the only case with no segments
            assert segs == () and f.segment_index == 1
            continue
        assert f.segment_index <= len(segs), f
        assert f.segment_id == segs[f.segment_index - 1].id, f
        if f.component is not None or f.repetition is not None:
            assert f.element is not None, f
        assert f.message, f
