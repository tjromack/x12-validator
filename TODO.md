# TODO — x12-validator (build P1)

Build spine. Order is dependency-first; the verification work is **part of the build**, not a
follow-up. Nothing is "done" until it ships with the fixture(s) that prove it. Target: clear the
§01 gate at **14+**, then the case study.

## Phase 0 — Repo spine
- [x] Python package `x12validator/` with `__main__.py`; `pyproject.toml` (stdlib-only core).
- [x] `pytest` wired; empty `samples/` and `tests/fixtures/` trees with a README each.
- [x] Decide the web-view question (defer to v1.1 unless trivial) — record in `DECISIONS.md`.

## Phase 1 — Tokenizer (pure, no I/O)
- [x] Read delimiters from the `ISA` segment (element sep, sub-element sep, segment terminator).
- [x] Tokenize into an ordered list of segments, each with its elements, **keeping 1-based
      positions** (segment index, element index) and raw offsets.
- [x] Surface tokenizer-level failures as positioned findings: missing/instance terminator,
      truncated final segment, stray control characters.

## Phase 2 — Envelope & control reconciliation
- [x] `ISA`↔`IEA`, `GS`↔`GE`, `ST`↔`SE` nesting and pairing.
- [x] Control-number matching (`ISA13`↔`IEA02`, `GS06`↔`GE02`, `ST02`↔`SE02`).
- [x] Count reconciliation: `SE01` segment count equals actual; `GE01`, `IEA01` group/set counts.

## Phase 3 — Segment & element rules
- [x] 837P dictionary generated from pinned public sources (`tools/`), integrity-checked at load.
- [ ] 835 dictionary.
- [~] Segment dictionary per transaction (837P, 835): recognized IDs, required segments, element
      count bounds, and **structural** qualifier checks (value is a known qualifier code — not
      semantic validity).
- [x] Positioned findings for: unknown segment, element-count violation, missing mandatory
      element, misplaced component/repetition separator, trailing separator (W).
- [x] Missing required segment and bad qualifier → done in Phase 4 (loop walker).

## Phase 4 — Loop structure
- [x] 837P loop/hierarchy ordering, including `HL` hierarchical levels and parent links
      (`loops.py` walker, `hierarchy.py` HL pointers; design 02 §5a).
- [ ] 835 loop ordering (needs the 835 dictionary; the walker is generic).
- [x] Positioned findings for out-of-order / misnested loops, missing required segments/loops,
      max use/repeat, bad qualifier, not-allowed-here; loop context on every finding.

## Phase 5 — Report & CLI
- [ ] Finding model: `{segment_id, segment_index, element_index, subelement_index, loop, code, message}`.
- [ ] Human-readable report; `--json` machine-readable report; non-zero exit on findings.

## Phase 6 — Verification (the differentiator)
- [ ] **Clean baseline** 837P + 835 → zero findings.
- [ ] **Malformed fixture suite**, each asserting its specific error **and position**: missing
      terminator · out-of-order loop · bad qualifier · truncated transaction · `SE` count mismatch ·
      `ISA`/`IEA` control mismatch · unknown segment · element-count violation.
- [ ] **No-real-identifiers guard** across all fixtures (the "leak" test).
- [ ] Publish the **kill rate** across the malformed suite (real numbers only).

## Phase 7 — Ship artifacts (§09 definition of done)
- [ ] README final: what it does / for whom / what it does **not** do / quickstart / verification /
      limits.
- [ ] Clean-clone **Action** (gate 1 as a badge) + a cold-run command on the card.
- [ ] `DECISIONS.md` current (stack, scope boundaries, web-view call).
- [ ] Your own cold run captured for the case study's "what broke."
- [ ] `/work` case study + `/builds` card (demonstrates line, verification pill, try-it, link).

---
**Likely failure mode: scope creep toward semantic validation.** Hold v1 to *structure*. If it runs
long, cut transaction coverage (ship 837P first, add 835 after) before cutting the fixture suite.
