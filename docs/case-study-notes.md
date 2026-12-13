# Case-study notes (raw material for the /work write-up)

Facts from the build, each with where to check it. The write-up itself lives on the site.
Anything not in this file needs a source before it goes in the write-up (CLAUDE.md: no invented
metrics).

## The shape of the build

| Phase | Commit | What landed |
|---|---|---|
| Kickoff | `0c44a56` | Operating contract, pins, TODO |
| 0 + 1 | `952ca60` | Package spine, parsing contract, tokenizer |
| 2 | `816c3c3` | Envelope pass, `validate()` entry point |
| 3 | `84776bf` | Dictionary format, generated 837P dictionary, segment-shape checks |
| 4 | `11534c2` | Loop walker, HL pointer checks, loop context on findings |
| 6 | `517a6e2` | Fixture suite, leak guard, generated verification report |
| 7 | `8411f53` | README, clean-clone CI, card |
| 7 fix | `fe4cf58` | Provenance hash pinned to the LF bytes (first CI run failed on Linux) |
| Release | v0.1.0 | License, error analysis, screenshot, self-score, case-study draft |

Design came before rule logic: the finding model and position contract
(`docs/design/01-parsing-contract.md`) were agreed before any check existed. Every later
check, and every fixture assertion, depends on those positions.

## What broke, and what caught it

1. **Writing dictionary values from memory would have shipped wrong rules.** The design doc's
   example had base `CLM` mandating elements 1, 2 and 5. The cited source (Stedi's 005010
   reference) mandates only `CLM01`, and `N4` mandates nothing. *Caught by:* sourcing every value
   instead of typing it. *Check:* DECISIONS.md, "Base segment shapes sourced from Stedi"; design 02
   §3 note.
2. **The first loop walker turned one error into dozens.** A single misplaced segment produced a
   long cascade of findings. The cause: valid-but-misplaced qualifiers (`NM1*85` before its `HL`)
   were reported as bad qualifiers, and recovery re-entered the wrong loop. Fixed by narrowing
   `ele.bad_qualifier` to "identifies nothing in the dictionary", and by "orphan" frames that
   absorb a misplaced loop's body. *Caught by:* measuring findings-per-mutation during
   development. That script was not kept, so quote no numbers from it. *Check:* DECISIONS.md, "Loop
   walker: placement rules and error recovery"; design 02 §5a.
3. **The first mutation sweep was trivially perfect.** Deleting or duplicating any segment
   changes the `SE01` segment count, so the envelope check caught every such mutant and the
   structural rules were never tested. Fixed by recomputing `SE01` for every mutant. After that,
   14 mutants survived, and each was reviewed and recorded as a valid file. *Check:*
   `tools/verify_report.py` (`_run_sweep`), VERIFICATION.md §2.
4. **Six fixtures proved more than they claimed.** Cases that inserted or removed a body segment
   also broke `SE01`, adding an incidental `env.se_count_mismatch` to their snapshot. *Caught
   by:* reviewing every snapshot, as the fixture policy requires. Fixed by re-enveloping body
   mutations. *Check:* DECISIONS.md, "Fixtures are generated from hand-written cases".
5. **The fixture generator rejected a case with a wrong oracle.** A hand-written SE01 case had the
   wrong segment count (22, which is SE's *index*, against the true count of 20), and another
   case's construction undid its own mutation. The generator refuses to write a case whose
   primary finding does not fire, so both failed loudly instead of becoming fixtures.
   *Check:* `tools/make_fixtures.py`, `expected_doc()`.
6. **Same-position loops needed a rule.** The guide lists sibling loops such as 2010BA/2010BB in
   order, but they are qualifier-split variants of one base position. Requiring that order would
   flag valid files. The decision makes them unordered, and the cost is stated: that swap is
   accepted. *Check:* design 02 §4.4; `clean/837p-unordered-siblings`.
7. **The first CI run failed on Linux on a hash computed on Windows.** The dictionary cites the
   sha256 of the pinned source snapshot it was built from. That hash had been taken from a CRLF
   working copy on Windows, and the committed blob is LF, so the provenance test failed on the
   Ubuntu runners and passed on Windows. Fixed by marking `tools/sources/**` as `-text` in
   `.gitattributes`, so the bytes are never converted, then rebuilding the dictionary from the LF
   snapshot. *Caught by:* the clean-clone matrix (Linux and Windows). *Check:* commit `fe4cf58`.
8. **Cascades, measured and now published.** The kept measurement (VERIFICATION.md §3) shows a
   median of 1 finding per edit and a maximum of 11, from deleting the `CLM` that opens 2300.
   This replaces item 2's unkept development numbers; quote §3, never item 2.

9. **The other parser's "valid" files are not valid.** imsweb/x12-parser's `x12_valid.txt` and
   `x12_no_errors.txt` (the latter asserted error-free by that project's tests) draw `SE01` and
   `HL` findings here. A plain recount confirms them: every file declares `SE*25` whatever its
   length, and HL IDs restart (`1, 2, 2`). imsweb doesn't reconcile counts or check HL numbering.
   *Check:* `docs/PUBLIC-SAMPLES.md` §1, the *Recount* column.

## Numbers you can quote (all from VERIFICATION.md; regenerate before quoting)

- 40/40 malformed fixtures killed at the exact position; 40/40 finding codes covered.
- 0 findings on 3 clean baselines.
- 185/185 non-equivalent segment mutants detected, out of 199 generated; 14 reviewed as
  equivalent.
- Public test files (`docs/PUBLIC-SAMPLES.md`): 23 files from imsweb/x12-parser; 25/26 of the
  errors that project's tests name are reported here, in the loop they name; the miss is `CLM05`
  (a guide-level requirement, out of scope).
- Error analysis (§3): 116/185 detected mutants produce exactly one finding; median 1, max 11;
  181/185 have a finding at the edited segment, the other 4 one segment away.
- Test suite: run `pytest` for the current count; don't hard-code it in the write-up.

## Honest limits to state in the write-up

- No real-world file has been run; all data is synthetic and built in the repo.
- 837P only; 835 is not supported yet.
- The dictionary is `draft-unverified` until it is reviewed against the implementation guide.
- Situational ("required when …") rules and guide-added element requirements are out of scope.

## Resolved, and what is still open

- The dictionary ships `draft-unverified` in v0.1.0 (DECISIONS.md, 2026-12-13). It leaves draft
  only after review against the guide or a CMS/MAC companion guide.
- The case study is drafted in `docs/CASE-STUDY.md`. Placing it on the site follows
  `docs/SITE-HANDOFF.md`.
- The case study is on the site at https://tjromack.com/work/x12-validator/ (site commit
  `c61dd62`), and the card links it.
