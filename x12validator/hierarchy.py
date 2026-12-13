"""HL hierarchy pass (Phase 4): the HL01/HL02/HL03/HL04 pointers of one set.

Nesting of HL loops is logical (through HL02), not positional, so these checks
read the pointers directly (design 02 §4.3). An HL03 level code outside the
dictionary's levels is the loop walker's ele.bad_qualifier, not repeated here.
"""

from __future__ import annotations

from .codes import finding
from .dictionary import Hierarchy
from .model import Finding, Segment


def check_hierarchy(segments: tuple[Segment, ...], h: Hierarchy,
                    closed: bool = True) -> list[Finding]:
    """With closed=False (no SE) an HL04 promising children that never came is not
    reported: the child may simply be past the cut (same rule as the loop walker)."""
    hls = [s for s in segments if s.id == "HL"]
    out: list[Finding] = []
    level_of: dict[str, str | None] = {}   # HL01 -> HL03 of HLs seen so far
    referenced: set[str] = set()           # HL01 values some HL02 points at
    want = 1
    for s in hls:
        hid, parent, level = (_raw(s, h.id_element), _raw(s, h.parent_element),
                              _raw(s, h.level_element))
        if hid != str(want):
            out.append(_at(s, "hl.non_sequential_id", h.id_element, expected=str(want),
                           actual=_shown(hid)))
        want = int(hid) + 1 if hid and hid.isdigit() else want + 1

        lv = h.levels.get(level or "")
        if parent:
            if parent in level_of:
                referenced.add(parent)
            if parent not in level_of:
                out.append(_at(s, "hl.unknown_parent", h.parent_element, actual=parent))
            elif lv is not None and level_of[parent] not in lv.parents:
                out.append(_at(s, "hl.invalid_parent_level", h.parent_element,
                               expected=",".join(sorted(lv.parents)) or "none",
                               actual=level_of[parent]))
        elif lv is not None and lv.parents:
            out.append(_at(s, "hl.unknown_parent", h.parent_element, actual=_shown(parent)))
        if hid:
            level_of.setdefault(hid, level)

    for s in hls:
        code, hid = _raw(s, h.child_code_element), _raw(s, h.id_element)
        has = hid in referenced
        if (code == h.has_children and not has and closed) or (code == h.no_children and has):
            out.append(_at(s, "hl.child_code_mismatch", h.child_code_element,
                           expected=h.has_children if has else h.no_children, actual=code))
    return out


def _raw(s: Segment, n: int) -> str | None:
    el = s.element(n)
    return None if el is None else el.raw


def _shown(v: str | None) -> str:
    return "absent" if v is None else (v or "empty")


def _at(s: Segment, code: str, n: int, **fields: str | None) -> Finding:
    el = s.element(n)
    return finding(code, s, element=n, offset=s.offset if el is None else el.offset, **fields)
