"""Gate 7: public 837P test files from another project (tools/public_samples.py).

The files are fetched, never committed (pin 1), so the checks that need them skip
when the cache is absent. CI fetches them in its own job and runs these checks
there. Run locally with:  python tools/public_samples.py --fetch && pytest -k public
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import public_samples as ps  # noqa: E402

needs_files = pytest.mark.skipif(not ps.available(),
                                 reason="public files not fetched (tools/public_samples.py --fetch)")


def test_public_manifest_pins_a_commit_and_every_file():
    m = json.loads(ps.MANIFEST.read_text(encoding="utf-8"))
    assert len(m["commit"]) == 40
    assert m["files"] and all(len(h) == 64 for h in m["files"].values())


def test_public_files_are_never_committed():
    tracked = {p.name for p in ROOT.rglob("*") if ".cache" not in p.parts and ".git" not in p.parts}
    assert not tracked & set(ps.FILES), "a public test file is in the working tree outside .cache/"
    assert ".cache/" in (ROOT / ".gitignore").read_text(encoding="utf-8")


def test_public_oracle_files_are_in_the_manifest():
    assert {a.file for a in ps.ORACLE} | set(ps.ASSERTED_CLEAN) <= set(ps.FILES)
    assert {a.kind for a in ps.ORACLE} <= set(ps.RULES)


@needs_files
def test_public_report_is_current():
    stale = [p.name for p, text in ps.outputs().items()
             if p.read_text(encoding="utf-8") != text]
    assert not stale, f"out of date: {stale}; run python tools/public_samples.py --write"


@needs_files
def test_public_every_miss_has_a_reason_and_no_reason_is_stale():
    result = ps.run(ps.load())
    assert ps.unexplained_misses(result) == []
    assert ps.stale_reasons(result) == []
