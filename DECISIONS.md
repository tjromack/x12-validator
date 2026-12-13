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

## 2026-12-12 — Loop walker: placement rules and error recovery (Phase 4)
Recorded in full in design 02 §4.4 and §5a. In short:
- **Same-position sibling loops are unordered**, like same-position segment variants. A loop
  entry takes its trigger's base `pos`. The cost: an order the IG presents but the base standard
  does not fix (such as `2010BB` before `2010BA`) is accepted.
- **New code `seg.out_of_order`**, apart from `seg.not_allowed_here`. "Belongs earlier in this
  loop" and "has no place in any open loop" call for different fixes.
- **`ele.bad_qualifier` means the qualifier identifies nothing in the dictionary.** A valid
  qualifier in the wrong place (`NM1*85` before its `HL`) is `seg.not_allowed_here`. Entries
  without `values` don't count as evidence either way.
- **Missing-required is reported at frame close**, and is not checked at all at the end of a set
  with no `SE`. Orphan frames from recovery are not checked for missing entries.
- **`max_use` / `repeat` violations are errors** whatever the entry's usage (resolves design 02
  §7's open question). Only the first excess occurrence is reported.
Why: one input error should produce one finding where the structure allows it. Recovery
heuristics exist only to stop cascades. They never suppress a finding about the segment that
triggered them.

## 2026-12-12 — Leak-guard ranges (pin 1)
`tests/test_leak.py` flags any run of **9 or more digits** that does not start with `000`. It also
flags formatted SSNs outside areas 000, 666 and 9xx, formatted EINs outside prefix 00, and phone
numbers outside 555-0100..0199. All of these are ranges that are never issued or are reserved as
fictional. This is stricter than the identifiers' own validity rules (no NPI Luhn check, no list
of EIN campus prefixes), on purpose: a simple rule is easier to trust, and synthetic data never
needs a 9+ digit value except a 000-prefixed control number. It scans `tests/fixtures/`,
`samples/`, and the files that build synthetic data. Change the ranges only by recording a new
decision here.

## 2026-12-12 — Fixtures are generated from hand-written cases; numbers are generated too
`tools/make_fixtures.py` defines every case: a named mutation of a clean synthetic baseline, plus
a **hand-written primary finding**, which is the oracle. It refuses to write a case whose primary
does not fire. The rest of the snapshot is the checker's output and is reviewed as a diff. One
fixture per registered code: "every code is some fixture's primary" is a test. Body mutations are
re-enveloped with a correct SE01, so a case proves its own check and not an incidental count
mismatch. `VERIFICATION.md` is generated by `tools/verify_report.py` and tested to be current, and
every mutation survivor must carry a hand-written reason. That makes every published number
reproducible, and keeps any of them from going stale silently.

## 2026-12-12 — v1 ships 837P only; 835 follows
TODO.md names the fallback for a long build: "cut transaction coverage (ship 837P first, add 835
after) before cutting the fixture suite". v1 takes it. An 835 file gets tokenizer and envelope
checks plus `env.unsupported_transaction`. README, VERIFICATION.md and the card all say so. The
walker and dictionary format are generic, so 835 means a dictionary, a clean baseline and its
fixtures, with no engine change.

## 2026-12-12 — Published numbers and sample output are generated
`tools/verify_report.py` writes VERIFICATION.md, the README's sample-output and numbers blocks,
and `docs/card.md` from one computation. `tests/test_verification.py` fails if any of them
differs from what the code produces now. A README number or sample can't drift from the code.

## 2026-12-13 — License: MIT
The repository is MIT-licensed, copyright Trevor J. Romack. A public portfolio repo with no license
is "all rights reserved", so nobody could reuse it. MIT is short, and it sits easily beside the
BSD-style license of the pyx12 data the dictionary derives from. That data keeps pyx12's terms
(`tools/README.md`). Rejected: Apache-2.0. Its patent grant buys nothing for a structural
validator, and it is longer to read.

## 2026-12-13 — v0.1.0 ships with the dictionary `draft-unverified`
v0.1.0 is released with the 837P dictionary still `draft-unverified`. `pytest -m release` stays red
on purpose until the dictionary is reviewed against a second, independent source: the
005010X222A1 guide itself, or a published CMS/MAC 837P companion guide. Reasons:
- The playbook's P1 limits already exclude guide conformance and certification.
- Every report, the README, VERIFICATION.md and the card name the draft status, so nothing claims
  more than it is.
- The review needs a source this build does not hold.

Rejected: holding the release until the review is done. That blocks a finished build on a
document that may cost money or time to obtain, and it changes no number the build publishes.
The review, when it happens, is a dictionary version bump (design 02 §2), not an engine change.

## 2026-12-13 — 835 stays out of v0.1.0
This confirms the 2026-12-12 entry. P1 is the playbook's short stall-breaker build. 835 is a
dictionary, a clean baseline and its fixtures, with no engine change, so it comes later as a
minor version (v0.2.0). It is not a reason to hold v0.1.0.

## 2026-12-13 — Leak-guard rule and survivor reasons re-reviewed; both stand
The leak-guard ranges (2026-12-12 entry) are kept as they are. The 14 reviewed mutation survivors
were re-checked against the dictionary. Each reason holds:
- the PER and HI max-use limits;
- the situational 2010BA N3/N4/DMG and 2300 DTP/REF;
- the situational 2310B loop;
- the unordered 2010BA/2010BB and 2330A/2330B pairs.

## 2026-12-13 — Error analysis and README screenshot are generated too
VERIFICATION.md §3 (findings per edit, the largest cascades, and where findings land relative to
the edit) and `docs/img/report.svg` (the README's screenshot) are written by
`tools/verify_report.py` and covered by the same staleness test. The cascade explanation in §3 is
prose, so the generator guards it: if a cascade of 5 or more findings ever comes from a segment
other than HL, CLM or SBR, generation fails until the prose is rewritten. The screenshot is drawn
from the CLI's real output, not captured, so it can't show output the CLI no longer prints.

## 2026-12-13 — CI actions moved to v7
`actions/checkout` and `actions/setup-python` were moved from v4/v5 to v7, off the deprecated
Node 20 runtime. The workflow is otherwise unchanged.

## 2026-12-13 — Public test files: fetched by hash, never committed; another project's tests are the oracle
Gate 7 is raised by running public 837P files from outside this repo. The source is the
`005010X222A1` test resources of imsweb/x12-parser (BSD-3-Clause), pinned by commit and per-file
sha256 in `tools/public-samples.json`. There are 23 files. The 999 files and the 837I file in the
same directory are excluded.

**Never committed.** The files hold values shaped like real identifiers (NPI, TIN, 10-digit
phone), and pin 1 keeps any such value out of the repository. `tools/public_samples.py --fetch`
downloads them into the gitignored `.cache/` and refuses any byte difference.
`docs/PUBLIC-SAMPLES.md` publishes codes, positions, segment IDs, loop names and counts only, and
the leak guard scans it.

**Oracle.** That project's own tests assert specific errors for 12 of the files (26 named errors).
They are transcribed with a link to each line and matched under one written rule per kind of error.
imsweb reports no positions, so matching is by kind of error, segment and loop. A miss needs a
hand-written reason. The one miss, `CLM05`, is a guide-level requirement and out of scope.

**Rejected sources:**
- pyx12's test data: a single 4010 837I only.
- LinuxForHealth/x12: its 837P files declare `X222A2`, and several follow the guide's own worked
  examples, whose copyright is X12's.

**Rejected: committing the files with the leak guard relaxed for them.** That would put
identifier-shaped values in the repo, which pin 1 forbids whatever their origin.

**CI.** A `public-samples` job fetches the files and fails if the report or the README block
differs from a fresh run. The main suite stays offline: those checks skip without the cache.
