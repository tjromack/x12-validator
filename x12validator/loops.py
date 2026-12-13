"""Loop walker (Phase 4): place each segment of a transaction set in the loop tree.

Pure and deterministic, no backtracking: the dictionary's integrity rules
(design 02 §5.4) guarantee that at most one entry of a body can claim a given
segment, so the search below never has to guess. Design: design 02 §4, §8.

For each segment the walker keeps a stack of open frames (the transaction root,
then one frame per open loop occurrence). A frame has a cursor: the position
group of the entry matched last. Entries that share a base-standard `pos` form
one group and are mutually unordered; a loop entry takes its trigger's `pos`,
so same-position sibling loops (2310A..F, 2330A..G, ...) are unordered too.

Search order for an incoming segment:
  1. forward, innermost frame first: an entry at or after the cursor group
     -> accept (closing any frames above the one that matched);
  2. backward: an entry before the cursor group of an open frame
     -> seg.out_of_order / loop.out_of_order, then recover into it;
  3. the identifying qualifier is accepted by no entry anywhere in the dictionary
     -> ele.bad_qualifier (a forward loop with that trigger segment is still
     entered, to absorb its body);
  4. otherwise -> seg.not_allowed_here. If the segment opens some loop of the
     dictionary that is not reachable here, an *orphan* frame for that loop is
     opened so its body is absorbed instead of cascading; an orphan is not
     checked for missing entries (its placement is already the error).

Missing required entries are reported when their frame closes, not when they
are skipped, so a pair of swapped loops yields one out_of_order finding rather
than also a spurious missing_required. The anchor is still the segment that
came where the entry should have been (contract §5: BEFORE that segment).
When the set has no SE (truncated), the end-of-set close is not checked:
env.missing_se already says the set is incomplete, and everything after a cut
would be "missing".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .codes import finding
from .dictionary import BodyItem, Dictionary, LoopDef, LoopUse, SegmentUse, ValueRule
from .envelope import ENVELOPE_IDS
from .model import Anchor, Finding, Segment
from .tokenizer import SEGMENT_ID

Path = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WalkResult:
    findings: tuple[Finding, ...]
    paths: dict[int, Path]  # segment_index -> loop path (root-level segments: ())


@dataclass(slots=True)
class _Frame:
    loop: LoopDef | None          # None = transaction root
    body: tuple[BodyItem, ...]
    groups: tuple[int, ...]       # position group of each body entry
    path: Path
    cursor: int = 0               # group of the entry matched last
    counts: list[int] = field(default_factory=list)
    skipped: dict[int, Segment] = field(default_factory=dict)
    orphan: bool = False          # opened out of place by error recovery

    @property
    def name(self) -> str:
        return self.loop.id if self.loop else "transaction"


def walk(segments: tuple[Segment, ...], d: Dictionary, closed: bool) -> WalkResult:
    """Walk one transaction set: `segments` runs from its ST through its SE (or cut)."""
    return _Walker(d).run(segments, closed)


class _Walker:
    def __init__(self, d: Dictionary) -> None:
        self.d = d
        self.out: list[Finding] = []
        self.paths: dict[int, Path] = {}
        self._groups: dict[int, tuple[int, ...]] = {}
        # segment ID -> every non-empty identifying rule set in the dictionary. An
        # entry without rules accepts any value, so it is no evidence that a value
        # identifies something elsewhere; only constrained entries count.
        self.anywhere: dict[str, list[tuple[ValueRule, ...]]] = {}
        self.opens: dict[str, list[LoopDef]] = {}
        for body in [d.transaction] + [l.body for l in d.loops.values()]:
            for it in body:
                if isinstance(it, SegmentUse) and it.values:
                    self.anywhere.setdefault(it.segment, []).append(it.values)
        for l in d.loops.values():
            self.opens.setdefault(l.trigger.segment, []).append(l)

    # --- frames ----------------------------------------------------------

    def frame(self, loop: LoopDef | None, body: tuple[BodyItem, ...], path: Path) -> _Frame:
        f = _Frame(loop, body, self.groups(body), path, counts=[0] * len(body))
        f.counts[0] = 1  # the trigger (or ST) is what opened the frame
        return f

    def groups(self, body: tuple[BodyItem, ...]) -> tuple[int, ...]:
        key = id(body)
        if key not in self._groups:
            out, g, last = [], -1, object()
            for it in body:
                pos = self.pos(it)
                if pos is None or pos != last:
                    g += 1
                out.append(g)
                last = pos
            self._groups[key] = tuple(out)
        return self._groups[key]

    def pos(self, it: BodyItem) -> str | None:
        if isinstance(it, SegmentUse):
            return it.pos
        first = self.d.loops[it.loop].body[0]
        return first.pos if isinstance(first, SegmentUse) else None

    def close(self, f: _Frame, at: Segment) -> None:
        if f.orphan:
            return
        for k, it in enumerate(f.body):
            if it.usage != "R" or f.counts[k]:
                continue
            anchor = f.skipped.get(k, at)
            if isinstance(it, SegmentUse):
                self.out.append(finding("seg.missing_required", anchor, Anchor.BEFORE,
                                        expected=it.segment, detail=f.name))
            else:
                self.out.append(finding("loop.missing_required", anchor, Anchor.BEFORE,
                                        expected=it.loop, detail=self.d.loops[it.loop].name))

    # --- matching --------------------------------------------------------

    def claims(self, it: BodyItem) -> tuple[str, tuple[ValueRule, ...]]:
        if isinstance(it, SegmentUse):
            return it.segment, it.values
        t = self.d.loops[it.loop].trigger
        return t.segment, t.values

    def find(self, stack: list[_Frame], seg: Segment, *, forward: bool,
             exact: bool) -> tuple[int, int] | None:
        """(depth, entry index) of the first claiming entry, innermost frame first."""
        for depth in range(len(stack) - 1, -1, -1):
            f = stack[depth]
            for k in range(1, len(f.body)):  # entry 0 opened the frame; a repeat is the parent's
                if (f.groups[k] >= f.cursor) != forward:
                    continue
                sid, rules = self.claims(f.body[k])
                if sid == seg.id and (not exact or _accepts(seg, rules)):
                    return depth, k
        return None

    # --- the walk ----------------------------------------------------------

    def run(self, segments: tuple[Segment, ...], closed: bool) -> WalkResult:
        st = segments[0]
        stack = [self.frame(None, self.d.transaction, ())]
        self.paths[st.index] = ()
        for seg in segments[1:]:
            self.step(stack, seg)
        if closed:
            for f in reversed(stack):
                self.close(f, segments[-1])
        return WalkResult(tuple(self.out), self.paths)

    def step(self, stack: list[_Frame], seg: Segment) -> None:
        if (not SEGMENT_ID.fullmatch(seg.id) or seg.id not in self.d.segments
                or (seg.id in ENVELOPE_IDS and seg.id != "SE")):
            self.paths[seg.index] = stack[-1].path  # reported by the tokenizer/segment/envelope pass
            return

        hit = self.find(stack, seg, forward=True, exact=True)
        if hit:
            self.accept(stack, seg, *hit)
            return

        hit = self.find(stack, seg, forward=False, exact=True)
        if hit:
            depth, k = hit
            it, f = stack[depth].body[k], stack[depth]
            if isinstance(it, LoopUse):
                self.out.append(finding("loop.out_of_order", seg, actual=it.loop,
                                        detail=f.name))
                # Recover without closing the frames above its owner: the misplaced
                # occurrence goes on top, and what follows it resumes where it was.
                self.bump(f, k, seg)
                self.enter(stack, it, f.path)
            else:
                self.out.append(finding("seg.out_of_order", seg, actual=seg.id, detail=f.name))
                self.bump(f, k, seg)
            self.paths[seg.index] = stack[-1].path if isinstance(it, LoopUse) else f.path
            return

        known = self.anywhere.get(seg.id, [])
        if known and not any(_accepts(seg, rules) for rules in known):
            fwd = self.find(stack, seg, forward=True, exact=False)
            self.bad_qualifier(stack, seg, fwd or self.find(stack, seg, forward=False,
                                                            exact=False))
            if fwd and isinstance(stack[fwd[0]].body[fwd[1]], LoopUse):
                self.accept(stack, seg, *fwd, limits=False)  # absorb the loop's body
            else:
                self.paths[seg.index] = stack[-1].path
            return

        self.out.append(finding("seg.not_allowed_here", seg, actual=seg.id,
                                detail=stack[-1].name))
        loop = next((l for l in self.opens.get(seg.id, ())
                     if _accepts(seg, l.trigger.values)), None)
        if loop is not None:
            stack.append(self.frame(loop, loop.body, stack[-1].path + (loop.id,)))
            stack[-1].orphan = True
        self.paths[seg.index] = stack[-1].path

    def accept(self, stack: list[_Frame], seg: Segment, depth: int, k: int, *,
               limits: bool = True) -> None:
        self.pop_to(stack, depth, seg)
        f = stack[depth]
        g = f.groups[k]
        if g > f.cursor:
            for j in range(len(f.body)):
                if f.cursor <= f.groups[j] < g and not f.counts[j]:
                    f.skipped.setdefault(j, seg)
            f.cursor = g
        self.bump(f, k, seg, limits)
        it = f.body[k]
        if isinstance(it, LoopUse):
            self.enter(stack, it)
        self.paths[seg.index] = stack[-1].path

    def pop_to(self, stack: list[_Frame], depth: int, seg: Segment) -> None:
        while len(stack) > depth + 1:
            self.close(stack.pop(), seg)

    def enter(self, stack: list[_Frame], it: LoopUse, owner: Path | None = None) -> None:
        loop = self.d.loops[it.loop]
        base = stack[-1].path if owner is None else owner
        stack.append(self.frame(loop, loop.body, base + (loop.id,)))

    def bump(self, f: _Frame, k: int, seg: Segment, limits: bool = True) -> None:
        f.counts[k] += 1
        it = f.body[k]
        limit = it.max_use if isinstance(it, SegmentUse) else it.repeat
        if limits and limit is not None and f.counts[k] == limit + 1:  # first excess only
            code = "seg.max_use_exceeded" if isinstance(it, SegmentUse) \
                else "loop.max_repeat_exceeded"
            self.out.append(finding(code, seg, expected=str(limit),
                                    actual=it.segment if isinstance(it, SegmentUse) else it.loop,
                                    detail=f.name))

    def bad_qualifier(self, stack: list[_Frame], seg: Segment,
                      hit: tuple[int, int] | None) -> None:
        """`hit`: a same-ID entry in an open frame, if any; `expected` then lists what
        is allowed here, otherwise what the segment's qualifier may be anywhere."""
        here = [rs for f in stack for it in f.body[1:]
                for sid, rs in [self.claims(it)] if sid == seg.id and rs]
        cands = here or self.anywhere[seg.id]
        hit_rules = self.claims(stack[hit[0]].body[hit[1]])[1] if hit else ()
        rules = hit_rules or cands[0]
        rule = next(r for r in rules if _value(seg, r.element) not in r.values)
        allowed = {v for rs in cands for r in rs if r.element == rule.element
                   for v in r.values}
        el = seg.element(rule.element)
        self.out.append(finding("ele.bad_qualifier", seg, element=rule.element,
                                offset=seg.offset if el is None else el.offset,
                                expected=",".join(sorted(allowed)),
                                actual="absent" if el is None else el.raw))


def _value(seg: Segment, n: int) -> str | None:
    el = seg.element(n)
    return None if el is None else el.raw


def _accepts(seg: Segment, rules: tuple[ValueRule, ...]) -> bool:
    return all(_value(seg, r.element) in r.values for r in rules)
