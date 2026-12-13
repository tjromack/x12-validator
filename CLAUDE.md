# CLAUDE.md — Operating Contract

Working agreement for building **x12-validator** (playbook build **P1**). Read before each session
and hold to it. This is a portfolio build: it enters the site only when it clears the §01 gate at
**14+** (see *Definition of done* below).

## Purpose

A CLI, plus a thin web view, that parses an **837 professional** claim file or an **835 remittance**
and validates its **loop and segment structure**, emitting a **field-level error report with
segment and element positions**. Scope is **structural validation** of the interchange format —
not adjudication, not pricing, not implementation-guide conformance.

> One line (the `demonstrates` card line): *Parsing and validating a rigid industry interchange
> format against its structural rules.*

## Pins (decided before the build; do not relitigate without recording a decision)

1. **Synthetic and public samples only.** No real claim, member, provider, or payer data — ever.
   Enforced by a test that **fails if any fixture contains anything resembling a real identifier**
   (NPI/TIN/SSN-shaped values outside reserved/synthetic ranges). The README says so prominently.
2. **The validation core does no I/O.** Parsing + validation is a pure function: bytes/str in →
   structured error report out. File reading, CLI, and the web view are thin shells around it.
3. **Errors always report position.** Every finding carries segment ID, segment index (1-based in
   the interchange), element (and sub-element) position, and loop context. A finding without a
   position is a bug.
4. **Scope is structural, not semantic.** Envelope integrity, segment/loop ordering and hierarchy,
   required-segment presence, element/qualifier structural rules, and control/count reconciliation.
   **Not** code-set membership, benefit logic, or payment math.
5. **Verification targets the checker.** A fixture suite of deliberately malformed files, each
   asserting the *specific* error it should raise *and the position* it reports. A clean baseline
   file raises zero findings. (See TODO: this is part of the build, not the write-up.)

## Stack

- **Python 3.11+.** Validation **core is standard-library only** (no third-party deps in the core),
  so it runs cold from a clean clone with `python -m x12validator <file>`.
- **CLI:** `argparse`, exits non-zero on findings, supports a machine-readable (JSON) and a
  human-readable report.
- **Tests:** `pytest` over a fixtures tree (clean baselines + malformed cases).
- **Thin web view:** *deferred to v1.1 (DECISIONS.md, 2026-12-12)* — intended as a minimal FastAPI upload-and-report page
  (matches the suite's FastAPI pattern) or a static viewer. Not in v1 scope; confirm at design.

> The only genuinely open stack decision is the web-view layer. The core + CLI are Python/stdlib.

## Hard rules (carried from the playbook §10)

- **No invented metrics, technologies, or titles.** Every number in the write-up must be
  reproducible on request, without warning.
- **No client data, no client names, no identifying detail.** Public and synthetic only, cited.
- **State what it does not let you claim** (see README). That section is why the rest is believed.
- **Unknowns stay as visible `[TKTK]`** placeholders, never guesses that harden into claims.

## Commands (target shape; wire up during the build)

```
python -m x12validator path/to/file.837        # human report, exit 1 on findings
python -m x12validator --json path/to/file.835 # machine-readable findings
pytest                                          # the fixture + mutation suite
pytest -q -k leak                               # the "no real identifiers" guard
```

## Definition of done (§01 gate at 14+, and the six artifacts of §09)

A build is **not done** until all of these exist — the verification evidence is part of the build,
not the write-up:

1. README a stranger can follow in 5 minutes, incl. *what it does not do*.
2. Tests that target the failure mode the project is about (malformed interchanges).
3. Published verification: named checks, actual numbers (the fixture kill rate), honest limits.
4. A try-it path: a cold-run command that works from a fresh clone.
5. A case study (lives on the site, written within two weeks of ship).
6. The card: `demonstrates` line, verification pill(s), a working try-it command, write-up link.

## Do not

- Do not add third-party dependencies to the **core**. Flag any dep as a decision first.
- Do not let any fixture contain a real-looking identifier; the leak test must stay green.
- Do not expand scope into adjudication, pricing, or full IG conformance.
- Do not ship a check without a fixture that proves it fires — and a clean file that proves it
  doesn't.
