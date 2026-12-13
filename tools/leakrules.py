"""The leak-guard rule (CLAUDE.md pin 1), shared by tests/test_leak.py and
tools/public_samples.py. Standard library only. The rule and its ranges are
explained in tests/test_leak.py and DECISIONS.md (2026-12-12, leak-guard ranges)."""

from __future__ import annotations

import re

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
