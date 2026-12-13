# Design 01 — Parsing contract: tokenizer output and finding model

Status: **agreed 2026-12-12**; tokenizer implemented against it · Scope: Phase 1 (tokenizer) and the Phase 5 finding model, designed
before any rule logic. Every rule, fixture assertion and report depends on what is written here.

---

## 1. Principles

1. **Positions are literal.** Positions describe the bytes as written. The tokenizer never fixes,
   splits, merges or guesses segments. When the input is wrong, the tokenizer reports it and keeps
   counting the same way. A "repaired" stream would make every later position wrong.
2. **`segment_index` agrees with how `SE01` counts.** A segment is "something that ends with the
   segment terminator and has a segment ID". Anything that does not fit (an empty segment, the
   whitespace between segments) gets **no index**. If noise took an index, every count check
   after it would be off by one.
3. **Positions come first; context is added later.** Each pass creates findings with a *position*
   only. One final pass adds envelope and loop context, looked up by `segment_index`. That is how
   tokenizer, envelope, segment and loop findings all get loop context the same way, with one
   source of truth.
4. **Tests assert on data, never on message text.** A finding carries `code` plus position plus
   `expected`/`actual`. `message` is rendered from those for people and can change without
   breaking a fixture.
5. **No I/O in the core.** `tokenize()` and `validate()` take `bytes | str` and return values. No
   file, environment, clock or package-resource access. Even the dictionary is passed in
   (see [02-dictionary-format.md](02-dictionary-format.md) §6).

## 2. Input and decoding

- Preferred input is `bytes`, decoded as **latin-1**. Latin-1 maps every byte to one character
  and never fails, so a **character offset equals a byte offset**. Non-ASCII bytes survive the
  decode and are then reported (`tok.invalid_character`) instead of crashing the decoder.
- `str` input is accepted. Offsets are then `str` indices.
- A leading UTF-8 BOM is skipped, and `tok.bom` (warning) is reported at segment 1.
- v1 handles **one interchange per input**. Anything after `IEA` is `env.content_after_iea`.

## 3. Delimiter discovery (from ISA)

`ISA` is fixed-width: 106 characters including its terminator. Its 16 elements have the widths
2,10,2,10,2,15,2,15,6,4,1,5,9,1,1,1.

| Delimiter | Source | 0-based char offset in ISA |
|---|---|---|
| element separator | char after `ISA` | 3 |
| repetition separator | `ISA11` (5010) | 82 |
| component (sub-element) separator | `ISA16` | 104 |
| segment terminator | char after `ISA16` | 105 |

How discovery works:
1. After an optional BOM the input must start with `ISA`. If it does not: one fatal
   `tok.no_isa` at segment 1, and no segments are returned.
2. **Fast path:** read the delimiters at the fixed offsets.
3. **Fallback**, used when the fixed-width reading gives delimiters that are inconsistent or
   alphanumeric: count 16 element separators, then take `ISA16` as the next character and the
   terminator as the one after it. The tokenizer reports nothing in this case. The envelope pass
   checks the ISA element widths from the tokenized segment (`env.isa_width`).
4. All four delimiters must be **distinct and not alphanumeric**. If not: fatal
   `tok.bad_delimiters` at `ISA`, with the element that declared the bad one (`ISA16` for the
   component separator, and so on).
5. If `ISA11` is not a valid repetition separator (pre-5010 files put `U` there), repetition
   splitting is turned off and the reason is kept in `Delimiters.repetition_source`.

## 4. Tokenizer output

```python
from dataclasses import dataclass
from enum import StrEnum

@dataclass(frozen=True, slots=True)
class Delimiters:
    element: str
    component: str
    repetition: str | None          # None when ISA11 is not a usable separator
    segment: str
    repetition_source: str          # "isa11" | "disabled:<reason>"

@dataclass(frozen=True, slots=True)
class Element:
    raw: str                        # exactly as written, separators inside it kept
    repetitions: tuple[tuple[str, ...], ...]   # [repetition][component], both 0-based internally
    offset: int                     # char offset where the element starts

@dataclass(frozen=True, slots=True)
class Segment:
    index: int                      # 1-based in the interchange; ISA == 1
    id: str                         # as written (may be malformed; rules judge it)
    elements: tuple[Element, ...]   # elements[0] is <ID>01, so position n is elements[n-1]
    offset: int                     # char offset of the first char of the ID
    end: int                        # offset just past the terminator (or EOF)
    terminated: bool                # False only for a final segment cut off at EOF
    trailing_separator: bool        # ends with an element separator before the terminator

    def element(self, n: int) -> Element | None: ...   # 1-based; None = absent (past the end)

@dataclass(frozen=True, slots=True)
class TokenizeResult:
    delimiters: Delimiters | None   # None only when tokenization was fatal
    segments: tuple[Segment, ...]
    findings: tuple["Finding", ...]

def tokenize(data: bytes | str) -> TokenizeResult: ...
```

Contract details. Each one gets a unit test before any rule exists:

- **Element numbering follows the X12 reference designator.** `NM103` is element 3. The segment
  ID is not an element. Component numbering is 1-based (`CLM05-1` is element 5, component 1).
  Repetition numbering is 1-based.
- **Absent and empty are different things.** In `NM1*85*2**` the elements `NM103` and `NM104` are
  *present and empty*, and `NM105` is *absent*. `element(n)` returns `None` only for absent.
  Element-count rules need this difference, and so does the trailing-separator rule.
- **ISA is never split into components or repetitions.** `ISA16` *is* the component separator, and
  `ISA11` *is* the repetition separator. Splitting ISA would split those elements on themselves.
- **Whitespace between segments:** CR and LF straight after a terminator are skipped and get no
  index (layouts with one segment per line are normal). CR or LF anywhere else is a finding
  (§4.1). If the declared terminator is itself `\n`, that rule still holds.
- **Empty segments** (`~~`) get no index. `tok.empty_segment` is anchored `BEFORE` the next real
  segment and carries the empty token's own offset.
- **Cut off at EOF:** the final token is still a segment with `terminated=False`, and
  `tok.unterminated_segment` is reported **at** it. Missing trailers (`SE`/`GE`/`IEA`) are left to
  the envelope pass.
- **Segment IDs are not checked here.** The tokenizer accepts any ID-shaped token
  (`[A-Z][A-Z0-9]{1,2}`) and flags others as `tok.malformed_segment_id`. Whether an ID is *recognized*
  is a dictionary question (`seg.unknown_id`).

### 4.1 Missing terminator mid-stream: what can and cannot be detected

`N4*CITY*ST*12345N3*ADDR~` has no lexical marker: `N3` is absorbed into `N4`'s third element.
When a file has one segment per line, though, the missing terminator leaves a **line break inside
an element**: `12345\nN3`. The rule:

> CR/LF inside an element, followed by an ID-shaped token and the element separator, gives
> `tok.missing_terminator_suspected`, **at** the merged segment, with `element` = the element that
> holds the line break and `offset` = the line break.

The tokenizer **does not split** the segment (principle 1). The `SE01` mismatch that follows is
true of the bytes and is reported as well. In files written on one line, a missing terminator can
be seen only through its structural fallout (unknown or missing segments, loop order). That is a
**stated limit** for the README, and no heuristic is added to hide it.

## 5. Finding model

```python
class Severity(StrEnum):
    ERROR = "error"        # structural violation; causes a non-zero exit
    WARNING = "warning"    # legal but suspicious (BOM, trailing separator); exit 0 unless --strict

class Anchor(StrEnum):
    AT = "at"              # the problem is this segment/element
    BEFORE = "before"      # something missing/invalid belongs immediately before this segment
    AFTER = "after"        # something missing belongs after this segment (EOF cases)

@dataclass(frozen=True, slots=True)
class Finding:
    code: str                       # stable, from the code registry (§6)
    severity: Severity
    # --- position: every field required except where noted ---
    segment_index: int              # 1-based in the interchange; always present
    segment_id: str                 # ID of the segment at segment_index, as written
    anchor: Anchor
    element: int | None = None      # 1-based; None = finding is about the whole segment
    component: int | None = None    # 1-based; only with element
    repetition: int | None = None   # 1-based; only with element, only if repetitions in use
    offset: int = 0                 # char offset of the most specific thing pinned
    # --- evidence (tests assert on these, not on message) ---
    expected: str | None = None
    actual: str | None = None
    # --- context: filled in by the final pass, never by the rule that found it ---
    group_control: str | None = None        # GS06 of the enclosing group
    transaction_control: str | None = None  # ST02 of the enclosing transaction set
    position_in_set: int | None = None      # 1-based with ST == 1; the number SE01 is checked against
    loop: str | None = None                 # innermost loop ID, e.g. "2010AA"
    loop_path: tuple[str, ...] = ()         # e.g. ("2000A", "2010AA"); envelope frames left out
    message: str = ""                       # rendered from the code template + evidence
```

### Invariants (checked by a model test and by an assertion in `validate()`)

- `1 <= segment_index <= len(segments)`. Every finding points at a segment that exists. A
  missing thing is anchored `BEFORE`/`AFTER` an existing one. **There is no "position unknown"**.
  If a rule cannot name a position, the rule has a bug (CLAUDE.md pin 3).
  **The one exception:** fatal tokenizer findings (`tok.no_isa`, `tok.bad_delimiters`) happen
  before any segment exists. They are pinned to segment 1, the would-be ISA (see DECISIONS.md).
- `component` set ⇒ `element` set. `repetition` set ⇒ `element` set.
- `segment_id == segments[segment_index - 1].id`. This is checked, so a rule cannot quote one
  segment and point at another.
- Findings are sorted deterministically by `(segment_index, anchor, element or 0,
  component or 0, code)`, so JSON output can be compared byte for byte across runs.

**Loop context** (`loop`, `loop_path`) is the loop path of the segment the finding points at,
as the walker placed it, joined by `segment_index` like the envelope context. For a
`BEFORE`-anchored missing entry, that is the loop of the anchoring segment. The missing entry and
its parent loop are in `expected` and in the message. Segments the walker cannot place keep the
path that was open when they appeared.

### Where each kind of finding is anchored

| Situation | Anchor |
|---|---|
| Bad element / qualifier | `AT` the segment, with `element`(`component`) |
| Unknown or out-of-place segment | `AT` the segment |
| Missing required segment or loop | `BEFORE` the first segment that comes where it should have been |
| Out-of-order segment or loop | `AT` the segment (the loop's trigger) that appears too late |
| Missing `SE`/`GE`/`IEA` at EOF | `AFTER` the last segment |
| Control number mismatch (`SE02` vs `ST02`) | `AT` the **trailer**, `element` = the trailer's element, `expected` = header value |
| Count mismatch (`SE01`) | `AT` `SE`, `element=1`, `expected` = actual count, `actual` = declared |

### Rendered reference

The human report writes positions as X12 reference designators: `seg 14 NM1 · NM103` or
`seg 31 CLM · CLM05-1`. The JSON report gives the fields one to one:

```json
{
  "code": "env.se_count_mismatch",
  "severity": "error",
  "segment_index": 42, "segment_id": "SE", "anchor": "at",
  "element": 1, "component": null, "repetition": null, "offset": 1873,
  "expected": "39", "actual": "38",
  "group_control": "1", "transaction_control": "0001", "position_in_set": 39,
  "loop": null, "loop_path": [],
  "message": "SE01 declares 38 segments; transaction set 0001 contains 39 (ST..SE inclusive)."
}
```

### Report envelope

```python
@dataclass(frozen=True, slots=True)
class Report:
    findings: tuple[Finding, ...]
    segment_count: int
    transactions: tuple[str, ...]           # e.g. ("837P:005010X222A1",)
    dictionary: str | None                  # e.g. "837p-005010X222A1@0.1.0+sha256:ab12…"
    ok: bool                                # no ERROR findings

def validate(data: bytes | str, dictionaries: "DictionarySet") -> Report: ...
```

Each report records **the dictionary ID, version and content hash** that produced it. That makes
every number in the write-up reproducible (hard rule: no metric without a way to reproduce it).

## 6. Code registry

Codes are dotted, lower-case and stable: `<pass>.<name>`. The registry is a module-level table
`code → (severity, message template)`. **Meta-test:** every code in the registry must be the
primary expectation of at least one malformed fixture, and no code may be emitted that is not in
the registry. That is how pin 5 ("no check without a fixture that proves it fires") becomes a
test instead of a promise. It also fixes the denominator of the kill rate.

| Pass | Codes (initial) |
|---|---|
| `tok` | `no_isa`, `bad_delimiters`, `unterminated_segment`, `empty_segment`, `missing_terminator_suspected`, `malformed_segment_id`, `invalid_character`, `bom` (W) |
| `env` | `isa_width`, `missing_iea`, `isa_iea_control_mismatch`, `iea_group_count`, `missing_ge`, `gs_ge_control_mismatch`, `ge_set_count`, `missing_se`, `st_se_control_mismatch`, `se_count_mismatch`, `unexpected_envelope_segment`, `segment_outside_transaction`, `content_after_iea`, `unsupported_transaction` |
| `seg` | `unknown_id`, `not_allowed_here`, `out_of_order`, `missing_required`, `max_use_exceeded` |
| `ele` | `too_many_elements`, `missing_mandatory`, `bad_qualifier`, `unexpected_component`, `unexpected_repetition`, `trailing_separator` (W) |
| `loop` | `out_of_order`, `missing_required`, `max_repeat_exceeded` |
| `hl` | `non_sequential_id`, `unknown_parent`, `invalid_parent_level`, `child_code_mismatch` |

### The eight named fixtures and their primary finding

| Fixture | Primary code | Position |
|---|---|---|
| missing terminator (one segment per line) | `tok.missing_terminator_suspected` | AT merged seg, element holding the line break |
| out-of-order loop | `loop.out_of_order` | AT first segment of the misplaced loop |
| bad qualifier | `ele.bad_qualifier` | AT seg, `element` = qualifier position |
| truncated transaction | `tok.unterminated_segment` + `env.missing_se` | AT last seg / AFTER last seg |
| SE count mismatch | `env.se_count_mismatch` | AT `SE`, element 1 |
| ISA/IEA control mismatch | `env.isa_iea_control_mismatch` | AT `IEA`, element 2 |
| unknown segment | `seg.unknown_id` | AT seg |
| element-count violation | `ele.too_many_elements` | AT seg, `element` = first element past the max |

Assertion policy (proposed): each fixture has an `expected.json`. The **primary** finding must
match exactly on code and position. The **full** list of findings is compared to a reviewed
snapshot, so a cascade that changes shows up in the diff. A fixture **kills** when its primary
finding fires at the exact position.

## 7. Open questions

Resolved 2026-12-12 (DECISIONS.md): one interchange per input; warnings exit 0 unless
`--strict`; fixture policy = exact primary finding plus a reviewed snapshot.
