"""Compute the published verification numbers and render VERIFICATION.md.

    python tools/verify_report.py          # check: VERIFICATION.md is current
    python tools/verify_report.py --write  # regenerate it

Every number in VERIFICATION.md comes from this script; tests/test_verification.py
fails when the committed file differs from what the script computes now, so a
published number can never go stale silently (CLAUDE.md: no number that cannot
be reproduced on request).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import make_fixtures as mf  # noqa: E402
from x12validator import __version__  # noqa: E402
from x12validator.codes import REGISTRY  # noqa: E402
from x12validator.core import validate  # noqa: E402
from x12validator.dictionaries import load_default  # noqa: E402

OUT = ROOT / "VERIFICATION.md"
POSITION = mf.POSITION

# Mutants that produce no finding, with the reason each is a valid file under
# the dictionary (an "equivalent mutant"). Written by hand when the survivor
# first appeared; a survivor without an entry here fails tests/test_verification.py.
REVIEWED_SURVIVORS = {
    "minimal: duplicate seg 6 PER*IC*SYNTHETIC CONTACT":
        "1000A PER allows 2 uses.",
    "minimal: swap seg 15 NM1*IL*1*DOE*JANE / seg 16 NM1*PR*2*SYNTHETIC PAYER":
        "2010BA/2010BB share a position and are unordered (design 02 §4.4).",
    "minimal: duplicate seg 18 HI*ABK:Z000":
        "2300 HI allows 4 uses (the guide's HI variants merged; DECISIONS.md).",
    "full: duplicate seg 6 PER*IC*SYNTHETIC CONTACT":
        "1000A PER allows 2 uses.",
    "full: delete seg 19 N3*3 SYNTHETIC WAY":
        "2010BA N3 is situational.",
    "full: delete seg 20 N4*ANYTOWN*ZZ":
        "2010BA N4 is situational.",
    "full: delete seg 21 DMG*D8*19800101*F":
        "2010BA DMG is situational.",
    "full: delete seg 24 DTP*431*D8*20251201":
        "2300 DTP (onset, 431) is situational.",
    "full: delete seg 25 REF*G1*SYNTHETIC":
        "2300 REF (prior authorization, G1) is situational.",
    "full: duplicate seg 26 HI*ABK:Z000*ABF:Z001":
        "2300 HI allows 4 uses.",
    "full: delete seg 27 NM1*82*1*ROE*RICHARD":
        "Loop 2310B (rendering provider) is situational; NM1 is its whole body here.",
    "full: swap seg 30 NM1*IL*1*DOE*JANE / seg 31 NM1*PR*2*SYNTHETIC OTHER PAYER":
        "2330A/2330B share a position and are unordered (design 02 §4.4).",
    "full: swap seg 40 NM1*IL*1*ROE*RICHARD / seg 41 NM1*PR*2*SYNTHETIC PAYER":
        "2010BA/2010BB share a position and are unordered (design 02 §4.4).",
    "full: duplicate seg 49 HI*ABK:Z000":
        "2300 HI allows 4 uses.",
}


@dataclass(frozen=True)
class Sweep:
    baseline: str
    mutants: int
    survivors: tuple[str, ...]

    @property
    def detected(self) -> int:
        return self.mutants - len(self.survivors)


def mutants(name: str, body: list[str]) -> list[tuple[str, list[str]]]:
    """Every single-segment delete / duplicate, and every swap of adjacent distinct
    segments, of the transaction body. Segment numbers are the baseline's segment
    indices (ISA = 1, so body[i] is seg i + 4)."""
    out = []
    for i, s in enumerate(body):
        n = i + 4
        out.append((f"{name}: delete seg {n} {s}", body[:i] + body[i + 1:]))
        out.append((f"{name}: duplicate seg {n} {s}", body[:i + 1] + [s] + body[i + 1:]))
        if i + 1 < len(body) and body[i + 1] != s:
            m = list(body)
            m[i], m[i + 1] = m[i + 1], m[i]
            out.append((f"{name}: swap seg {n} {s} / seg {n + 1} {body[i + 1]}", m))
    return out


def sweep(name: str, body: list[str]) -> Sweep:
    d = load_default()
    ms = mutants(name, body)
    # SE01 is recomputed for each mutant (envelope()), so the segment count can
    # not be what catches a deletion or duplication: only structural rules can.
    surv = tuple(desc for desc, m in ms
                 if not validate(mf.encode(mf.text(mf.envelope(m))), d).findings)
    return Sweep(name, len(ms), surv)


def fixture_rows() -> list[dict]:
    rows = []
    d = load_default()
    for p in sorted((mf.FIXTURES).glob("*/*/expected.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        r = validate((p.parent / "input.x12").read_bytes(), d)
        got = [{k: (str(getattr(f, k)) if k == "anchor" else getattr(f, k)) for k in POSITION}
               for f in r.findings]
        rows.append({"name": f"{p.parent.parent.name}/{p.parent.name}",
                     "primary": doc["primary"], "findings": len(r.findings),
                     "killed": doc["primary"] in got if doc["primary"] else None})
    return rows


def ref(p: dict) -> str:
    s = f"seg {p['segment_index']} {p['segment_id']}"
    if p["element"] is not None:
        s += f"{p['element']:02d}"
        if p["component"] is not None:
            s += f"-{p['component']}"
        if p["repetition"] is not None:
            s += f"#{p['repetition']}"
    return s if p["anchor"] == "at" else f"{p['anchor']} {s}"


def render() -> str:
    rows = fixture_rows()
    mal = [r for r in rows if r["primary"]]
    clean = [r for r in rows if not r["primary"]]
    killed = sum(r["killed"] for r in mal)
    covered = {r["primary"]["code"] for r in mal}
    single = sum(r["findings"] == 1 for r in mal)
    sweeps = [sweep("minimal", mf.MINIMAL), sweep("full", mf.FULL)]
    total = sum(s.mutants for s in sweeps)
    surv = [x for s in sweeps for x in s.survivors]
    reviewed = [x for x in surv if x in REVIEWED_SURVIVORS]
    nonequiv = total - len(reviewed)
    detected = total - len(surv)
    dict_label = ", ".join(d.label for d in load_default().dictionaries)

    L = [
        "# Verification",
        "",
        "Generated by `python tools/verify_report.py --write`. Do not edit by hand: "
        "`pytest` fails when this file differs from what the script computes, so every "
        "number below is reproducible from a fresh clone.",
        "",
        f"- Validator: `x12validator {__version__}`",
        f"- Dictionary: `{dict_label}`",
        "- Inputs: synthetic only, built by `tools/make_fixtures.py` (CLAUDE.md pin 1).",
        "",
        "## 1. Fixture suite",
        "",
        "Each malformed fixture is a named mutation of a clean synthetic baseline. Its "
        "*primary* finding (code and exact position) was written by hand in "
        "`tools/make_fixtures.py`. A fixture **kills** when that finding fires at exactly "
        "that position: same code, segment index, anchor, element, component and "
        "repetition.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Malformed fixtures killed (primary at exact position) | **{killed}/{len(mal)}** |",
        f"| Registered finding codes that are some fixture's primary | "
        f"**{len(covered & set(REGISTRY))}/{len(REGISTRY)}** |",
        f"| Findings on clean baselines ({len(clean)} files) | "
        f"**{sum(r['findings'] for r in clean)}** |",
        f"| Malformed fixtures whose only finding is the primary | {single}/{len(mal)} |",
        "",
        "| Fixture | Primary finding | Position | Findings |",
        "|---|---|---|---|",
    ]
    for r in rows:
        if r["primary"]:
            L.append(f"| `{r['name']}` | `{r['primary']['code']}` | {ref(r['primary'])} "
                     f"| {r['findings']} |")
        else:
            L.append(f"| `{r['name']}` | none (clean) | | {r['findings']} |")
    L += [
        "",
        "## 2. Exhaustive segment-mutation sweep",
        "",
        "For each clean baseline, every single-segment **delete** and **duplicate**, and "
        "every **swap** of adjacent distinct segments, of the transaction body. SE01 is "
        "recomputed for each mutant, so the segment count cannot be what catches it; only "
        "structural rules can. A mutant is *detected* when it produces at least one "
        "finding. This sweep checks for silence, not for exact positions; positions are "
        "what §1 checks.",
        "",
        "| Baseline | Mutants | Detected | Survived |",
        "|---|---|---|---|",
    ]
    for s in sweeps:
        L.append(f"| `{s.baseline}` | {s.mutants} | {s.detected} | {len(s.survivors)} |")
    L += [
        f"| **total** | **{total}** | **{detected}** | **{len(surv)}** |",
        "",
        f"**Detected {detected}/{nonequiv} mutants not judged equivalent.** Each survivor "
        "below was reviewed and judged a valid file under the dictionary (an equivalent "
        "mutant), for the stated reason. The reasons were written during the build and "
        "are listed so a reader can check them. A new survivor without a reason fails the "
        "test suite.",
        "",
        "| Survivor | Why it is a valid file |",
        "|---|---|",
    ]
    for x in surv:
        L.append(f"| `{x}` | {REVIEWED_SURVIVORS.get(x, '**[TKTK] unreviewed**')} |")
    L += [
        "",
        "## 3. What these numbers do not show",
        "",
        "- **Not real-world detection.** Every input is synthetic and built in this repo. "
        "No real-world file has been run, and the fixtures were written alongside the "
        "checker. §1 is a regression floor: each check fires where it claims, and clean "
        "files stay clean.",
        "- **The dictionary is `draft-unverified`.** The loop skeleton and segment shapes "
        "come from cited public sources (`tools/README.md`) but are not yet reviewed "
        "against the implementation guide. A finding is only as right as the dictionary "
        "entry behind it.",
        "- **835 is not covered.** No 835 dictionary ships yet. An 835 file gets envelope "
        "checks only, and `env.unsupported_transaction`.",
        "- **Element values are not mutated.** The sweep moves whole segments. Requirements "
        "the implementation guide adds on top of the base standard (for example a name "
        "element the base standard leaves optional) are out of scope (pin 4) and would "
        "not be caught.",
        "- **Survivor equivalence is a judgment**, made by the build and written down "
        "above. It is not proven independently.",
        "",
    ]
    return "\n".join(L)


def unreviewed() -> list[str]:
    return [x for s in (sweep("minimal", mf.MINIMAL), sweep("full", mf.FULL))
            for x in s.survivors if x not in REVIEWED_SURVIVORS]


def main(argv: list[str]) -> int:
    text = render()
    if "--write" in argv:
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {OUT.relative_to(ROOT)}")
        return 0
    current = OUT.exists() and OUT.read_text(encoding="utf-8") == text
    if not current:
        print("VERIFICATION.md is out of date; run with --write")
    return 0 if current else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
