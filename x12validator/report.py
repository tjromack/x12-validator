"""Render findings for humans or machines. Pure functions over Finding values."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Iterable

from .model import Finding


def to_json(findings: Iterable[Finding], **header: object) -> str:
    return json.dumps({**header, "findings": [asdict(f) for f in findings]}, indent=2)


def to_human(findings: Iterable[Finding], source: str | None = None) -> str:
    lines = []
    for f in findings:
        where = f"seg {f.segment_index} {f.ref()}"
        if f.anchor != "at":
            where = f"{f.anchor} {where}"
        if source is not None:
            line, col = line_col(source, f.offset)
            where += f" (line {line}:{col})"
        if f.loop_path:
            where += f" in {' > '.join(f.loop_path)}"
        lines.append(f"{f.severity:<7} {f.code:<34} {where}\n        {f.message}")
    return "\n".join(lines)


def line_col(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    col = offset - (text.rfind("\n", 0, offset) + 1) + 1
    return line, col
