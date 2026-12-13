"""VERIFICATION.md is generated, never hand-edited: it must equal what the script
computes now, and every mutation survivor must carry a reviewed reason."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import verify_report  # noqa: E402


def test_no_unreviewed_mutation_survivors():
    assert verify_report.unreviewed() == []


def test_published_verification_is_current():
    assert verify_report.OUT.read_text(encoding="utf-8") == verify_report.render(), \
        "run: python tools/verify_report.py --write"


def test_reviewed_survivor_list_has_no_stale_entries():
    from verify_report import REVIEWED_SURVIVORS, mf, sweep
    live = {x for b, body in (("minimal", mf.MINIMAL), ("full", mf.FULL))
            for x in sweep(b, body).survivors}
    assert sorted(set(REVIEWED_SURVIVORS) - live) == []
