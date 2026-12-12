# Prompt seed — starting the x12-validator build

Paste this to open the design conversation. The decisions are already made (see `CLAUDE.md`), so the
conversation is about **design, not scope**.

---

> I'm building **x12-validator**, a structural validator for healthcare X12 interchange files (837
> professional claims and 835 remittances). It's a Python package with a stdlib-only, **I/O-free
> validation core**, an `argparse` CLI (human + `--json` reports, non-zero exit on findings), and a
> deferred thin web view. It parses an interchange into positioned segments and reports **structural**
> errors only — envelope integrity and control/count reconciliation (ISA/IEA, GS/GE, ST/SE), required
> and recognized segments, element-count and structural-qualifier rules, and loop/HL hierarchy
> ordering — with **every finding pinned to its segment and element position**. It does **not** do
> adjudication, pricing, code-set/benefit validation, or implementation-guide conformance.
>
> The verification is the point: a fixture suite of deliberately malformed files (missing terminator,
> out-of-order loop, bad qualifier, truncated transaction, SE count mismatch, ISA/IEA control
> mismatch, unknown segment, element-count violation), each asserting the specific error **and the
> position** it reports; a clean baseline that raises zero findings; and a test that fails if any
> fixture contains a real-looking identifier. All sample data is synthetic or public, cited.
>
> **Help me design the parsing contract first** — the tokenizer output and the finding model
> (segment id, 1-based segment index, element/sub-element position, loop context, code, message) —
> before any rule logic, since every downstream check depends on positions being right. Then let's
> design the 837P segment/loop dictionary as versioned data, not code.

---

## Why this order
The finding model and tokenizer positions are the contract every rule and every fixture assertion
depends on. Get them wrong and the whole suite's positions drift. Design them first; the segment
dictionaries and loop rules are data on top.
