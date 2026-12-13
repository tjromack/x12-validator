# Design 02 — The 837P segment/loop dictionary as versioned data

Status: **draft for review** · Scope: the data format that Phase 3 (segment/element rules) and
Phase 4 (loop/HL walker) read. The rule engine is generic. Everything specific to 837P lives in a
data file.

---

## 1. Why data, and what kind

- **Data, not code:** adding 835 should mean adding a file plus fixtures, with no rule changes.
  A reviewer can diff a dictionary change line by line, and it carries its own version.
- **JSON, read with the stdlib `json` module.** TOML (`tomllib`) reads better, but a recursive
  loop tree does not fit TOML's array-of-tables well. JSON also loads unchanged in the future web
  view. Comments are not possible in JSON, so every node has an optional `"note"` string.
- **No JSON-Schema dependency.** The dictionary is checked by its **own stdlib test**
  (`tests/test_dictionary_integrity.py`, §5). The dictionary is part of the checker, so it gets
  tested like the checker.

## 2. Identity and versioning

File: `x12validator/dictionaries/837p-005010X222A1.json`

```json
{
  "format": 1,
  "id": "837p-005010X222A1",
  "version": "0.1.0",
  "status": "draft-unverified",
  "transaction_set": "837",
  "x12_release": "005010",
  "guide_ref": "005010X222A1",
  "match": { "ST01": "837", "ST03": "005010X222A1", "GS08": "005010X222A1" },
  "provenance": {
    "sources": ["[TKTK] cited public source(s) for loop/segment skeleton"],
    "scope_note": "Structural skeleton only: loop IDs, segment order, usage, repeats, structural qualifiers. Not a transcription of the implementation guide and not a conformance claim."
  },
  "segments": { "...": "§3" },
  "loops":    { "...": "§4" },
  "hierarchy": { "...": "§4.3" },
  "transaction": { "...": "§4.1" }
}
```

There are three version numbers, and each answers a different question:

| Field | Meaning | Bumped when |
|---|---|---|
| `format` | Shape of the file, which the engine must understand | The engine's loader changes; the engine rejects formats it does not know |
| `version` | Content semver | Patch = fix wrong data; minor = add coverage; major = a change that alters findings on existing fixtures |
| `x12_release` / `guide_ref` | Which standard it describes | Never. A new guide is a new file |

`status` is a **`[TKTK]` written as data.** While it is `draft-unverified`, the README and report
must say so. A release check (`pytest -k release`) **fails** if any shipped dictionary is still
draft. That stops an unverified skeleton from passing as a checked one.

**Selection:** `match` is compared against the envelope. If no dictionary matches, the result is
`env.unsupported_transaction`, anchored AT the `ST`. Envelope and count checks **still run**, and
dictionary rules are skipped for that set.

## 3. `segments` — base segment shape (context-free)

These rules come from the base X12 segment definition. They apply wherever the segment appears.

```json
"segments": {
  "HL":  { "max_elements": 4,  "mandatory": [1, 3], "composites": [] },
  "NM1": { "max_elements": 12, "mandatory": [1, 2], "composites": [] },
  "CLM": { "max_elements": 20, "mandatory": [1, 2, 5], "composites": [5, 11] }
}
```

- `max_elements` drives `ele.too_many_elements`.
- `mandatory` (base-standard `M`) drives `ele.missing_mandatory`.
- `composites` lists the positions where the component separator is allowed. Seeing it anywhere
  else gives `ele.unexpected_component`.
- `repeatable` (optional, list of positions) works the same way for the repetition separator.
- The set of keys *is* the list of recognized segment IDs for this transaction. Anything else is
  `seg.unknown_id`.

> ⚠ The numbers above show the shape. They have **not yet been checked against a source**. Each
> one is filled in from the cited source while the dictionary is written. None of them comes
> from memory.

## 4. `loops` — a flat map of loop definitions, plus a tree of references

In 837P the same loop appears in **more than one place**: loop `2300` (claim) hangs under
`2000B` when the subscriber is the patient, and under `2000C` when they are not. Loops are
therefore defined **once, in a flat map**, and placed by **reference**.

```json
"loops": {
  "2000A": {
    "name": "Billing provider hierarchical level",
    "trigger": { "segment": "HL", "values": [ { "element": 3, "in": ["20"] } ] },
    "body": [
      { "segment": "HL",  "usage": "R", "max_use": 1,
        "values": [ { "element": 3, "in": ["20"] } ] },
      { "segment": "PRV", "usage": "S", "max_use": 1 },
      { "segment": "CUR", "usage": "S", "max_use": 1 },
      { "loop": "2010AA", "usage": "R", "repeat": 1 },
      { "loop": "2010AB", "usage": "S", "repeat": 1 },
      { "loop": "2010AC", "usage": "S", "repeat": 1 }
    ]
  },
  "2010AA": {
    "name": "Billing provider name",
    "trigger": { "segment": "NM1", "values": [ { "element": 1, "in": ["85"] } ] },
    "body": [
      { "segment": "NM1", "usage": "R", "max_use": 1,
        "values": [ { "element": 1, "in": ["85"] }, { "element": 8, "in": ["XX"] } ] },
      { "segment": "N3",  "usage": "R", "max_use": 1 },
      { "segment": "N4",  "usage": "R", "max_use": 1 },
      { "segment": "REF", "usage": "R", "max_use": 1,
        "values": [ { "element": 1, "in": ["EI", "SY"] } ] },
      { "segment": "PER", "usage": "S", "max_use": 2 }
    ]
  }
}
```

The rules for this format:

- **`body` is one ordered list that mixes segments and loop references.** It does not split
  "segments first, then children". The order of the list *is* the required order, and it can
  hold any interleaving the standard uses.
- `usage`: `R` (required) or `S` (situational: allowed, not required). Only "required/allowed"
  is checked. *Situational conditions* ("required when …") are semantic and are **left out**.
- `max_use` / `repeat`: an integer, or `null` for unbounded.
- **`values` is the structural qualifier check, and it is the only value-level rule allowed.** It
  is limited to qualifier elements that **identify the loop or segment occurrence** (`NM101`,
  `HL03`, `REF01`, and the like), which the walker needs to place segments at all. It must never
  list code sets such as diagnosis, procedure, place-of-service or claim-status codes
  (pin 4: no code-set membership). A test enforces this (§5).
- `trigger` names the segment and qualifier that **open** an occurrence of the loop. It must equal
  the first entry in `body` (also tested). The walker uses triggers to decide whether a segment
  continues the current loop, opens a child, or closes up to an ancestor.

### 4.1 `transaction` — the root

```json
"transaction": {
  "body": [
    { "segment": "ST",  "usage": "R", "max_use": 1,
      "values": [ { "element": 1, "in": ["837"] } ] },
    { "segment": "BHT", "usage": "R", "max_use": 1 },
    { "loop": "1000A", "usage": "R", "repeat": 1 },
    { "loop": "1000B", "usage": "R", "repeat": 1 },
    { "loop": "2000A", "usage": "R", "repeat": null },
    { "segment": "SE",  "usage": "R", "max_use": 1 }
  ]
}
```

### 4.2 The 837P loop skeleton to fill in

The list below is the planned outline, written from working knowledge of 005010X222A1. **Every
entry must be checked against the cited source before `status` leaves draft.**

```
ST  BHT
1000A  Submitter name            NM1*41  (PER)
1000B  Receiver name             NM1*40
2000A  Billing provider HL       HL03=20
  2010AA  Billing provider       NM1*85
  2010AB  Pay-to address         NM1*87
  2010AC  Pay-to plan            NM1*PE
  2000B  Subscriber HL           HL03=22   (SBR)
    2010BA  Subscriber           NM1*IL
    2010BB  Payer                NM1*PR
    2300   Claim                 CLM       (when subscriber is the patient)
    2000C  Patient HL            HL03=23   (PAT)
      2010CA  Patient            NM1*QC
      2300   Claim               CLM       (same definition, by reference)
2300 body: CLM … HI …
  2310A–F  Claim providers/locations   NM1*DN|P3, 82, 77, DQ, PW, 45
  2320     Other subscriber            SBR
    2330A–G  Other-payer names         NM1*IL, PR, DN|P3, 82, 77, DQ, 85
  2400     Service line                LX  (SV1 …)
    2410     Drug identification       LIN
    2420A–H  Line providers/locations
    2430     Line adjudication         SVD
    2440     Form identification       LQ
SE
```

### 4.3 `hierarchy` — the HL rules

In the file, HL loops sit one after another. Nesting is **logical**, through `HL02`, not through
where the segments sit. The tree in §4.2 describes nesting, and this block describes how the
`HL` pointers have to agree with it:

```json
"hierarchy": {
  "id_element": 1, "parent_element": 2, "level_element": 3, "child_code_element": 4,
  "levels": {
    "20": { "loop": "2000A", "parents": [] },
    "22": { "loop": "2000B", "parents": ["20"] },
    "23": { "loop": "2000C", "parents": ["22"] }
  },
  "ids": "sequential-from-1",
  "child_code": { "has_children": "1", "no_children": "0" }
}
```

The structural checks that follow from it: `HL01` counts up 1, 2, 3, … (`hl.non_sequential_id`).
`HL02` refers to an `HL01` seen earlier (`hl.unknown_parent`). The parent's level is one this level
allows (`hl.invalid_parent_level`). `HL04` matches whether a child HL actually follows
(`hl.child_code_mismatch`).

## 5. Integrity tests on the dictionary itself (stdlib only)

These run in plain `pytest` before any validation test:

1. **Shape:** required keys, known `format`, valid `usage` values, integer or `null` repeats,
   element positions ≥ 1 and ≤ that segment's `max_elements`.
2. **Closed references:** every `segment` used in a `body` exists in `segments`, every `loop`
   reference exists in `loops`, and no loop is defined but never used.
3. **Trigger = first body entry** for every loop.
4. **Siblings can be told apart:** among the loops that could come next at any point in a `body`,
   no two have the same trigger (same segment and overlapping `values`). Otherwise the walker
   would have to guess. Checking this in the data is what lets the walker stay deterministic and
   not need backtracking.
5. **Value constraints stay structural:** `values` may only sit on positions listed in an
   explicit allow-list of qualifier positions (`NM101`, `HL03`, `REF01`, `PER01`, `DTP01`/`DTP02`,
   `SBR01`, …). Adding a position means editing that list, which makes scope creep show up in
   review.
6. **Hierarchy agrees with the tree:** each `levels[x].loop` is HL-triggered with
   `HL03 ∈ {x}`, and each declared parent level belongs to a loop that is an ancestor in the tree.
7. **Release check** (`-k release`): `status != "draft-unverified"` and `provenance.sources` has
   no `[TKTK]` left in it.

## 6. Loading without breaking the "no I/O in the core" rule

`validate(data, dictionaries)` takes an already-parsed `DictionarySet`. The core never opens a
file. A small shell module, `x12validator/dictionaries/__init__.py: load_default()`, reads the
packaged JSON with `importlib.resources` and hands it in. The CLI and the web view call
`load_default()`, and tests can build small inline dictionaries. Loading also computes a
**sha256 of the canonical JSON**, which goes into every `Report.dictionary` (design 01 §5).

## 7. Open questions

- **Source and licensing**: policy agreed 2026-12-12 (DECISIONS.md). Still [TKTK]: the
  specific citations. The full 005010X222A1 guide is copyrighted (X12). The
  dictionary must hold only the structural skeleton (IDs, order, usage, repeats, identifying
  qualifiers), each piece cited to a **public** source, such as published payer or CMS companion
  guides or public X12 example material. Exactly which sources are acceptable is the decision
  that blocks this file leaving draft.
- [TKTK] Should `max_use` violations on situational segments be errors or warnings? This doc
  assumes errors.
