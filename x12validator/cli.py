"""CLI shell: the only place that touches the filesystem.

Exit codes: 0 = no errors (warnings allowed unless --strict),
1 = findings, 2 = usage or I/O problem.
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .model import Severity
from .report import to_human, to_json
from .core import validate
from .dictionaries import load_default


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="x12validator",
                                description="Structural validator for X12 837P/835 files.")
    p.add_argument("file", help="path to an X12 interchange file")
    p.add_argument("--json", action="store_true", help="machine-readable report")
    p.add_argument("--strict", action="store_true", help="treat warnings as failures")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)

    try:
        with open(args.file, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        print(f"x12validator: cannot read {args.file}: {exc.strerror}", file=sys.stderr)
        return 2

    report = validate(data, load_default())
    findings = report.findings

    if args.json:
        print(to_json(findings, file=args.file, segment_count=report.segment_count,
                      transactions=list(report.transactions), dictionary=report.dictionary,
                      ok=report.ok))
    else:
        if report.dictionary:
            print(f"dictionary: {report.dictionary}")
        if findings:
            print(to_human(findings, data.decode("latin-1")))
        else:
            print(f"{args.file}: {report.segment_count} segments, no findings.")

    failing = [f for f in findings
               if f.severity == Severity.ERROR or (args.strict and f.severity == Severity.WARNING)]
    return 1 if failing else 0
