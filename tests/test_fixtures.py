"""The fixture suite (Phase 6): each malformed case kills, each clean case is clean.

Policy (DECISIONS.md 2026-12-12): the hand-written primary finding must fire at
its exact position; the full finding list must equal the reviewed snapshot.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_fixtures as mf  # noqa: E402

from x12validator.codes import REGISTRY  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
CASES = sorted(p.parent for p in FIXTURES.glob("*/*/expected.json"))
NAMED = ["truncated-transaction", "missing-terminator", "out-of-order-loop", "bad-qualifier",
         "se-count-mismatch", "isa-iea-control-mismatch", "unknown-segment",
         "element-count-violation"]  # contract §6


def load(case: Path) -> dict:
    return json.loads((case / "expected.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_fixture(case: Path):
    doc = load(case)
    got = mf.snapshot((case / "input.x12").read_bytes())
    if case.parent.name == "clean":
        assert doc["primary"] is None and got == []
        return
    positions = [{k: f[k] for k in mf.POSITION} for f in got]
    assert doc["primary"] in positions, f"primary did not fire; got {positions}"
    assert got == doc["findings"], "finding list differs from the reviewed snapshot"


def test_committed_fixtures_match_the_case_definitions():
    planned = mf.planned()
    stale = [p for p, b in planned.items() if not p.exists() or p.read_bytes() != b]
    assert stale == [], "run: python tools/make_fixtures.py --write, then review the diff"
    on_disk = {p for p in FIXTURES.glob("*/*/*") if p.is_file()}
    assert on_disk == {p for p in planned if FIXTURES in p.parents}, "orphan fixture files"


def test_every_registered_code_is_some_fixtures_primary():
    primaries = {load(c)["primary"]["code"] for c in CASES if load(c)["primary"]}
    assert sorted(set(REGISTRY) - primaries) == []
    assert sorted(primaries - set(REGISTRY)) == []


def test_the_eight_named_fixtures_exist():
    names = {c.name for c in CASES if c.parent.name == "malformed"}
    assert set(NAMED) <= names


def test_clean_baselines_include_the_samples():
    for case, sample in mf.SAMPLE_FILES.items():
        assert (FIXTURES / case / "input.x12").read_bytes() == \
            (ROOT / "samples" / sample).read_bytes()
