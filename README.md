# x12-validator

**Parse an X12 837 (professional claim) or 835 (remittance) file and get a field-level report of
every structural error — each one pinned to its segment and element position.**

> ⚠️ **Synthetic and public sample files only.** This repository contains and is tested against
> **no real claim, member, provider, or payer data**. A test fails the build if any fixture
> contains anything resembling a real identifier. Do not point it at a live claims file.

---

## What it does

- Reads an **837P** (professional claim) or **835** (healthcare claim payment/remittance) X12
  interchange.
- Validates the **structure**, not the meaning:
  - **Envelope integrity** — `ISA`/`IEA`, `GS`/`GE`, `ST`/`SE` nesting; control numbers match;
    segment counts reconcile.
  - **Segment rules** — required segments present, recognized segment IDs, element counts within
    bounds, structurally invalid qualifiers.
  - **Loop structure** — segment/loop ordering and hierarchy (e.g. `HL` hierarchy in 837).
  - **Delimiters & termination** — declared in `ISA`, applied consistently; missing terminators
    and truncated transactions caught.
- Emits a **field-level error report** — every finding carries the segment ID, 1-based segment
  position in the interchange, element (and sub-element) position, loop context, and a plain
  description.

## Who it's for

Anyone who needs to know *why* an 837/835 file won't load before it reaches an adjudication or
remittance pipeline — integration engineers, EDI analysts, and QA on a claims intake.

## What it does **not** do / does **not** let you claim

- **Not** adjudication, pricing, or payment math.
- **Not** code-set / benefit / medical-necessity validation (structural only).
- **Not** full X12N implementation-guide conformance, and **not** any form of certification.
- Says nothing about any real payer's layout or logic.

## Quickstart

```bash
git clone https://github.com/tjromack/x12-validator.git
cd x12-validator
python -m x12validator samples/clean.837        # [TKTK — wire up during build]
```

- Exit code `0` = structurally valid; non-zero = findings reported.
- `--json` emits machine-readable findings for a pipeline gate.

*(Exact commands and a sample report are filled in once the core lands; see TODO.md.)*

## How it's verified

A wrong validator is worse than none, so the tests target the **validator**:

- **A fixture suite of deliberately malformed files** — missing segment terminator, out-of-order
  loop, bad qualifier, truncated transaction, `SE` segment-count mismatch, `ISA`/`IEA` control
  mismatch, unknown segment ID, element-count violation — each asserting the **specific error** it
  should raise **and the position** it reports.
- **A clean baseline** 837 and 835 that raise **zero** findings.
- **A no-real-identifiers guard** that fails if any fixture looks like real data.
- Published **kill rate** across the malformed suite. *(Numbers go here once run — real only.)*

## Limits

Structural validation of synthetic/public 837P and 835 files, at the scope stated above. The
sample files are synthetic or drawn from public X12 example material, cited in `samples/`.

---

*Part of a portfolio of shipped, inspectable, verified builds — see
[tjromack.com](https://tjromack.com). Sibling to the healthcare data-engineering work in
clear-pricer; X12 structural validation is the interchange-format counterpart to that pipeline's
FHIR path.*
