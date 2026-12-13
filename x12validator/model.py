"""Value types shared by every pass: tokenizer output and the finding model.

See docs/design/01-parsing-contract.md. Pure data: no I/O, no rule logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class Anchor(StrEnum):
    BEFORE = "before"
    AT = "at"
    AFTER = "after"


ANCHOR_ORDER = {Anchor.BEFORE: 0, Anchor.AT: 1, Anchor.AFTER: 2}


@dataclass(frozen=True, slots=True)
class Delimiters:
    element: str
    component: str
    repetition: str | None
    segment: str
    repetition_source: str  # "isa11" | "disabled:<reason>"


@dataclass(frozen=True, slots=True)
class Element:
    raw: str
    repetitions: tuple[tuple[str, ...], ...]  # [repetition][component]
    offset: int


@dataclass(frozen=True, slots=True)
class Segment:
    index: int  # 1-based in the interchange; ISA == 1
    id: str
    elements: tuple[Element, ...]  # elements[0] is <ID>01
    offset: int
    end: int
    terminated: bool
    trailing_separator: bool

    def element(self, n: int) -> Element | None:
        """1-based element access. None means absent (past the end), not empty."""
        if n < 1:
            raise ValueError("element positions are 1-based")
        return self.elements[n - 1] if n <= len(self.elements) else None


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    severity: Severity
    segment_index: int
    segment_id: str
    anchor: Anchor
    element: int | None = None
    component: int | None = None
    repetition: int | None = None
    offset: int = 0
    expected: str | None = None
    actual: str | None = None
    group_control: str | None = None
    transaction_control: str | None = None
    position_in_set: int | None = None
    loop: str | None = None
    loop_path: tuple[str, ...] = ()
    message: str = ""

    def sort_key(self) -> tuple:
        return (
            self.segment_index,
            ANCHOR_ORDER[self.anchor],
            self.element or 0,
            self.component or 0,
            self.code,
        )

    def ref(self) -> str:
        """X12 reference designator for the position, e.g. 'NM103', 'CLM05-1'."""
        if self.element is None:
            return self.segment_id
        s = f"{self.segment_id}{self.element:02d}"
        if self.component is not None:
            s += f"-{self.component}"
        if self.repetition is not None:
            s += f"#{self.repetition}"
        return s


@dataclass(frozen=True, slots=True)
class TokenizeResult:
    delimiters: Delimiters | None  # None only when tokenization was fatal
    segments: tuple[Segment, ...]
    findings: tuple[Finding, ...] = field(default=())
