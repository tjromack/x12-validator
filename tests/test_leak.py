"""The "no real identifiers" guard (CLAUDE.md pin 1). Run alone: pytest -q -k leak

Scans every fixture and sample, and the code that builds synthetic data, for
anything shaped like an NPI, TIN/EIN, SSN or phone number outside ranges that
are never issued. The rule is deliberately stricter than the identifiers'
own validity checks (DECISIONS.md 2026-12-12, leak-guard ranges):

- any run of 9+ digits must start with 000. SSN area 000 is never issued, EIN
  prefix 00 is never assigned, and NPIs (1/2...) and NANP area codes never
  start with 0. So this one rule covers unformatted SSN, TIN, NPI and phone;
- formatted SSN ddd-dd-dddd only with area 000, 666 or 9xx (never issued);
- formatted EIN dd-ddddddd only with prefix 00;
- formatted phone numbers only in the fictional 555-0100..555-0199 range.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCANNED = sorted(
    [p for p in (ROOT / "tests" / "fixtures").rglob("*") if p.is_file()]
    + [p for p in (ROOT / "samples").rglob("*") if p.is_file()]
    + [ROOT / "tests" / "helpers.py", ROOT / "tools" / "make_fixtures.py",
       ROOT / "tests" / "test_loops.py", ROOT / "tests" / "test_hierarchy.py"])

DIGIT_RUN = re.compile(r"(?<!\d)\d{9,}(?!\d)")
SSN = re.compile(r"(?<!\d)(\d{3})-(\d{2})-(\d{4})(?!\d)")
EIN = re.compile(r"(?<![\d-])(\d{2})-(\d{7})(?!\d)")
PHONE = re.compile(r"(?<!\d)\(?\d{3}\)?[-. ]?(\d{3})[-. ](\d{4})(?!\d)")


def leaks(text: str) -> list[str]:
    out = [m.group() for m in DIGIT_RUN.finditer(text) if not m.group().startswith("000")]
    out += [m.group() for m in SSN.finditer(text)
            if not (m.group(1) in ("000", "666") or m.group(1).startswith("9"))]
    out += [m.group() for m in EIN.finditer(text) if m.group(1) != "00"]
    out += [m.group() for m in PHONE.finditer(text)
            if not (m.group(1) == "555" and 100 <= int(m.group(2)) <= 199)]
    return out


@pytest.mark.parametrize("path", SCANNED, ids=lambda p: str(p.relative_to(ROOT)))
def test_leak_no_real_looking_identifiers(path: Path):
    text = path.read_bytes().decode("latin-1")
    assert leaks(text) == [], f"{path.relative_to(ROOT)} contains identifier-shaped values"


def test_leak_scan_covers_the_fixture_tree():
    assert sum(p.name == "input.x12" for p in SCANNED) >= 40
    assert any(p.parent.name == "samples" and p.suffix == ".x12" for p in SCANNED)


# The guard itself must catch what it claims to. Values are assembled at run
# time so that no identifier-shaped literal sits in this file.
def _digits(first: str, n: int) -> str:
    return first + "".join(str((k * 7 + 3) % 10) for k in range(n - len(first)))


@pytest.mark.parametrize("value", [
    _digits("1", 10),                    # NPI-shaped
    _digits("2", 10),
    _digits("12", 9),                    # SSN / TIN-shaped
    _digits("4", 11),                    # longer runs can embed one
    "NM1*85*2*X*****XX*" + _digits("1", 10),
    "-".join([_digits("12", 3), _digits("4", 2), _digits("5", 4)]),   # SSN formatted
    "-".join([_digits("12", 2), _digits("3", 7)]),                    # EIN formatted
    "-".join([_digits("2", 3), _digits("4", 3), _digits("5", 4)]),    # phone formatted
])
def test_leak_guard_catches_identifier_shapes(value: str):
    assert leaks(f"REF*EI*{value}~") != []


@pytest.mark.parametrize("value", [
    "000" + _digits("0", 6),             # ISA13-style control number
    _digits("2026", 8),                  # CCYYMMDD date
    "-".join(["000", _digits("1", 2), _digits("2", 4)]),   # SSN area never issued
    "-".join(["9" + _digits("1", 2), _digits("1", 2), _digits("2", 4)]),
    "-".join(["00", _digits("3", 7)]),                      # EIN prefix never assigned
    "-".join([_digits("2", 3), "555", "0142"]),             # fictional phone range
])
def test_leak_guard_allows_reserved_ranges(value: str):
    assert leaks(f"REF*EI*{value}~") == []
