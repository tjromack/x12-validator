# Self-score against the §01 rubric

Scored on 2026-12-13 for v0.1.0 against the playbook's eight gates. Each gate scores 0, 1 or 2.
A new build needs 14 or more, with no zero on gates 1, 2, 4 or 6, and gate 7 is held hardest.
Every piece of evidence is a file in this repo or a command that regenerates one. The scoring is
strict: where a gate's score holds only under a condition, the condition is named.

**Total: 15 / 16.** The one condition, a public repository for gate 6, was met on 2026-12-13 (end of this page).

| # | Gate | Score | Evidence |
|---|---|:-:|---|
| 1 | Clean-clone run | 2 | One command, nothing to install: `python -m x12validator samples/837p-full.x12` (README *Quickstart*). On every push, `.github/workflows/clean-clone.yml` runs it from a fresh checkout on Ubuntu and Windows × Python 3.11 and 3.13. The same job checks that a malformed file exits 1 with its position, runs the suite, and runs the installed entry point from outside the repo. |
| 2 | README a stranger can use | 2 | `README.md` covers what it does, who it's for, what it does not do and does not let you claim, and the quickstart. It shows generated sample output, and `docs/img/report.svg` is drawn from the CLI's real output and tested to be current. |
| 3 | Tests that matter | 2 | The tests target the failure mode the project is about: malformed interchanges. There are 40 malformed fixtures, one per finding code, and each asserts its code and exact position. 3 clean baselines must raise zero findings. A 199-mutant segment sweep, a seeded walker fuzz and the leak guard (`pytest -k leak`) complete the suite. 313 tests pass (`pytest`). |
| 4 | Verification evidence | 2 | `VERIFICATION.md` is generated and tested to be current. It reports 40/40 fixtures killed at the exact position, 0 findings on clean files, and 185/185 non-equivalent mutants detected, with all 14 survivors listed with reasons. §3 is the error analysis: how many findings one edit produces (median 1, maximum 11), the 7 cascades of 5 or more findings and why they happen, and the 4 edits whose nearest finding lands one segment away. |
| 5 | Stated limits | 2 | README, *What it does not do, and does not let you claim*. It lists: not adjudication, pricing or code-set validation; not implementation-guide conformance or certification; dictionary `draft-unverified`; 837P only; one interchange per file; no real-world file run; nothing about any payer's companion guide. VERIFICATION.md §4 repeats them for the numbers. |
| 6 | A path to try it | 2* | The card carries one line that runs cold from a fresh clone with no key, account or Docker: `git clone https://github.com/tjromack/x12-validator.git && cd x12-validator && python -m x12validator samples/837p-full.x12`. CI runs exactly this from fresh checkouts. *The score holds only while the repository is public, because a private repo makes the clone fail for anyone else. |
| 7 | Real input | 1 | The data is synthetic and cited (`tools/make_fixtures.py`, sources in `tools/README.md`), and no client data is used (leak guard). The messy inputs are *constructed*: 40 hand-written malformed cases and 199 generated mutants. The clean baselines are tidy by design, and no public sample file from outside this repo has been run. That reads as "real but clean" more than "messy enough that handling it is the work", so 1 and not 2. |
| 8 | Demonstrates line | 2 | "Parsing and validating a rigid industry interchange format against its structural rules." (88 characters, inside 20–120.) It names the transferable *how*: validation against a formal structure. |

## Where a stricter reviewer could take points

- **Gate 7** is the weakest gate and the one held hardest. The path to 2 is to run public 837P
  sample files from a cited outside source, pinned by hash and passed through the leak guard, and
  publish what the validator reports on them. That would also retire the "no real-world file has
  been run" limit. It is in TODO.md, *Later*.
- **Gate 4.** The survivor reasons and the cascade explanation are the build's own judgment,
  written down and checkable but not independently confirmed. The dictionary they rest on is
  `draft-unverified`.
- **Gate 3.** The fixtures were written alongside the checker, so they are a regression floor,
  not an independent test set. VERIFICATION.md says so.

## Publication checks (done 2026-12-13)

1. The repository is public. An anonymous clone (`git -c credential.helper= clone
   https://github.com/tjromack/x12-validator.git`, no credentials) succeeded. The try-it command
   exited 0 on the clean sample, and the out-of-order fixture exited 1 with `loop.out_of_order` at
   seg 21.
2. The `clean-clone` badge and the v0.1.0 release page return 200 to a logged-out request.
