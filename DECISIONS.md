# Decisions

Each entry gives the date, the decision and the reason. Change a decision by adding a new entry,
not by editing an old one.

## 2026-12-12 — Web view deferred to v1.1
The thin web view (FastAPI upload page or static viewer) is **out of v1**. v1 ships the core and
the CLI. The core already returns JSON-serializable findings, so a later view stays a thin
wrapper around it.

## 2026-12-12 — Dictionary sources: structural skeleton only, publicly cited
The 005010X222A1 implementation guide is copyrighted (X12). The 837P dictionary holds only the
structural skeleton: segment and loop IDs, order, usage, repeat counts, and the qualifiers that
identify a loop. Each piece is cited to a **public** source, such as CMS or payer companion
guides or public X12 example material. Until it is verified, the dictionary has
`status: "draft-unverified"`, and the release check fails on that status.
(design 02 §2, §7)

## 2026-12-12 — One interchange per input in v1
Anything after `IEA` is reported as `env.content_after_iea`. (design 01 §2)

## 2026-12-12 — Warnings exit 0 unless `--strict`
`WARNING` findings (for example `tok.bom`, `ele.trailing_separator`) do not fail the run unless
`--strict` is passed. (design 01 §5)

## 2026-12-12 — Fixture assertion policy
Each malformed fixture's **primary** finding must match exactly on code and position. The **full**
list of findings is compared to a reviewed snapshot (`expected.json`), so a change in the follow-on
findings shows up as a diff. A fixture "kills" when its primary finding fires at the exact
position. (design 01 §6)

## 2026-12-12 — Fatal tokenizer findings are the one position exception
When the delimiters cannot be determined (`tok.no_isa`, `tok.bad_delimiters`), no segments exist,
so the finding is pinned to `segment_index` 1 (the would-be ISA) by convention. This is the only
case where a finding does not point at a tokenized segment. (design 01 §5)

## 2026-12-12 — Checks that depend on loop placement move to Phase 4
Qualifier checks (`ele.bad_qualifier`), required-segment presence, `max_use` and
`seg.not_allowed_here` depend on which loop a segment is in, and only the loop walker knows that.
So they ship with the walker in Phase 4. Phase 3 covers the dictionary (format, loader, integrity
rules) and the checks that hold wherever a segment appears: recognized ID, element count,
base-standard mandatory elements, and where component or repetition separators may appear.

## 2026-12-12 — Base segment shapes sourced from Stedi's public 005010 reference
`max_elements`, `mandatory`, `composites` and `repeatable` for the 45 segments used by 837P
come from Stedi's public X12 Release 5010 segment pages
(`https://www.stedi.com/edi/x12-005010/segment/<ID>`), one URL per segment, cited in the
dictionary. **Single source, not yet cross-checked against a second one.** Several values
corrected design-doc guesses: base `CLM` mandates only CLM01, and `N4` has no mandatory
elements. Requirements the implementation guide adds on top of the base standard are not
encoded. Encoding them would be IG conformance (pin 4).
