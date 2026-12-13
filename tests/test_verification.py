"""VERIFICATION.md, README blocks and docs/card.md are generated, never hand-edited: it must equal what the script
computes now, and every mutation survivor must carry a reviewed reason."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import verify_report  # noqa: E402


def test_no_unreviewed_mutation_survivors():
    assert verify_report.unreviewed() == []


def test_published_numbers_are_current():
    """VERIFICATION.md, the README's sample output and numbers table, and the site card."""
    for path, text in verify_report.outputs().items():
        assert path.read_text(encoding="utf-8") == text, \
            f"{path.name} is stale; run: python tools/verify_report.py --write"


def test_reviewed_survivor_list_has_no_stale_entries():
    from verify_report import REVIEWED_SURVIVORS, mf, sweep
    live = {x for b, body in (("minimal", mf.MINIMAL), ("full", mf.FULL))
            for x in sweep(b, body).survivors}
    assert sorted(set(REVIEWED_SURVIVORS) - live) == []
