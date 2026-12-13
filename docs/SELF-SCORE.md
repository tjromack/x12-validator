# Self-score against the §01 rubric

Scored on 2026-12-13 for v0.1.0, and re-scored the same day after the public-file run (gate 7), against the playbook's eight gates. Each gate scores 0, 1 or 2.
A new build needs 14 or more, with no zero on gates 1, 2, 4 or 6, and gate 7 is held hardest.
Every piece of evidence is a file in this repo or a command that regenerates one. The scoring is
strict: where a gate's score holds only under a condition, the condition is named.

**Total: 16 / 16.** It was 15 at v0.1.0, with gate 7 at 1. The public-file run raised gate 7 to 2. The one condition, a public repository for gate 6, was met on 2026-12-13 (end of this page).

| # | Gate | Score | Evidence |
|---|---|:-:|---|
| 1 | Clean-clone run | 2 | One command, nothing to install: `python -m x12validator samples/837p-full.x12` (README *Quickstart*). On every push, `.github/workflows/clean-clone.yml` runs it from a fresh checkout on Ubuntu and Windows × Python 3.11 and 3.13. The same job checks that a malformed file exits 1 with its position, runs the suite, and runs the installed entry point from outside the repo. |
| 2 | README a stranger can use | 2 | `README.md` covers what it does, who it's for, what it does not do and does not let you claim, and the quickstart. It shows generated sample output, and `docs/img/report.svg` is drawn from the CLI's real output and tested to be current. |
| 3 | Tests that matter | 2 | The tests target the failure mode the project is about: malformed interchanges. There are 40 malformed fixtures, one per finding code, and each asserts its code and exact position. 3 clean baselines must raise zero findings. A 199-mutant segment sweep, a seeded walker fuzz and the leak guard (`pytest -k leak`) complete the suite. 313 tests pass (`pytest`). |
| 4 | Verification evidence | 2 | `VERIFICATION.md` is generated and tested to be current. It reports 40/40 fixtures killed at the exact position, 0 findings on clean files, and 185/185 non-equivalent mutants detected, with all 14 survivors listed with reasons. §3 is the error analysis: how many findings one edit produces (median 1, maximum 11), the 7 cascades of 5 or more findings and why they happen, and the 4 edits whose nearest finding lands one segment away. |
| 5 | Stated limits | 2 | README, *What it does not do, and does not let you claim*. It lists: not adjudication, pricing or code-set validation; not implementation-guide conformance or certification; dictionary `draft-unverified`; 837P only; one interchange per file; no real-world file run; nothing about any payer's companion guide. VERIFICATION.md §4 repeats them for the numbers. |
| 6 | A path to try it | 2* | The card carries one line that runs cold from a fresh clone with no key, account or Docker: `git clone https://github.com/tjromack/x12-validator.git && cd x12-validator && python -m x12validator samples/837p-full.x12`. CI runs exactly this from fresh checkouts. *The score holds only while the repository is public, because a private repo makes the clone fail for anyone else. |
| 7 | Real input | 2 | 23 public 837P test files from another project (imsweb/x12-parser, BSD-3-Clause), cited and pinned by commit and sha256 (`tools/public-samples.json`), run after v0.1.0 (`docs/PUBLIC-SAMPLES.md`). They are messy enough that handling them is the work: alternative delimiters, a file of 312 interchanges, a transaction of 11,486 segments, a broken `ISA`, `SE01` counts that never match, and HL numbers that restart. That project's own test assertions are the oracle, and 25 of the 26 errors they name are reported, in the loop they name. No client data: the files are fetched, never committed, because they hold identifier-shaped values. |
| 8 | Demonstrates line | 2 | "Parsing and validating a rigid industry interchange format against its structural rules." (88 characters, inside 20–120.) It names the transferable *how*: validation against a formal structure. |

## Where a stricter reviewer could take points

- **Gate 7** is held hardest. The public files are another parser's *test* files, not files a
  real submitter sent, and the oracle names a loop but no position. A reviewer who reads "real
  input" as field data would score it 1.
- **Gate 7, size.** Of the 312 interchanges in one file, only the first is validated (the
  one-interchange limit). The run says so per file.
- **Gate 4.** The survivor reasons and the cascade explanation are the build's own judgment,
  written down and checkable but not independently confirmed. The dictionary they rest on is
  `draft-unverified`.
- **Gate 3.** The fixtures were written alongside the checker, so they are a regression floor,
  not an independent test set. The independent check is the public-file oracle above, which covers
  26 named errors.

## Publication checks (done 2026-12-13)

1. The repository is public. An anonymous clone (`git -c credential.helper= clone
   https://github.com/tjromack/x12-validator.git`, no credentials) succeeded. The try-it command
   exited 0 on the clean sample, and the out-of-order fixture exited 1 with `loop.out_of_order` at
   seg 21.
2. The `clean-clone` badge and the v0.1.0 release page return 200 to a logged-out request.
