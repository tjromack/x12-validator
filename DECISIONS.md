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
