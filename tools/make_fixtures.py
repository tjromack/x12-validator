"""Generate the fixture suite and the clean samples from hand-written cases.

    python tools/make_fixtures.py          # check: committed fixtures match the cases
    python tools/make_fixtures.py --write  # (re)write fixtures and samples

Every case is a named mutation of a clean synthetic baseline. Its `primary`
finding (code + exact position) is written here by hand, independently of the
checker: that is the oracle. `--write` refuses to write a case whose primary
does not fire, or a clean case with any finding. The rest of each case's
findings is snapshotted from the checker into expected.json and reviewed as a
diff (DECISIONS.md 2026-12-12, fixture policy).

All data is synthetic (CLAUDE.md pin 1): placeholder names, no NM108/NM109
identifiers, the only 9-digit values are 000-prefixed control numbers. The
leak test (tests/test_leak.py) scans everything this writes.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from x12validator.core import validate  # noqa: E402
from x12validator.dictionaries import load_default  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
SAMPLES = ROOT / "samples"
ISA_WIDTHS = (2, 10, 2, 10, 2, 15, 2, 15, 6, 4, 1, 5, 9, 1, 1, 1)

# --- baselines -------------------------------------------------------------

MINIMAL = [
    "BHT*0019*00*BATCH1*20260101*1200*CH",
    "NM1*41*2*SYNTHETIC SUBMITTER",            # 1000A
    "PER*IC*SYNTHETIC CONTACT",
    "NM1*40*2*SYNTHETIC RECEIVER",             # 1000B
    "HL*1**20*1",                              # 2000A
    "NM1*85*2*SYNTHETIC BILLING",              # 2010AA
    "N3*1 SYNTHETIC WAY",
    "N4*ANYTOWN*ZZ",
    "REF*EI*SYNTHETIC",
    "HL*2*1*22*0",                             # 2000B
    "SBR*P*18",
    "NM1*IL*1*DOE*JANE",                       # 2010BA
    "NM1*PR*2*SYNTHETIC PAYER",                # 2010BB
    "CLM*CLAIM1*100",                          # 2300
    "HI*ABK:Z000",
    "LX*1",                                    # 2400
    "SV1*HC:99213*100*UN*1",
    "DTP*472*D8*20260101",
]

# Wider structural coverage: pay-to address, subscriber demographics, claim-level
# DTP/REF variants, rendering provider, other subscriber (2320/2330A/B), two
# service lines, a second subscriber whose patient is a dependent (2000C/2010CA).
FULL = [
    "BHT*0019*00*BATCH2*20260101*1200*CH",
    "NM1*41*2*SYNTHETIC SUBMITTER",            # 1000A
    "PER*IC*SYNTHETIC CONTACT",
    "NM1*40*2*SYNTHETIC RECEIVER",             # 1000B
    "HL*1**20*1",                              # 2000A
    "NM1*85*2*SYNTHETIC BILLING",              # 2010AA
    "N3*1 SYNTHETIC WAY",
    "N4*ANYTOWN*ZZ",
    "REF*EI*SYNTHETIC",
    "NM1*87*2",                                # 2010AB
    "N3*2 SYNTHETIC WAY",
    "N4*ANYTOWN*ZZ",
    "HL*2*1*22*0",                             # 2000B (subscriber is the patient)
    "SBR*P*18",
    "NM1*IL*1*DOE*JANE",                       # 2010BA
    "N3*3 SYNTHETIC WAY",
    "N4*ANYTOWN*ZZ",
    "DMG*D8*19800101*F",
    "NM1*PR*2*SYNTHETIC PAYER",                # 2010BB
    "CLM*CLAIM1*150",                          # 2300
    "DTP*431*D8*20251201",
    "REF*G1*SYNTHETIC",
    "HI*ABK:Z000*ABF:Z001",
    "NM1*82*1*ROE*RICHARD",                    # 2310B
    "SBR*S*18",                                # 2320
    "OI***Y*P**Y",
    "NM1*IL*1*DOE*JANE",                       # 2330A
    "NM1*PR*2*SYNTHETIC OTHER PAYER",          # 2330B
    "LX*1",                                    # 2400
    "SV1*HC:99213*100*UN*1",
    "DTP*472*D8*20260101",
    "LX*2",                                    # 2400
    "SV1*HC:99214*50*UN*1",
    "DTP*472*D8*20260101",
    "HL*3*1*22*1",                             # 2000B (patient is a dependent)
    "SBR*P",
    "NM1*IL*1*ROE*RICHARD",                    # 2010BA
    "NM1*PR*2*SYNTHETIC PAYER",                # 2010BB
    "HL*4*3*23*0",                             # 2000C
    "PAT*19",
    "NM1*QC*1*ROE*JOHN",                       # 2010CA
    "N3*4 SYNTHETIC WAY",
    "N4*ANYTOWN*ZZ",
    "DMG*D8*20100101*M",
    "CLM*CLAIM2*80",                           # 2300
    "HI*ABK:Z000",
    "LX*1",                                    # 2400
    "SV1*HC:99213*80*UN*1",
    "DTP*472*D8*20260101",
]

GS = "GS*HC*SUBMITTERID*RECEIVERID*20260101*1200*1*X*005010X222A1"
ST = "ST*837*0001*005010X222A1"


def isa(pad: bool = True, comp: str = ":") -> str:
    values = ["00", "", "00", "", "ZZ", "SUBMITTERID", "ZZ", "RECEIVERID",
              "260101", "1200", "^", "00501", "000000001", "0", "T", comp]
    if pad:
        values = [v.ljust(w) for v, w in zip(values, ISA_WIDTHS)]
    return "ISA" + "".join("*" + v for v in values)


def envelope(body: list[str], *, gs: str = GS, st: str = ST) -> list[str]:
    """The full segment list ISA..IEA (no terminators) with a correct SE01."""
    return [isa(), gs, st, *body, f"SE*{len(body) + 2}*0001", "GE*1*1", "IEA*1*000000001"]


def text(segs: list[str]) -> str:
    """One segment per line, as most real files are laid out."""
    return "".join(s + "~\n" for s in segs)


# --- mutation helpers (operate on segment lists, never on the checker) -------

def at(segs: list[str], seg: str, nth: int = 1) -> int:
    """1-based segment index of the nth occurrence of `seg` in `segs`."""
    hits = [i for i, s in enumerate(segs, start=1) if s == seg]
    return hits[nth - 1]


def replaced(segs: list[str], old: str, *new: str) -> list[str]:
    i = segs.index(old)
    return segs[:i] + list(new) + segs[i + 1:]


def dropped(segs: list[str], old: str) -> list[str]:
    return replaced(segs, old)


def inserted_after(segs: list[str], anchor: str, *new: str) -> list[str]:
    i = segs.index(anchor) + 1
    return segs[:i] + list(new) + segs[i:]


def swapped_pair(segs: list[str], a: str, b: str) -> list[str]:
    out = list(segs)
    i, j = out.index(a), out.index(b)
    out[i], out[j] = out[j], out[i]
    return out


@dataclass(frozen=True)
class Case:
    name: str
    description: str
    data: str
    primary: dict = field(default_factory=dict)  # empty = clean case

    @property
    def clean(self) -> bool:
        return not self.primary


def P(code: str, segment_index: int, segment_id: str, anchor: str = "at",
      element: int | None = None, component: int | None = None,
      repetition: int | None = None) -> dict:
    return {"code": code, "segment_index": segment_index, "segment_id": segment_id,
            "anchor": anchor, "element": element, "component": component,
            "repetition": repetition}


# --- the cases -------------------------------------------------------------

def cases() -> list[Case]:
    M = envelope(MINIMAL)
    F = envelope(FULL)
    out: list[Case] = []

    def case(name: str, desc: str, data: str | list[str], primary: dict | None = None):
        out.append(Case(name, desc, data if isinstance(data, str) else text(data),
                        primary or {}))

    # clean baselines
    case("clean/837p-minimal", "Smallest structurally complete 837P.", M)
    case("clean/837p-full", "837P exercising pay-to, claim DTP/REF variants, rendering "
         "provider, other subscriber, two lines, and a dependent patient (2000C).", F)
    swapped = swapped_pair(MINIMAL, "NM1*IL*1*DOE*JANE", "NM1*PR*2*SYNTHETIC PAYER")
    case("clean/837p-unordered-siblings", "2010BB before 2010BA: same-position sibling "
         "loops are unordered (design 02 §4.4), so this must stay clean.", envelope(swapped))

    # --- the eight named fixtures (contract §6) ---
    t = text(M)
    cut = t.index("CLM*CLAIM1*100~") + len("CLM*CLAIM1*100")
    case("malformed/truncated-transaction", "File ends mid-claim with no terminator: "
         "unterminated final segment, then the missing SE/GE/IEA.", t[:cut],
         P("tok.unterminated_segment", at(M, "CLM*CLAIM1*100"), "CLM"))
    case("malformed/missing-terminator", "N3 has no '~', so N3 and N4 merge on one "
         "segment; the line break inside N301 gives it away.",
         t.replace("N3*1 SYNTHETIC WAY~\n", "N3*1 SYNTHETIC WAY\n"),
         P("tok.missing_terminator_suspected", at(M, "N3*1 SYNTHETIC WAY"), "N3", element=1))
    case("malformed/out-of-order-loop", "Subscriber name loop 2010BA appears after the "
         "whole claim instead of before it.",
         x := envelope(dropped(MINIMAL, "NM1*IL*1*DOE*JANE") + ["NM1*IL*1*DOE*JANE"]),
         P("loop.out_of_order", at(x, "NM1*IL*1*DOE*JANE"), "NM1"))
    case("malformed/bad-qualifier", "Billing provider NM101 is 86, which identifies no "
         "loop or segment in the 837P dictionary.",
         replaced(M, "NM1*85*2*SYNTHETIC BILLING", "NM1*86*2*SYNTHETIC BILLING"),
         P("ele.bad_qualifier", at(M, "NM1*85*2*SYNTHETIC BILLING"), "NM1", element=1))
    case("malformed/se-count-mismatch", "SE01 says 18; ST..SE holds 20.",
         replaced(M, "SE*20*0001", "SE*18*0001"),
         P("env.se_count_mismatch", at(M, "SE*20*0001"), "SE", element=1))
    case("malformed/isa-iea-control-mismatch", "IEA02 does not repeat ISA13.",
         replaced(M, "IEA*1*000000001", "IEA*1*000000002"),
         P("env.isa_iea_control_mismatch", at(M, "IEA*1*000000001"), "IEA", element=2))
    case("malformed/unknown-segment", "A ZZZ segment inside the claim.",
         x := envelope(inserted_after(MINIMAL, "CLM*CLAIM1*100", "ZZZ*1")),
         P("seg.unknown_id", at(x, "ZZZ*1"), "ZZZ"))
    case("malformed/element-count-violation", "LX has one element; this one has two.",
         replaced(M, "LX*1", "LX*1*2"),
         P("ele.too_many_elements", at(M, "LX*1"), "LX", element=2))

    # --- tokenizer ---
    case("malformed/no-isa", "Input starts at GS: no interchange header.", text(M[1:]),
         P("tok.no_isa", 1, "GS*"))
    case("malformed/bad-delimiters", "ISA16 (component separator) equals the element "
         "separator.", [isa(comp="*")] + M[1:],
         P("tok.bad_delimiters", 1, "ISA", element=16))
    case("malformed/bom", "UTF-8 byte-order mark before ISA (warning only).",
         "﻿" + t, P("tok.bom", 1, "ISA"))
    case("malformed/empty-segment", "Two terminators in a row after N3.",
         t.replace("N3*1 SYNTHETIC WAY~\n", "N3*1 SYNTHETIC WAY~\n~\n"),
         P("tok.empty_segment", at(M, "N4*ANYTOWN*ZZ"), "N4", anchor="before"))
    case("malformed/malformed-segment-id", "Lower-case segment ID.",
         replaced(M, "N3*1 SYNTHETIC WAY", "n3*1 SYNTHETIC WAY"),
         P("tok.malformed_segment_id", at(M, "N3*1 SYNTHETIC WAY"), "n3"))
    case("malformed/invalid-character", "A control character (0x01) inside N301.",
         replaced(M, "N3*1 SYNTHETIC WAY", "N3*1 SYNTHETIC\x01WAY"),
         P("tok.invalid_character", at(M, "N3*1 SYNTHETIC WAY"), "N3", element=1))

    # --- envelope ---
    case("malformed/isa-width", "ISA06 is not padded to its fixed width of 15.",
         [isa().replace("SUBMITTERID    ", "SUBMITTERID")] + M[1:],
         P("env.isa_width", 1, "ISA", element=6))
    case("malformed/missing-iea", "No IEA trailer.", M[:-1],
         P("env.missing_iea", at(M, "GE*1*1"), "GE", anchor="after"))
    case("malformed/missing-ge", "No GE trailer; IEA follows SE.",
         x := dropped(M, "GE*1*1"),
         P("env.missing_ge", at(x, "IEA*1*000000001"), "IEA", anchor="before"))
    case("malformed/missing-se", "No SE trailer; GE follows the last service line.",
         x := dropped(M, "SE*20*0001"),
         P("env.missing_se", at(x, "GE*1*1"), "GE", anchor="before"))
    case("malformed/gs-ge-control-mismatch", "GE02 does not repeat GS06.",
         replaced(M, "GE*1*1", "GE*1*2"),
         P("env.gs_ge_control_mismatch", at(M, "GE*1*1"), "GE", element=2))
    case("malformed/st-se-control-mismatch", "SE02 does not repeat ST02.",
         replaced(M, "SE*20*0001", "SE*20*0002"),
         P("env.st_se_control_mismatch", at(M, "SE*20*0001"), "SE", element=2))
    case("malformed/ge-set-count", "GE01 says two transaction sets; there is one.",
         replaced(M, "GE*1*1", "GE*2*1"),
         P("env.ge_set_count", at(M, "GE*1*1"), "GE", element=1))
    case("malformed/iea-group-count", "IEA01 says two groups; there is one.",
         replaced(M, "IEA*1*000000001", "IEA*2*000000001"),
         P("env.iea_group_count", at(M, "IEA*1*000000001"), "IEA", element=1))
    case("malformed/unexpected-envelope-segment", "A second GE with no open group.",
         x := inserted_after(M, "GE*1*1", "GE*1*1"),
         P("env.unexpected_envelope_segment", at(x, "GE*1*1", 2), "GE"))
    case("malformed/segment-outside-transaction", "A body segment between GS and ST.",
         x := inserted_after(M, GS, "NTE*ADD*SYNTHETIC NOTE"),
         P("env.segment_outside_transaction", at(x, "NTE*ADD*SYNTHETIC NOTE"), "NTE"))
    case("malformed/content-after-iea", "A segment after the interchange trailer.",
         x := M + ["NTE*ADD*SYNTHETIC NOTE"],
         P("env.content_after_iea", at(x, "NTE*ADD*SYNTHETIC NOTE"), "NTE"))
    st_i = "ST*837*0001*005010X223A2"
    case("malformed/unsupported-transaction", "An 837 institutional (X223A2) set: no "
         "dictionary ships for it, so only envelope checks apply.",
         x := envelope(MINIMAL, gs=GS.replace("X222A1", "X223A2"), st=st_i),
         P("env.unsupported_transaction", at(x, st_i), "ST", element=1))

    # --- segment shape ---
    case("malformed/missing-mandatory", "CLM01 (claim submitter's identifier) is empty.",
         replaced(M, "CLM*CLAIM1*100", "CLM**100"),
         P("ele.missing_mandatory", at(M, "CLM*CLAIM1*100"), "CLM", element=1))
    case("malformed/unexpected-component", "A component separator in CLM01, which is "
         "not a composite.", replaced(M, "CLM*CLAIM1*100", "CLM*CLAIM:1*100"),
         P("ele.unexpected_component", at(M, "CLM*CLAIM1*100"), "CLM", element=1,
           component=2))
    case("malformed/unexpected-repetition", "A repetition separator in N301, which does "
         "not repeat.", replaced(M, "N3*1 SYNTHETIC WAY", "N3*1 SYNTHETIC^WAY"),
         P("ele.unexpected_repetition", at(M, "N3*1 SYNTHETIC WAY"), "N3", element=1,
           repetition=2))
    case("malformed/trailing-separator", "N4 ends with an empty trailing element "
         "(warning only).", replaced(M, "N4*ANYTOWN*ZZ", "N4*ANYTOWN*ZZ*"),
         P("ele.trailing_separator", at(M, "N4*ANYTOWN*ZZ"), "N4", element=3))

    # --- loop placement ---
    case("malformed/not-allowed-here", "PAT (a subscriber/patient segment) inside the "
         "billing provider loop.", x := envelope(inserted_after(MINIMAL, "REF*EI*SYNTHETIC", "PAT*19")),
         P("seg.not_allowed_here", at(x, "PAT*19"), "PAT"))
    case("malformed/segment-out-of-order", "N4 before N3 in the billing provider loop.",
         x := swapped_pair(M, "N3*1 SYNTHETIC WAY", "N4*ANYTOWN*ZZ"),
         P("seg.out_of_order", at(x, "N3*1 SYNTHETIC WAY"), "N3"))
    case("malformed/missing-required-segment", "Billing provider N4 is missing.",
         x := envelope(dropped(MINIMAL, "N4*ANYTOWN*ZZ")),
         P("seg.missing_required", at(x, "REF*EI*SYNTHETIC"), "REF", anchor="before"))
    case("malformed/max-use-exceeded", "Two N3 segments where one is allowed.",
         x := envelope(inserted_after(MINIMAL, "N3*1 SYNTHETIC WAY", "N3*2 SYNTHETIC WAY")),
         P("seg.max_use_exceeded", at(x, "N3*2 SYNTHETIC WAY"), "N3"))
    case("malformed/missing-required-loop", "Payer name loop 2010BB is missing.",
         x := envelope(dropped(MINIMAL, "NM1*PR*2*SYNTHETIC PAYER")),
         P("loop.missing_required", at(x, "CLM*CLAIM1*100"), "CLM", anchor="before"))
    case("malformed/loop-repeat-exceeded", "A second billing provider name loop 2010AA.",
         x := envelope(inserted_after(MINIMAL, "REF*EI*SYNTHETIC",
                                      "NM1*85*2*SYNTHETIC BILLING", "N3*1 SYNTHETIC WAY",
                                      "N4*ANYTOWN*ZZ", "REF*EI*SYNTHETIC")),
         P("loop.max_repeat_exceeded", at(x, "NM1*85*2*SYNTHETIC BILLING", 2), "NM1"))

    # --- HL hierarchy ---
    case("malformed/hl-non-sequential-id", "Second HL is numbered 3.",
         replaced(M, "HL*2*1*22*0", "HL*3*1*22*0"),
         P("hl.non_sequential_id", at(M, "HL*2*1*22*0"), "HL", element=1))
    case("malformed/hl-unknown-parent", "Subscriber HL02 points at an HL that does not "
         "exist.", replaced(M, "HL*2*1*22*0", "HL*2*9*22*0"),
         P("hl.unknown_parent", at(M, "HL*2*1*22*0"), "HL", element=2))
    case("malformed/hl-invalid-parent-level", "Patient HL (23) points at the billing "
         "provider HL (20) instead of its subscriber (22).",
         replaced(F, "HL*4*3*23*0", "HL*4*1*23*0"),
         P("hl.invalid_parent_level", at(F, "HL*4*3*23*0"), "HL", element=2))
    case("malformed/hl-child-code-mismatch", "Subscriber HL04 says a child follows; "
         "none does.", replaced(M, "HL*2*1*22*0", "HL*2*1*22*1"),
         P("hl.child_code_mismatch", at(M, "HL*2*1*22*0"), "HL", element=4))
    return out


SAMPLE_FILES = {"clean/837p-minimal": "837p-minimal.x12", "clean/837p-full": "837p-full.x12"}

# --- run the checker, render, write/check ------------------------------------

POSITION = ("code", "segment_index", "segment_id", "anchor", "element", "component",
            "repetition")


def snapshot(data: str | bytes) -> list[dict]:
    """Every finding, minus its rendered message (tests never assert on text)."""
    r = validate(encode(data) if isinstance(data, str) else data, load_default())
    out = []
    for f in r.findings:
        d = asdict(f)
        d.pop("message")
        d["loop_path"] = list(d["loop_path"])
        out.append({k: (str(v) if k in ("severity", "anchor") else v) for k, v in d.items()})
    return out


def encode(data: str) -> bytes:
    return data.encode("utf-8") if "﻿" in data else data.encode("latin-1")


def expected_doc(c: Case) -> dict:
    findings = snapshot(c.data)
    if c.clean and findings:
        raise SystemExit(f"{c.name}: clean case has findings: {[f['code'] for f in findings]}")
    if not c.clean and not any({k: f[k] for k in POSITION} == c.primary for f in findings):
        got = [{k: f[k] for k in POSITION} for f in findings]
        raise SystemExit(f"{c.name}: primary {c.primary} did not fire; got {got}")
    return {"description": c.description, "primary": c.primary or None, "findings": findings}


def render(doc: dict) -> str:
    return json.dumps(doc, indent=2) + "\n"


def planned() -> dict[Path, bytes]:
    files: dict[Path, bytes] = {}
    for c in cases():
        d = FIXTURES / c.name
        files[d / "input.x12"] = encode(c.data)
        files[d / "expected.json"] = render(expected_doc(c)).encode("utf-8")
        if c.name in SAMPLE_FILES:
            files[SAMPLES / SAMPLE_FILES[c.name]] = encode(c.data)
    return files


def main(argv: list[str]) -> int:
    files = planned()
    if "--write" in argv:
        for p, b in files.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
        print(f"wrote {len(files)} files")
        return 0
    drift = [p for p, b in files.items() if not p.exists() or p.read_bytes() != b]
    for p in drift:
        print(f"out of date: {p.relative_to(ROOT)}")
    return 1 if drift else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
