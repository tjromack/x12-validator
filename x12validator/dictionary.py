"""Transaction dictionaries: versioned data -> validated, immutable model.

Design: docs/design/02-dictionary-format.md. Pure: parse_dictionary() takes an
already-decoded JSON object (the I/O shell is x12validator.dictionaries).
The integrity rules of design 02 §5 are enforced here, at parse time, so a
malformed dictionary can never reach the validator.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Iterable, Union

SUPPORTED_FORMATS = frozenset({1})
USAGES = frozenset({"R", "S"})
DRAFT = "draft-unverified"
MATCH_KEYS = frozenset({"ST01", "ST03", "GS08"})

# The only element positions allowed to carry `values` constraints: qualifiers
# that identify a loop or segment occurrence (pin 4: no code-set membership).
# Adding a position here is a scope decision and should be reviewed as one.
STRUCTURAL_QUALIFIER_POSITIONS = frozenset({
    "ST01", "HL03", "NM101", "LQ01",                         # loop triggers
    "REF01", "DTP01", "AMT01", "QTY01", "NTE01", "CRC01", "PWK01",  # same-ID siblings
})


class DictionaryError(ValueError):
    """The dictionary data violates its own format or integrity rules."""


@dataclass(frozen=True, slots=True)
class SegmentDef:
    id: str
    max_elements: int
    mandatory: frozenset[int]
    composites: frozenset[int]
    repeatable: frozenset[int]
    src: str | None


@dataclass(frozen=True, slots=True)
class ValueRule:
    element: int
    values: frozenset[str]


@dataclass(frozen=True, slots=True)
class SegmentUse:
    segment: str
    usage: str
    max_use: int | None
    values: tuple[ValueRule, ...]
    pos: str | None = None  # base-standard position; equal pos = mutually unordered


@dataclass(frozen=True, slots=True)
class LoopUse:
    loop: str
    usage: str
    repeat: int | None


BodyItem = Union[SegmentUse, LoopUse]


@dataclass(frozen=True, slots=True)
class Trigger:
    segment: str
    values: tuple[ValueRule, ...]


@dataclass(frozen=True, slots=True)
class LoopDef:
    id: str
    name: str
    trigger: Trigger
    body: tuple[BodyItem, ...]


@dataclass(frozen=True, slots=True)
class HierarchyLevel:
    code: str
    loop: str
    parents: frozenset[str]


@dataclass(frozen=True, slots=True)
class Hierarchy:
    id_element: int
    parent_element: int
    level_element: int
    child_code_element: int
    levels: dict[str, HierarchyLevel]
    has_children: str
    no_children: str


@dataclass(frozen=True, slots=True)
class Dictionary:
    id: str
    version: str
    status: str
    transaction_set: str
    x12_release: str
    guide_ref: str
    match: dict[str, str]
    sources: dict[str, str]
    segments: dict[str, SegmentDef]
    loops: dict[str, LoopDef]
    transaction: tuple[BodyItem, ...]
    hierarchy: Hierarchy | None
    sha256: str

    @property
    def label(self) -> str:
        s = f"{self.id}@{self.version}+sha256:{self.sha256[:12]}"
        return s + (f" ({self.status})" if self.status == DRAFT else "")

    def matches(self, header: dict[str, str | None]) -> bool:
        return all(header.get(k) == v for k, v in self.match.items())


@dataclass(frozen=True, slots=True)
class DictionarySet:
    dictionaries: tuple[Dictionary, ...]

    def select(self, header: dict[str, str | None]) -> Dictionary | None:
        for d in self.dictionaries:
            if d.matches(header):
                return d
        return None


# --- parsing -------------------------------------------------------------

def canonical_hash(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def parse_dictionary(obj: Any) -> Dictionary:
    p = _Parser()
    d = p.dictionary(obj)
    if p.errors:
        raise DictionaryError(f"{obj.get('id', '?') if isinstance(obj, dict) else '?'}: "
                              + "; ".join(p.errors))
    return d


def make_set(dictionaries: Iterable[Dictionary]) -> DictionarySet:
    ds = tuple(dictionaries)
    ids = [d.id for d in ds]
    if len(set(ids)) != len(ids):
        raise DictionaryError(f"duplicate dictionary ids: {ids}")
    for i, a in enumerate(ds):
        for b in ds[i + 1:]:
            shared = set(a.match) & set(b.match)
            if all(a.match[k] == b.match[k] for k in shared) and \
                    (set(a.match) <= set(b.match) or set(b.match) <= set(a.match)):
                raise DictionaryError(f"{a.id} and {b.id} can match the same transaction set")
    return DictionarySet(ds)


class _Parser:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    # top level
    def dictionary(self, obj: Any) -> Dictionary:
        if not isinstance(obj, dict):
            raise DictionaryError("dictionary must be a JSON object")
        need = ["format", "id", "version", "status", "transaction_set", "x12_release",
                "guide_ref", "match", "provenance", "segments", "loops", "transaction"]
        missing = [k for k in need if k not in obj]
        if missing:
            raise DictionaryError(f"{obj.get('id', '?')}: missing keys {missing}")
        if obj["format"] not in SUPPORTED_FORMATS:
            raise DictionaryError(f"{obj['id']}: unsupported format {obj['format']!r}")

        match = obj["match"]
        if not isinstance(match, dict) or not match or not set(match) <= MATCH_KEYS:
            self.err("match", f"keys must be a non-empty subset of {sorted(MATCH_KEYS)}")
            match = {}
        sources = obj["provenance"].get("sources", {}) if isinstance(obj["provenance"], dict) \
            else {}
        if not isinstance(sources, dict):
            self.err("provenance.sources", "must map source ids to citations")
            sources = {}

        segments = {sid: self.segment_def(sid, sd, sources)
                    for sid, sd in obj["segments"].items()}
        loops = {lid: self.loop_def(lid, ld, segments) for lid, ld in obj["loops"].items()}
        transaction = self.body("transaction", obj["transaction"].get("body", []), segments)
        hierarchy = self.hierarchy(obj.get("hierarchy"), loops)

        d = Dictionary(obj["id"], obj["version"], obj["status"], obj["transaction_set"],
                       obj["x12_release"], obj["guide_ref"], dict(match), dict(sources),
                       segments, loops, transaction, hierarchy, canonical_hash(obj))
        self.integrity(d)
        return d

    def segment_def(self, sid: str, sd: dict, sources: dict) -> SegmentDef:
        where = f"segments.{sid}"
        mx = sd.get("max_elements")
        if not isinstance(mx, int) or mx < 0:
            self.err(where, "max_elements must be a non-negative integer")
            mx = 0
        sets = {}
        for key in ("mandatory", "composites", "repeatable"):
            vals = sd.get(key, [])
            bad = [v for v in vals if not isinstance(v, int) or not 1 <= v <= mx]
            if bad:
                self.err(where, f"{key} positions {bad} outside 1..{mx}")
            sets[key] = frozenset(v for v in vals if isinstance(v, int))
        src = sd.get("src")
        if src is not None and src not in sources:
            self.err(where, f"src {src!r} is not a declared provenance source")
        return SegmentDef(sid, mx, sets["mandatory"], sets["composites"], sets["repeatable"], src)

    def values(self, where: str, seg_id: str, raw: Any,
               segments: dict[str, SegmentDef]) -> tuple[ValueRule, ...]:
        rules = []
        for v in raw or []:
            n, allowed = v.get("element"), v.get("in")
            if not isinstance(n, int) or not isinstance(allowed, list) or not allowed:
                self.err(where, f"bad value rule {v!r}")
                continue
            sd = segments.get(seg_id)
            if sd is not None and not 1 <= n <= sd.max_elements:
                self.err(where, f"{seg_id}{n:02d} is past max_elements {sd.max_elements}")
            if f"{seg_id}{n:02d}" not in STRUCTURAL_QUALIFIER_POSITIONS:
                self.err(where, f"{seg_id}{n:02d} is not an allowed structural qualifier "
                                "position (see STRUCTURAL_QUALIFIER_POSITIONS)")
            rules.append(ValueRule(n, frozenset(allowed)))
        return tuple(rules)

    def body(self, where: str, raw: list, segments: dict[str, SegmentDef]) -> tuple[BodyItem, ...]:
        items: list[BodyItem] = []
        for k, it in enumerate(raw):
            w = f"{where}.body[{k}]"
            usage = it.get("usage")
            if usage not in USAGES:
                self.err(w, f"usage must be one of {sorted(USAGES)}")
            if "segment" in it:
                sid = it["segment"]
                if sid not in segments:
                    self.err(w, f"segment {sid!r} is not defined in segments")
                pos = it.get("pos")
                if pos is not None and not (isinstance(pos, str) and pos.isdigit()):
                    self.err(w, f"pos must be a digit string, got {pos!r}")
                items.append(SegmentUse(sid, usage, self.count(w, it, "max_use"),
                                        self.values(w, sid, it.get("values"), segments), pos))
            elif "loop" in it:
                items.append(LoopUse(it["loop"], usage, self.count(w, it, "repeat")))
            else:
                self.err(w, "body entry needs 'segment' or 'loop'")
        return tuple(items)

    def count(self, where: str, it: dict, key: str) -> int | None:
        v = it.get(key, 1)
        if v is None:
            return None
        if not isinstance(v, int) or v < 1:
            self.err(where, f"{key} must be a positive integer or null")
            return 1
        return v

    def loop_def(self, lid: str, ld: dict, segments: dict[str, SegmentDef]) -> LoopDef:
        where = f"loops.{lid}"
        trig = ld.get("trigger", {})
        trigger = Trigger(trig.get("segment", ""),
                          self.values(f"{where}.trigger", trig.get("segment", ""),
                                      trig.get("values"), segments))
        body = self.body(where, ld.get("body", []), segments)
        return LoopDef(lid, ld.get("name", ""), trigger, body)

    def hierarchy(self, raw: Any, loops: dict[str, LoopDef]) -> Hierarchy | None:
        if raw is None:
            return None
        levels = {}
        for code, lv in raw.get("levels", {}).items():
            if lv.get("loop") not in loops:
                self.err(f"hierarchy.levels.{code}", f"loop {lv.get('loop')!r} is not defined")
            levels[code] = HierarchyLevel(code, lv.get("loop", ""), frozenset(lv.get("parents", [])))
        for code, lv in levels.items():
            for p in lv.parents - set(levels):
                self.err(f"hierarchy.levels.{code}", f"parent level {p!r} is not defined")
        cc = raw.get("child_code", {})
        return Hierarchy(raw.get("id_element", 1), raw.get("parent_element", 2),
                         raw.get("level_element", 3), raw.get("child_code_element", 4),
                         levels, cc.get("has_children", "1"), cc.get("no_children", "0"))

    # design 02 §5 integrity rules that need the whole model
    def integrity(self, d: Dictionary) -> None:
        used: set[str] = set()
        bodies = [("transaction", d.transaction)] + [(f"loops.{l.id}", l.body)
                                                     for l in d.loops.values()]
        for where, body in bodies:
            for it in body:
                if isinstance(it, LoopUse):
                    used.add(it.loop)
                    if it.loop not in d.loops:
                        self.err(where, f"loop {it.loop!r} is not defined in loops")
            self.siblings_distinct(where, body, d)
            self.positions_ordered(where, body)
        for lid in sorted(set(d.loops) - used):
            self.err(f"loops.{lid}", "defined but never placed in any body")

        for l in d.loops.values():
            first = l.body[0] if l.body else None
            if not (isinstance(first, SegmentUse) and first.segment == l.trigger.segment
                    and first.values == l.trigger.values):
                self.err(f"loops.{l.id}", "trigger must equal the first body entry")
            if isinstance(first, SegmentUse) and first.usage != "R":
                self.err(f"loops.{l.id}", "trigger segment must be usage R")

        if d.hierarchy:
            h = d.hierarchy
            for code, lv in h.levels.items():
                l = d.loops.get(lv.loop)
                if l is None:
                    continue
                want = (ValueRule(h.level_element, frozenset({code})),)
                if l.trigger.segment != "HL" or l.trigger.values != want:
                    self.err(f"hierarchy.levels.{code}",
                             f"loop {l.id} must be triggered by HL{h.level_element:02d}={code}")

    def positions_ordered(self, where: str, body: tuple[BodyItem, ...]) -> None:
        last = None
        for it in body:
            if isinstance(it, SegmentUse) and it.pos is not None:
                if last is not None and int(it.pos) < int(last):
                    self.err(where, f"segment {it.segment} pos {it.pos} comes after pos {last}")
                last = it.pos

    def siblings_distinct(self, where: str, body: tuple[BodyItem, ...], d: Dictionary) -> None:
        """No two entries of one body may claim the same incoming segment (design 02 §5.4)."""
        claims: list[tuple[str, Trigger]] = []
        for it in body:
            if isinstance(it, SegmentUse):
                claims.append((f"segment {it.segment}", Trigger(it.segment, it.values)))
            elif it.loop in d.loops:
                claims.append((f"loop {it.loop}", d.loops[it.loop].trigger))
        for i, (na, ta) in enumerate(claims):
            for nb, tb in claims[i + 1:]:
                if ta.segment == tb.segment and _overlap(ta.values, tb.values):
                    self.err(where, f"{na} and {nb} cannot be told apart "
                                    f"(same segment {ta.segment}, overlapping qualifiers)")


def _overlap(a: tuple[ValueRule, ...], b: tuple[ValueRule, ...]) -> bool:
    """True unless some element constrained by both has disjoint allowed values."""
    bmap = {r.element: r.values for r in b}
    return not any(r.element in bmap and not (r.values & bmap[r.element]) for r in a)
