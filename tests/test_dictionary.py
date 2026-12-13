"""Dictionary parsing and integrity rules (design 02 §2, §5) on small inline dictionaries."""

from __future__ import annotations

import copy

import pytest

from helpers import mini_dictionary

from x12validator.dictionary import (DictionaryError, LoopUse, SegmentUse, make_set,
                                     parse_dictionary)


def broken(mutate) -> dict:
    d = copy.deepcopy(mini_dictionary())
    mutate(d)
    return d


def test_mini_dictionary_parses():
    d = parse_dictionary(mini_dictionary())
    assert d.segments["NM1"].max_elements == 12
    assert isinstance(d.transaction[2], LoopUse) and d.transaction[2].repeat is None
    assert isinstance(d.loops["2010AA"].body[0], SegmentUse)
    assert d.label.startswith("test-837@0.0.1+sha256:") and d.label.endswith("(draft-unverified)")


def test_hash_is_content_based_and_key_order_independent():
    a = mini_dictionary()
    b = dict(reversed(list(copy.deepcopy(a).items())))
    assert parse_dictionary(a).sha256 == parse_dictionary(b).sha256
    c = broken(lambda d: d.update(version="0.0.2"))
    assert parse_dictionary(c).sha256 != parse_dictionary(a).sha256


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.update(format=99), "unsupported format"),
    (lambda d: d.pop("segments"), "missing keys"),
    (lambda d: d.update(match={"XX01": "837"}), "match"),
    (lambda d: d["segments"]["NM1"].update(mandatory=[13]), "outside 1..12"),
    (lambda d: d["segments"]["NM1"].update(src="NOPE"), "provenance source"),
    (lambda d: d["transaction"]["body"].append({"segment": "ZZZ", "usage": "R"}),
     "not defined in segments"),
    (lambda d: d["transaction"]["body"].append({"loop": "9999", "usage": "S"}),
     "not defined in loops"),
    (lambda d: d["transaction"]["body"][1].update(usage="X"), "usage"),
    (lambda d: d["transaction"]["body"][1].update(max_use=0), "max_use"),
    (lambda d: d["loops"].update({"9000": {"name": "orphan", "trigger": {"segment": "BHT"},
                                           "body": [{"segment": "BHT", "usage": "R"}]}}),
     "never placed"),
    (lambda d: d["loops"]["2010AA"]["body"].pop(0), "trigger must equal the first body entry"),
    (lambda d: d["loops"]["2010AA"]["body"][0].update(usage="S"), "must be usage R"),
    (lambda d: d["hierarchy"]["levels"].update({"22": {"loop": "2000A", "parents": ["20"]}}),
     "HL03=22"),
    (lambda d: d["hierarchy"]["levels"]["20"].update(parents=["99"]), "parent level"),
    (lambda d: (d["loops"]["2010AA"]["body"][1].update(pos="0300"),
                d["loops"]["2010AA"]["body"][2].update(pos="0200")), "comes after pos"),
    (lambda d: d["loops"]["2010AA"]["body"][1].update(pos="03A"), "digit string"),
])
def test_integrity_violations_are_rejected(mutate, message):
    with pytest.raises(DictionaryError, match=message):
        parse_dictionary(broken(mutate))


def test_value_constraints_must_be_structural_qualifier_positions():
    # NM103 (a name) is not a qualifier: constraining it would be semantic validation.
    def m(d):
        d["loops"]["2010AA"]["body"][1] = {"segment": "HI", "usage": "S",
                                           "values": [{"element": 1, "in": ["ABK"]}]}
    with pytest.raises(DictionaryError, match="not an allowed structural qualifier"):
        parse_dictionary(broken(m))


def test_siblings_that_cannot_be_told_apart_are_rejected():
    def m(d):
        d["loops"]["2010AB"] = {"name": "twin", "trigger": {"segment": "NM1",
                                                           "values": [{"element": 1, "in": ["85", "87"]}]},
                                "body": [{"segment": "NM1", "usage": "R",
                                          "values": [{"element": 1, "in": ["85", "87"]}]}]}
        d["loops"]["2000A"]["body"].append({"loop": "2010AB", "usage": "S"})
    with pytest.raises(DictionaryError, match="cannot be told apart"):
        parse_dictionary(broken(m))


def test_siblings_with_disjoint_qualifiers_are_fine():
    def m(d):
        d["loops"]["2010AB"] = {"name": "pay-to", "trigger": {"segment": "NM1",
                                                             "values": [{"element": 1, "in": ["87"]}]},
                                "body": [{"segment": "NM1", "usage": "R",
                                          "values": [{"element": 1, "in": ["87"]}]}]}
        d["loops"]["2000A"]["body"].append({"loop": "2010AB", "usage": "S"})
    parse_dictionary(broken(m))


def test_unqualified_segment_next_to_qualified_loop_is_ambiguous():
    def m(d):
        d["loops"]["2000A"]["body"].insert(1, {"segment": "NM1", "usage": "S"})
    with pytest.raises(DictionaryError, match="cannot be told apart"):
        parse_dictionary(broken(m))


def test_set_rejects_overlapping_matches_and_duplicate_ids():
    a = parse_dictionary(mini_dictionary())
    b = parse_dictionary(mini_dictionary(id="other", match={"ST01": "837", "ST03": "X"}))
    with pytest.raises(DictionaryError, match="same transaction set"):
        make_set([a, b])
    with pytest.raises(DictionaryError, match="duplicate"):
        make_set([a, a])
    c = parse_dictionary(mini_dictionary(id="835", match={"ST01": "835"}))
    assert make_set([a, c]).select({"ST01": "835"}) is c
