"""Loop walker (Phase 4) against the real 837P dictionary.

Each test mutates the clean synthetic body and asserts the exact finding(s):
code + segment_index + anchor + element, plus loop context where it matters.
Segment indices: ISA=1, GS=2, ST=3, CLEAN_837P_BODY[i] = i + 4.
"""

from __future__ import annotations

import pytest

from helpers import CLEAN_837P_BODY as BODY, interchange, interchange_837p, GS_837P, ST_837P

from x12validator.core import validate
from x12validator.dictionaries import load_default
from x12validator.loops import walk
from x12validator.model import Anchor
from x12validator.tokenizer import tokenize

DICTS = load_default()
SUBSCRIBER_LOOP = ("HL*3*1*22*0", "SBR*P*18", "NM1*IL*1*ROE*RICHARD", "NM1*PR*2*SYNTHETIC PAYER",
                   "CLM*CLAIM2*50", "HI*ABK:Z000", "LX*1", "SV1*HC:99213*50*UN*1",
                   "DTP*472*D8*20260101")


def run(body):
    return validate(interchange_837p(list(body)), DICTS)


def at(i: int) -> int:
    """Segment index of BODY[i]."""
    return i + 4


def without(*names: str) -> list[str]:
    return [s for s in BODY if not any(s.startswith(n) for n in names)]


def replaced(old: str, *new: str) -> list[str]:
    i = BODY.index(old)
    return list(BODY[:i]) + list(new) + list(BODY[i + 1:])


def summary(r):
    return [(f.code, f.segment_index, f.segment_id, f.anchor, f.element) for f in r.findings]


# --- clean ----------------------------------------------------------------

def test_clean_baseline_has_zero_findings():
    r = run(BODY)
    assert r.findings == () and r.ok


def test_loop_paths_follow_the_tree():
    segs = tokenize(interchange_837p()).segments
    d = DICTS.select({"ST01": "837", "ST03": "005010X222A1", "GS08": "005010X222A1"})
    paths = walk(segs[2:-2], d, closed=True).paths
    assert paths[3] == ()                                     # ST
    assert paths[at(1)] == ("1000A",)
    assert paths[at(6)] == ("2000A", "2010AA")                # N3
    assert paths[at(13)] == ("2000A", "2000B", "2300")        # CLM
    assert paths[at(17)] == ("2000A", "2000B", "2300", "2400")  # DTP
    assert paths[at(len(BODY))] == ()                         # SE


def test_same_position_sibling_loops_are_unordered():
    i = BODY.index("NM1*IL*1*DOE*JANE")
    body = list(BODY)
    body[i], body[i + 1] = body[i + 1], body[i]   # 2010BB before 2010BA: both NM1 pos 0150
    assert run(body).findings == ()


def test_same_position_segment_variants_are_unordered():
    body = replaced("REF*EI*SYNTHETIC", "REF*SY*SYNTHETIC")  # the other REF01 of the same entry
    assert run(body).findings == ()


def test_second_subscriber_repeats_2000b():
    assert run(list(BODY) + list(SUBSCRIBER_LOOP)).findings == ()


def test_claim_under_patient_level():
    i = BODY.index("HL*2*1*22*0")
    body = (list(BODY[:i]) + ["HL*2*1*22*1", "SBR*P*18", "NM1*IL*1*DOE*JANE",
                              "NM1*PR*2*SYNTHETIC PAYER", "HL*3*2*23*0", "PAT*19",
                              "NM1*QC*1*DOE*JOHN", "N3*1 SYNTHETIC WAY", "N4*ANYTOWN*ZZ",
                              "DMG*D8*20000101*F"] + list(BODY[BODY.index("CLM*CLAIM1*100"):]))
    r = run(body)
    assert r.findings == ()
    segs = tokenize(interchange_837p(body)).segments
    d = DICTS.dictionaries[0]
    paths = walk(segs[2:-2], d, closed=True).paths
    clm = next(s.index for s in segs if s.id == "CLM")
    assert paths[clm] == ("2000A", "2000B", "2000C", "2300")


# --- order ----------------------------------------------------------------

def test_out_of_order_loop_is_one_finding_at_its_trigger():
    body = without("NM1*IL") + ["NM1*IL*1*DOE*JANE"]   # 2010BA after the whole claim
    r = run(body)
    assert summary(r) == [("loop.out_of_order", at(len(body) - 1), "NM1", Anchor.AT, None)]
    f = r.findings[0]
    assert f.actual == "2010BA" and f.loop_path == ("2000A", "2000B", "2010BA")


def test_out_of_order_segment():
    body = list(BODY)
    body[6], body[7] = body[7], body[6]   # N4 before N3 in 2010AA
    assert body[6:8] == ["N4*ANYTOWN*ZZ", "N3*1 SYNTHETIC WAY"]
    r = run(body)
    assert summary(r) == [("seg.out_of_order", at(7), "N3", Anchor.AT, None)]
    assert r.findings[0].loop == "2010AA" and r.findings[0].loop_path == ("2000A", "2010AA")


def test_segment_with_no_place_in_any_open_loop():
    i = BODY.index("REF*EI*SYNTHETIC")
    body = list(BODY[:i + 1]) + ["PAT*19"] + list(BODY[i + 1:])
    r = run(body)
    assert summary(r) == [("seg.not_allowed_here", at(i + 1), "PAT", Anchor.AT, None)]
    assert r.findings[0].loop == "2010AA"


def test_unknown_segment_is_not_also_not_allowed():
    r = run(list(BODY[:3]) + ["ZZZ*1"] + list(BODY[3:]))
    assert [f.code for f in r.findings] == ["seg.unknown_id"]


# --- required -------------------------------------------------------------

def test_missing_required_loop_anchors_before_the_next_segment():
    body = without("NM1*PR")
    r = run(body)
    clm = body.index("CLM*CLAIM1*100")
    assert summary(r) == [("loop.missing_required", at(clm), "CLM", Anchor.BEFORE, None)]
    f = r.findings[0]
    assert f.expected == "2010BB" and f.loop == "2300"  # context = the anchoring segment's loop


def test_missing_required_segment_mid_loop():
    body = without("N4*")
    r = run(body)
    ref = body.index("REF*EI*SYNTHETIC")
    assert summary(r) == [("seg.missing_required", at(ref), "REF", Anchor.BEFORE, None)]
    assert r.findings[0].expected == "N4"


def test_missing_required_segment_at_end_of_set_anchors_before_se():
    body = without("DTP*")
    r = run(body)
    assert summary(r) == [("seg.missing_required", at(len(body)), "SE", Anchor.BEFORE, None)]
    assert r.findings[0].expected == "DTP"


def test_missing_root_segment():
    r = run(without("BHT"))
    assert summary(r) == [("seg.missing_required", at(0), "NM1", Anchor.BEFORE, None)]
    assert r.findings[0].expected == "BHT"


def test_truncated_set_does_not_report_everything_after_the_cut_as_missing():
    data = interchange(GS_837P, ST_837P, *BODY[:7], "GE*1*1", "IEA*1*000000001")
    assert [f.code for f in validate(data, DICTS).findings] == ["env.missing_se"]


# --- limits ---------------------------------------------------------------

def test_max_use_exceeded_at_the_first_excess_occurrence():
    body = replaced("N3*1 SYNTHETIC WAY", "N3*1 SYNTHETIC WAY", "N3*2 SYNTHETIC WAY")
    r = run(body)
    assert summary(r) == [("seg.max_use_exceeded", at(7), "N3", Anchor.AT, None)]
    assert (r.findings[0].expected, r.findings[0].actual) == ("1", "N3")


def test_loop_repeat_exceeded():
    i = BODY.index("REF*EI*SYNTHETIC")
    second = ["NM1*85*2*SYNTHETIC BILLING", "N3*1 SYNTHETIC WAY", "N4*ANYTOWN*ZZ",
              "REF*EI*SYNTHETIC"]
    r = run(list(BODY[:i + 1]) + second + list(BODY[i + 1:]))
    assert summary(r) == [("loop.max_repeat_exceeded", at(i + 1), "NM1", Anchor.AT, None)]
    assert (r.findings[0].expected, r.findings[0].actual) == ("1", "2010AA")


# --- qualifiers -----------------------------------------------------------

def test_bad_loop_qualifier_is_one_finding_and_absorbs_the_loop():
    r = run(replaced("NM1*85*2*SYNTHETIC BILLING", "NM1*86*2*SYNTHETIC BILLING"))
    assert summary(r) == [("ele.bad_qualifier", at(5), "NM1", Anchor.AT, 1)]
    f = r.findings[0]
    assert f.actual == "86" and "85" in f.expected.split(",")
    assert f.loop == "2010AA"


def test_bad_segment_qualifier_then_the_required_variant_is_missing():
    body = replaced("REF*EI*SYNTHETIC", "REF*XX*SYNTHETIC")
    r = run(body)
    hl2 = body.index("HL*2*1*22*0")
    assert summary(r) == [("ele.bad_qualifier", at(8), "REF", Anchor.AT, 1),
                          ("seg.missing_required", at(hl2), "HL", Anchor.BEFORE, None)]
    assert r.findings[0].actual == "XX"
    assert set(r.findings[0].expected.split(",")) >= {"EI", "SY"}


def test_absent_qualifier_reports_absent():
    r = run(replaced("NM1*85*2*SYNTHETIC BILLING", "NM1"))
    f = next(f for f in r.findings if f.code == "ele.bad_qualifier")
    assert (f.segment_index, f.element, f.actual) == (at(5), 1, "absent")


@pytest.mark.parametrize("body", [BODY, list(BODY) + list(SUBSCRIBER_LOOP)])
def test_walker_is_deterministic(body):
    assert run(body) == run(body)


def test_seeded_mutations_never_break_the_position_contract():
    """Deterministic fuzz: delete / duplicate / swap / move body segments. validate()
    asserts the position contract itself (PositionContractError), so reaching the
    end without raising, with sorted findings, is the check."""
    import random
    rng = random.Random(837)
    pool = list(BODY) + list(SUBSCRIBER_LOOP)
    for _ in range(400):
        body = list(BODY)
        for _ in range(rng.randint(1, 3)):
            op, i = rng.choice("dupsm"), rng.randrange(len(body))
            if op == "d" and len(body) > 1:
                body.pop(i)
            elif op == "u":
                body.insert(i, body[i])
            elif op == "s":
                j = rng.randrange(len(body))
                body[i], body[j] = body[j], body[i]
            elif op == "m":
                body.insert(rng.randrange(len(body)), body.pop(i))
            else:
                body.insert(i, rng.choice(pool))
        r = run(body)
        keys = [f.sort_key() for f in r.findings]
        assert keys == sorted(keys)
        assert all(f.message and "?" not in f.message for f in r.findings), body
