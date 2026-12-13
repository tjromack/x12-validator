"""Run the validator over public 837P test files from another project (gate 7).

    python tools/public_samples.py --fetch   # download the pinned files into .cache/
    python tools/public_samples.py           # check docs/PUBLIC-SAMPLES.md and the README block
    python tools/public_samples.py --write   # regenerate them

The files are the 837P (005010X222A1) test resources of imsweb/x12-parser, a Java
X12 parser, pinned to one commit and verified byte for byte against the sha256s
in tools/public-samples.json. Their bytes are NEVER committed: they hold values
shaped like real identifiers (NPI, TIN, phone), which CLAUDE.md pin 1 keeps out
of this repository. What is committed is the manifest, and a report that carries
only finding codes, positions, segment IDs, loop names and counts, never an
element value. tests/test_leak.py scans that report.

That project's own tests assert specific errors for some of these files. Those
assertions are transcribed below (ORACLE, each linked to its line) and matched
against this validator's findings by a stated rule per kind of error. The
assertions were written by someone else, so they are an oracle independent of
this build. A miss needs a hand-written reason (MISS_REASONS), or the check fails.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from leakrules import leaks  # noqa: E402
from x12validator import tokenize, validate  # noqa: E402
from x12validator.dictionaries import load_default  # noqa: E402

MANIFEST = ROOT / "tools" / "public-samples.json"
OUT = ROOT / "docs" / "PUBLIC-SAMPLES.md"
README = ROOT / "README.md"

_M = json.loads(MANIFEST.read_text(encoding="utf-8"))
REPO, COMMIT, DIR = _M["repo"], _M["commit"], _M["path"]
FILES: dict[str, str] = _M["files"]  # name -> sha256
CACHE = ROOT / ".cache" / "public-samples" / COMMIT
RAW = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{DIR}"
TESTS = f"https://github.com/{REPO}/blob/{COMMIT}/src/test/java/com/imsweb/x12/reader/X12ReaderTest.java"


# --- the oracle ------------------------------------------------------------------

@dataclass(frozen=True)
class Assertion:
    file: str
    message: str  # imsweb's error text, verbatim
    line: int     # line of the assertion in X12ReaderTest.java at COMMIT
    kind: str     # selects the matching rule (RULES)
    seg: str | None = None   # segment ID the message names
    loop: str | None = None  # loop the message names
    element: int | None = None


UNPLACEABLE = ("seg.not_allowed_here", "ele.bad_qualifier", "tok.malformed_segment_id",
               "seg.unknown_id")

# How each kind of imsweb error corresponds to a finding. imsweb reports no
# positions, so the comparison is by kind of error, segment and loop.
RULES = {
    # "Unable to find a matching segment format in loop L": a segment that has no
    # place, inside L.
    "unplaceable": lambda a, f: f.code in UNPLACEABLE and a.loop in (f.loop_path or ()),
    # "X in loop L is required but not found": the missing segment, owned by L.
    # The finding sits at the segment that ends L, which may already belong to
    # the next loop, so L is read from the message (" of L "), not the position.
    "missing_segment": lambda a, f: (f.code == "seg.missing_required" and f.expected == a.seg
                                     and f" of {a.loop} " in f.message),
    # "L is required but not found in P iteration #n": the missing loop, reported
    # where the walker learns it is absent.
    "missing_loop": lambda a, f: f.code == "loop.missing_required" and f.expected == a.loop,
    # "X in loop L appears too many times"
    "segment_repeat": lambda a, f: (f.code == "seg.max_use_exceeded" and f.segment_id == a.seg
                                    and a.loop in (f.loop_path or ())),
    # "L appears too many times"
    "loop_repeat": lambda a, f: f.code == "loop.max_repeat_exceeded" and f.loop == a.loop,
    # "X in loop L is missing a required [composite] element at n"
    "missing_element": lambda a, f: (f.code == "ele.missing_mandatory" and f.segment_id == a.seg
                                     and f.element == a.element and a.loop in (f.loop_path or ())),
    # "Segment X in loop L is not in the correct position."
    "out_of_order": lambda a, f: (f.code == "seg.out_of_order" and f.segment_id == a.seg
                                  and a.loop in (f.loop_path or ())),
    # "Error getting separators": the ISA header itself is unusable.
    "header": lambda a, f: f.segment_index == 1 and f.code.startswith(("tok.", "env.isa")),
}

A = Assertion
ORACLE = [
    A("x12_bad_valid_code.txt", "Unable to find a matching segment format in loop 2000A", 165,
      "unplaceable", loop="2000A"),
    A("x12_segment_errors.txt", "N3 in loop 2010AA is required but not found", 179,
      "missing_segment", seg="N3", loop="2010AA"),
    A("x12_segment_errors.txt", "HI in loop 2300 is required but not found", 180,
      "missing_segment", seg="HI", loop="2300"),
    A("x12_segment_errors.txt", "REF in loop 2010AA appears too many times", 181,
      "segment_repeat", seg="REF", loop="2010AA"),
    A("x12_bad_segment_identifier.txt", "Unable to find a matching segment format in loop 2010AA",
      195, "unplaceable", loop="2010AA"),
    A("x12_bad_segment_identifier.txt", "Unable to find a matching segment format in loop 2000B",
      196, "unplaceable", loop="2000B"),
    A("x12_bad_segment_identifier.txt", "Unable to find a matching segment format in loop 1000A",
      197, "unplaceable", loop="1000A"),
    A("x12_bad_segment_identifier.txt", "N4 in loop 2010AA is required but not found", 198,
      "missing_segment", seg="N4", loop="2010AA"),
    A("x12_bad_segment_identifier.txt", "PER in loop 1000A is required but not found", 199,
      "missing_segment", seg="PER", loop="1000A"),
    A("x12_bad_segment_identifier.txt", "2010BA is required but not found in 2000B iteration #1",
      200, "missing_loop", loop="2010BA"),
    A("x12_missing_elements.txt", "NM1 in loop 1000B is missing a required element at 2", 213,
      "missing_element", seg="NM1", loop="1000B", element=2),
    A("x12_missing_elements.txt", "CLM in loop 2300 is missing a required composite element at 5",
      214, "missing_element", seg="CLM", loop="2300", element=5),
    A("x12_loop_errors1_exceeds_max_1_parent.txt", "2010AA appears too many times", 231,
      "loop_repeat", loop="2010AA"),
    A("x12_loop_errors2_exceeds_max_repeats_multiple_parents.txt", "2010AA appears too many times",
      231, "loop_repeat", loop="2010AA"),
    A("x12_loop_errors3_missing_loops.txt", "2010AA is required but not found in 2000A iteration #1",
      245, "missing_loop", loop="2010AA"),
    A("x12_missing_required_loop_in_one_repeat.txt",
      "2010BA is required but not found in 2000B iteration #1", 272, "missing_loop", loop="2010BA"),
    *[A("x12_missing_required_loops_mult_repeats.txt",
        "Unable to find a matching segment format in loop 2300", 328, "unplaceable", loop="2300")
      for _ in range(4)],
    A("x12_missing_required_loops_mult_repeats.txt",
      "2400 is required but not found in 2300 iteration #2", 326, "missing_loop", loop="2400"),
    A("x12_missing_required_loops_mult_repeats.txt",
      "2400 is required but not found in 2300 iteration #5", 327, "missing_loop", loop="2400"),
    A("x12_segments_out_of_order.txt", "Segment N4 in loop 2010AA is not in the correct position.",
      626, "out_of_order", seg="N4", loop="2010AA"),
    A("x12_segments_out_of_order.txt", "Segment N3 in loop 2010AB is not in the correct position.",
      627, "out_of_order", seg="N3", loop="2010AB"),
    A("x12_bad_first_line.txt", "Error getting separators", 637, "header"),
    A("x12_no_isa_line.txt", "Error getting separators", 647, "header"),
]

# Files imsweb's tests assert have no errors at all, with the assertion's line.
ASSERTED_CLEAN = {"x12_no_errors.txt": 258}

# Why an imsweb error has no matching finding. Hand-written; a miss without an
# entry fails tests/test_public_samples.py.
MISS_REASONS = {
    ("x12_missing_elements.txt", "CLM in loop 2300 is missing a required composite element at 5"):
        "Out of scope. The base X12 standard leaves CLM05 optional (the cited segment-shape "
        "source mandates only CLM01); the implementation guide makes it required. Guide-added "
        "element requirements are a stated limit (README, *What it does not do*).",
}


# --- fetching ----------------------------------------------------------------------

def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        p = CACHE / name
        if p.exists() and sha256(p.read_bytes()) == digest:
            continue
        with urllib.request.urlopen(f"{RAW}/{name}", timeout=60) as r:
            b = r.read()
        if sha256(b) != digest:
            raise SystemExit(f"{name}: sha256 differs from the manifest; refusing to use it")
        p.write_bytes(b)
        print(f"fetched {name} ({len(b):,} bytes)")


def load() -> dict[str, bytes]:
    out = {}
    for name, digest in FILES.items():
        p = CACHE / name
        if not p.exists():
            raise FileNotFoundError(f"{p.relative_to(ROOT)} missing; run with --fetch")
        b = p.read_bytes()
        if sha256(b) != digest:
            raise SystemExit(f"{name}: cached bytes differ from the manifest; re-run --fetch")
        out[name] = b
    return out


def available() -> bool:
    return all((CACHE / n).exists() for n in FILES)


# --- the run -----------------------------------------------------------------------

def _pos(f) -> str:
    sid = f.ref() if f.element is not None else (f.segment_id or "(empty ID)")
    where = f"seg {f.segment_index} {sid}"
    if str(f.anchor) != "at":
        where = f"{f.anchor} {where}"
    return f"`{f.code}` {where}"


def _recount(b: bytes) -> list[tuple[int, int]]:
    """Independent of the validator's checks: each transaction's SE01 against the
    segments actually counted from ST to SE."""
    counts, start = [], None
    for s in tokenize(b).segments:
        if s.id == "ST":
            start = s.index
        elif s.id == "SE" and start is not None and s.elements and s.elements[0].raw.isdigit():
            counts.append((int(s.elements[0].raw), s.index - start + 1))
            start = None
    return counts


def _hl_repeats(b: bytes) -> bool:
    """Independent of the validator's checks: does any HL01 repeat within a transaction?"""
    seen: set[str] = set()
    for s in tokenize(b).segments:
        if s.id == "ST":
            seen = set()
        elif s.id == "HL" and s.elements:
            if s.elements[0].raw in seen:
                return True
            seen.add(s.elements[0].raw)
    return False


def run(data: dict[str, bytes]) -> dict:
    d = load_default()
    reports = {n: validate(b, d) for n, b in data.items()}
    matches = []
    used: dict[str, set[int]] = {n: set() for n in data}
    for a in ORACLE:
        fs = reports[a.file].findings
        hit = next((i for i, f in enumerate(fs)
                    if i not in used[a.file] and RULES[a.kind](a, f)), None)
        if hit is not None:
            used[a.file].add(hit)
        matches.append((a, fs[hit] if hit is not None else None))
    return {"reports": reports, "matches": matches,
            "segments": sum(len(tokenize(b).segments) for b in data.values())}


def unexplained_misses(result: dict) -> list[Assertion]:
    return [a for a, f in result["matches"] if f is None and (a.file, a.message) not in MISS_REASONS]


def stale_reasons(result: dict) -> list[tuple[str, str]]:
    missed = {(a.file, a.message) for a, f in result["matches"] if f is None}
    return [k for k in MISS_REASONS if k not in missed]


def headline(result: dict) -> dict:
    m = result["matches"]
    return {"files": len(result["reports"]), "asserted": len(m),
            "matched": sum(f is not None for _, f in m),
            "findings": sum(len(r.findings) for r in result["reports"].values()),
            "segments": result["segments"]}


def render(data: dict[str, bytes], result: dict) -> str:
    reports, matches = result["reports"], result["matches"]
    h = headline(result)
    fam = ["tok", "env", "seg", "ele", "loop", "hl"]
    L = [
        "# Public test files",
        "",
        "Generated by `python tools/public_samples.py --write` (after `--fetch`). Do not edit by "
        "hand: CI fetches the files and fails if this page differs from what the code computes.",
        "",
        f"The input is the 837P (`005010X222A1`) test resources of "
        f"[{REPO}](https://github.com/{REPO}), a Java X12 parser (BSD-3-Clause), pinned to commit "
        f"[`{COMMIT[:12]}`](https://github.com/{REPO}/tree/{COMMIT}/{DIR}). The validator did not "
        "see them while it was built: they were first run after v0.1.0. Each file is verified "
        "against the sha256 in `tools/public-samples.json`.",
        "",
        "**The files themselves are not in this repository.** They contain values shaped like real "
        "identifiers (the *Identifier-shaped values* column counts them by the leak-guard rule), "
        "which pin 1 keeps out. This page reports codes, positions, segment IDs, loop names and "
        "counts only, never an element value, and `tests/test_leak.py` scans it.",
        "",
        "## 1. Agreement with the other project's own tests",
        "",
        f"That project's tests assert specific errors for {len({a.file for a in ORACLE})} of these "
        f"files: {h['asserted']} named errors in all, transcribed below with a link to each "
        "assertion. They were written by someone else, so they are an oracle this build did not "
        "write. imsweb reports no positions, so a match is by kind of error, segment and loop, "
        "under one rule per kind (`RULES` in `tools/public_samples.py`). Each finding can match "
        "only one assertion.",
        "",
        f"**{h['matched']}/{h['asserted']}** of the errors the other project's tests name are "
        "reported here, in the loop they name.",
        "",
        "| File | Error asserted by imsweb | Finding here |",
        "|---|---|---|",
    ]
    for a, f in matches:
        ours = (f"{_pos(f)} in {' > '.join(f.loop_path)}" if f is not None and f.loop_path
                else _pos(f) if f is not None
                else f"**not reported.** {MISS_REASONS.get((a.file, a.message), '[TKTK] unexplained')}")
        L.append(f"| `{a.file}` | [{a.message}]({TESTS}#L{a.line}) | {ours} |")
    L += ["", "Files the other project asserts are free of errors:", "",
          "| File | Findings here | Codes | Recount (independent of the checks) |",
          "|---|---|---|---|"]
    for name, line in ASSERTED_CLEAN.items():
        r = reports[name]
        c = Counter(f.code for f in r.findings)
        counts = _recount(data[name])
        facts = "; ".join(f"`SE01` says {x}, counted {y}" for x, y in counts if x != y)
        if _hl_repeats(data[name]):
            facts += "; an `HL01` value repeats within the transaction"
        L.append(f"| [`{name}`]({TESTS}#L{line}) | {len(r.findings)} | "
                 f"{', '.join(f'`{k}` ×{v}' if v > 1 else f'`{k}`' for k, v in c.most_common())} "
                 f"| {facts or 'none'} |")
    most_isa = max(sum(x.id == "ISA" for x in tokenize(b).segments) for b in data.values())
    longest = max(y for b in data.values() for _, y in _recount(b))
    L += [
        "",
        "The difference is in what each parser checks, not a disagreement about the file. The "
        "imsweb parser checks loops and segments against its map. It does not reconcile `SE01` "
        "against the segments counted, and it does not check that `HL01` numbers are unique and "
        "sequential. This validator does both. The *Recount* column is a plain count from the "
        "tokenized file, separate from the checks, and it agrees with the findings.",
        "",
        "## 2. Every file",
        "",
        f"{h['files']} files, {h['segments']:,} segments, {h['findings']:,} findings. The files "
        "are messy in the ways real files are: alternative delimiters, several groups or "
        f"transactions in one file, one file of {most_isa} interchanges, a transaction of "
        f"{longest:,} segments, a broken `ISA`, a file with no `ISA` at all, `SE01` counts that do "
        "not match, and `HL` numbers that restart. Where a file holds more than one interchange, "
        "only the first is validated (v1 limit); the rest is reported once, as "
        "`env.content_after_iea`.",
        "",
        "| File | Segments | Interchanges | Delimiters (element, component, terminator) "
        "| `SE01` said / counted | Findings | " + " | ".join(f"`{x}.*`" for x in fam)
        + " | Identifier-shaped values |",
        "|---|---|---|---|---|---|" + "---|" * len(fam) + "---|",
    ]
    for name, b in data.items():
        r, t = reports[name], tokenize(b)
        c = Counter(f.code.split(".")[0] for f in r.findings)
        dl = t.delimiters
        delim = (f"`{dl.element}` `{dl.component}` `{dl.segment}`" if dl else "none (no `ISA`)")
        se = ", ".join(f"{x} / {y}" + (f" (×{n})" if n > 1 else "")
                       for (x, y), n in Counter(_recount(b)).items()) or "n/a"
        isa = sum(x.id == "ISA" for x in t.segments)
        ic = f"{isa} (first validated)" if isa > 1 else str(isa)
        L.append(f"| `{name}` | {len(t.segments):,} | {ic} | {delim} | {se} | {len(r.findings):,} | "
                 + " | ".join(str(c[x]) for x in fam)
                 + f" | {len(leaks(b.decode('latin-1')))} |")
    L += [
        "",
        "## 3. What this does not show",
        "",
        "- **Test files, not production files.** These were written to exercise another parser. "
        "They are public and independent of this build, but no claim file from a real submitter "
        "has been run.",
        "- **The comparison is by loop, not by position.** imsweb's errors name a loop and a "
        "segment but no position, so a match checks the kind of error, the segment and the loop. "
        "The positions in the *Finding here* column are this validator's own.",
        "- **The oracle covers what imsweb's tests name.** Some of those tests assert a total "
        "error count larger than the errors they name; only the named errors are compared. "
        "Findings beyond them, such as the `HL` and `SE01` findings in nearly every file, are "
        "reported in §2 and checked by the recount, not by imsweb.",
        "- **One interchange per file.** Where a file holds a second interchange, its content "
        "is reported (`env.content_after_iea`) but not validated (README, *What it does not do*).",
        "",
    ]
    return "\n".join(L)


def readme_block(result: dict) -> str:
    h = headline(result)
    return (f"Public test files from another project ([`docs/PUBLIC-SAMPLES.md`]"
            f"(docs/PUBLIC-SAMPLES.md)): {h['files']} 837P files from imsweb/x12-parser's test "
            f"suite, run after v0.1.0. **{h['matched']}/{h['asserted']}** of the errors that "
            "project's own tests name are reported here, in the loop they name. "
            + ("Each miss is listed there with its reason." if h["asserted"] - h["matched"]
               else ""))


def _replace_block(text: str, body: str) -> str:
    pat = re.compile(r"(<!-- public:start[^>]*-->\n)(.*?)(\n<!-- public:end -->)", re.S)
    if not pat.search(text):
        raise SystemExit("README.md has no public block")
    return pat.sub(lambda m: m.group(1) + body + m.group(3), text, count=1)


def outputs() -> dict[Path, str]:
    data = load()
    result = run(data)
    bad = unexplained_misses(result)
    if bad:
        raise SystemExit("unexplained misses: " + "; ".join(f"{a.file}: {a.message}" for a in bad))
    return {OUT: render(data, result),
            README: _replace_block(README.read_text(encoding="utf-8"), readme_block(result))}


def main(argv: list[str]) -> int:
    if "--fetch" in argv:
        fetch()
        return 0
    files = outputs()
    if "--write" in argv:
        for p, text in files.items():
            p.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {p.relative_to(ROOT)}")
        return 0
    stale = [p for p, text in files.items() if p.read_text(encoding="utf-8") != text]
    for p in stale:
        print(f"{p.relative_to(ROOT)} is out of date; run with --write")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
