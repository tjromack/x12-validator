---
title: x12-validator
summary: A structural validator for X12 837P claim files that pins every error to its segment, element and loop, with each check proven by a fixture that fires at that position.
date: 2026-12-13
tech:
  - python
  - x12
  - edi
  - pytest
  - github-actions
lenses:
  - data-engineering
demonstrates: Parsing and validating a rigid industry interchange format against its structural rules.
featured: false
order: 6
draft: false
repo: https://github.com/tjromack/x12-validator
---

{/* Draft for src/content/projects/x12-validator.mdx. Every number below comes from
    VERIFICATION.md and docs/PUBLIC-SAMPLES.md in the repo; regenerate it (python tools/verify_report.py)
    before publishing and re-check each one. Placement steps: docs/SITE-HANDOFF.md. */}

## Overview

A professional claim travels from a provider to a payer as an X12 837P file. That is a flat run of
segments such as `NM1*IL*1*DOE*JANE~`, which only make sense through a nested loop structure the
file never spells out. A claim that breaks that structure is rejected, often by an automated front
end whose message names a segment count and little else.

`x12-validator` parses an 837P interchange and reports every structural error it finds, each one
pinned to its segment index, element and component, and to its place in the loop tree
(`2000A > 2000B > 2010BA`). It runs from a fresh clone with nothing installed:
`python -m x12validator samples/837p-full.x12`. It covers 40 finding codes across the tokenizer,
the envelope, segment shape, loop placement and the HL hierarchy, from 38 loops and 41 segment
definitions held as data.

It was built with Claude Code.

## The problem

The rules for a valid 837P are spread across three layers:
- the delimiters, which the file declares in its first 106 characters;
- the envelope, which nests three levels deep and reconciles its own segment counts;
- the loop tree, where the same `NM1` segment means a billing provider, a subscriber or a payer
  depending on its qualifier and on what came before it.

A file that is wrong in any of these is rejected. "Where exactly is it wrong" is a parsing problem
before it is a business problem. Answering it by hand means counting segments.

## Constraints

**The specification is copyrighted.** The 005010X222A1 implementation guide is sold by X12 and
cannot be reproduced. The dictionary holds only structural facts: segment IDs, order, usage,
repeats and identifying qualifiers. The loop skeleton is derived from the pyx12 project's map,
and the segment shapes from Stedi's public 005010 reference. Both sources are pinned by sha256, so
the dictionary rebuilds byte for byte.

**No real data, ever.** Claim files carry protected health information. Every input is synthetic
and built in the repo. A test fails the build if any fixture or sample holds a value shaped like an
NPI, TIN, SSN or phone number outside ranges that are never issued.

**A stranger has to be able to run it cold.** The validation core is standard-library Python and
does no I/O: bytes in, a report out. The CLI and file reading are thin shells around it.

**A finding without a position is a bug.** Every finding carries its segment ID, 1-based segment
index, element, component, repetition, loop and loop path. That contract was fixed before any
check existed, because every fixture assertion depends on it.

## Architecture

Five passes over one tokenized interchange, each pure:

1. **Tokenizer.** Reads the delimiters from the fixed-width `ISA`. Reports missing or suspected
   missing terminators, truncation, empty segments and control characters.
2. **Envelope.** Pairs and nests `ISA`/`IEA`, `GS`/`GE` and `ST`/`SE`, matches control numbers,
   and reconciles the `SE01`, `GE01` and `IEA01` counts.
3. **Segment shape.** Checks segment IDs, element counts, the base standard's mandatory elements,
   and where components and repetitions are allowed.
4. **Loop walker.** Places every segment in the 837P loop tree with a stack of open loops. It
   reports out-of-order segments and loops, missing required ones, excess repeats, qualifiers that
   identify nothing, and segments with no place where they stand.
5. **HL pass.** Checks `HL01` numbering, `HL02` parent pointers and parent levels, and `HL04`
   against whether a child actually follows.

Findings are sorted by position and then joined to their context: group, transaction, position in
the set, loop and loop path. Every report names the dictionary version and hash that produced it.

## Key decisions

**Chose rules as versioned data over rules as code.** The 837P loop tree and segment shapes live
in a generated, integrity-checked JSON dictionary. The walker is generic, so 835 is a new
dictionary rather than new code. The cost is a build step: the dictionary is generated from pinned
sources, and a rule fix is a dictionary version, not a one-line edit.

**Chose to report what doesn't fit over guessing what was meant.** When a segment can't be placed,
the walker reports it where it stands and opens an "orphan" frame to absorb the rest of a
misplaced loop. It does not try to repair the file into the structure it might have intended. The
cost is noise: deleting the `CLM` that opens a claim makes 11 findings, because each segment of the
claim's body now has no home. Every one of those findings is still at its correct position.

**Chose to treat same-position sibling loops as unordered.** The guide lists 2010BA (subscriber)
before 2010BB (payer). In the base standard they are one position, split by qualifier. Requiring
the guide's order would flag files that are valid under the base standard. The cost is stated in
the verification report: a swap of the two is accepted, and it shows up there as a reviewed
survivor.

**Chose a hand-written oracle for every fixture.** Each malformed case states, by hand, the finding
it must raise: code, segment index, anchor, element, component and repetition. The generator
refuses to write a case whose stated finding doesn't fire. The checker's full output is kept as a
reviewed snapshot, but the hand-written finding is what decides pass or fail.

## How it's verified

All of the numbers below are generated by one script and tested against what the code computes,
so none can drift from the code.

| Check | Result |
|---|---|
| Malformed fixtures whose hand-written finding fires at the exact position | **40/40** |
| Finding codes that are the stated finding of at least one fixture | **40/40** |
| Findings on clean baselines (3 files) | **0** |
| Segment mutants detected, excluding 14 reviewed equivalent mutants | **185/185** |
| Errors named by an independent project's tests, reported in the named loop | **25/26** |

The mutation sweep takes every single-segment delete, every duplicate, and every swap of adjacent
segments, across both clean baselines: 199 mutants. `SE01` is recomputed for each one, so the
segment count can't be what catches it. 14 mutants raise nothing, and each is listed with the
reason it is a valid file: a situational segment removed, a segment within its use limit
duplicated, or two unordered siblings swapped.

The error analysis covers the 185 detected mutants:
- 116 produce exactly one finding. The median is 1 and the maximum is 11.
- All 7 that produce 5 or more edit the first segment of a loop: an `HL`, a `CLM` or an `SBR`.
- 181 have a finding at the edited segment. The other 4 have one a single segment away:
  - In three, a deleted loop is reported where the walker learns it is absent.
  - In one, a swapped `NM1*82` is a valid loop where it lands (2330D, the other payer's rendering
    provider), so the error surfaces at the next segment.

**Public files and an oracle this build did not write.** The fixtures were written alongside the
checker, so they prove only that each check fires where it claims. For an outside measure, the
validator was run after release on 23 public 837P test files from another project, imsweb's Java
X12 parser (BSD-3-Clause). It uses that project's own test assertions as the oracle. Its tests
name 26 specific errors across 12 of the files, such as "N3 in loop 2010AA is required but not
found" and "2010AA appears too many times". **25 of the 26** are reported here, in the loop they
name. The miss is `CLM05`, which the implementation guide requires and the base standard does not,
so it falls outside the stated scope.

The run also turned up what the other parser doesn't check. Every one of its files declares
`SE*25` whatever its length (one file holds 11,486 segments), and HL IDs restart within a
transaction. Even the file its tests assert is error-free draws 4 findings here, and a plain
recount confirms each one. The files are fetched by pinned hash and never committed, because they
hold values shaped like real identifiers. Only codes, positions and counts are published.

CI runs the try-it command from a fresh checkout with nothing installed, on Linux and Windows,
under Python 3.11 and 3.13. Then it runs the suite and the installed entry point. A separate job
fetches the public files and fails if the published run differs from a fresh one.

## What broke

**The first loop walker turned one misplaced segment into a long cascade.** Moving a single
segment produced a screenful of findings, most of them wrong in kind. Two causes. A valid
qualifier in the wrong place, such as a billing-provider `NM1*85` before its `HL`, was reported as
a bad qualifier. And recovery re-entered the wrong loop, so every segment after it looked
misplaced. The fixes:
- `ele.bad_qualifier` now means "identifies nothing anywhere in the dictionary".
- A misplaced loop's body is absorbed by an orphan frame that skips missing-segment checks.
- Recovering from an out-of-order segment no longer closes the loops around it.

The cascade sizes are now measured on every run and published.

**The first mutation sweep was perfect for the wrong reason.** Deleting or duplicating any segment
changes the `SE01` count, so the envelope check caught every such mutant, and the loop rules were
never exercised. Recomputing `SE01` per mutant turned a meaningless 100% into 185 detections and
14 survivors, each of which needed a written reason.

**The first CI run failed on Linux over a hash taken on Windows.** The dictionary cites the sha256
of the source snapshot it was built from. That hash had been computed from a CRLF working copy,
while the committed file is LF. Marking the source snapshots as binary in `.gitattributes` and
rebuilding fixed it. The two-OS CI matrix is what caught it.

## Limits

**Structure, not meaning.** It does no adjudication, pricing or payment math, and no code-set
validation: diagnosis, procedure and place-of-service codes are not checked.

**Not implementation-guide conformance or certification.** It applies the base standard's segment
rules and the guide's loop skeleton. It does not apply situational ("required when …") rules or
element requirements the guide adds.

**The dictionary is `draft-unverified`.** It is built from cited public sources but not reviewed
against the guide, and every report says so. A finding is only as right as the dictionary entry
behind it.

**837P only.** An 835 remittance gets tokenizer and envelope checks and an "unsupported
transaction" error.

**No production file has been run.** The fixtures are synthetic and were written alongside the
checker, so the 40/40 is a regression floor. The public files are another project's test files,
not claims a real submitter sent, and that project's assertions name a loop, not a position.

**One interchange per file.** A file holding more than one interchange is validated up to the first
`IEA`. The rest is reported, not checked: one public file holds 312 interchanges.

## What I'd do differently

**Recompute derived counts in a mutation sweep from the first run.** A check that catches every
mutant on its first run is the one to distrust. The `SE01` lesson applies to any sweep over data
that carries its own totals.

**Measure the cascade before writing the recovery rules.** The walker's recovery was redesigned
once, after the fact. A findings-per-edit measure from day one would have shaped it first time.

## Links

- Repository: [github.com/tjromack/x12-validator](https://github.com/tjromack/x12-validator)
- Verification report: [`VERIFICATION.md`](https://github.com/tjromack/x12-validator/blob/main/VERIFICATION.md)
- Public-file run: [`docs/PUBLIC-SAMPLES.md`](https://github.com/tjromack/x12-validator/blob/main/docs/PUBLIC-SAMPLES.md)
- Downstream: the [Payment-Integrity Claims Reviewer](/work/payment-integrity-reviewer/) works on claims once they have landed as rows. This build checks the file they arrive in.
- Decisions log: [`DECISIONS.md`](https://github.com/tjromack/x12-validator/blob/main/DECISIONS.md)
