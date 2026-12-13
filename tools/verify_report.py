"""Compute the published verification numbers and render VERIFICATION.md.

    python tools/verify_report.py          # check: VERIFICATION.md is current
    python tools/verify_report.py --write  # regenerate it

Every number in VERIFICATION.md comes from this script; tests/test_verification.py
fails when the committed file differs from what the script computes now, so a
published number can never go stale silently (CLAUDE.md: no number that cannot
be reproduced on request).
"""

from __future__ import annotations

import io
import json
import re
import statistics
import sys
from collections import Counter
from contextlib import redirect_stdout
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import make_fixtures as mf  # noqa: E402
from x12validator import __version__  # noqa: E402
from x12validator.codes import REGISTRY  # noqa: E402
from x12validator.core import validate  # noqa: E402
from x12validator.dictionaries import load_default  # noqa: E402

OUT = ROOT / "VERIFICATION.md"
README = ROOT / "README.md"
CARD = ROOT / "docs" / "card.md"
SHOT = ROOT / "docs" / "img" / "report.svg"
POSITION = mf.POSITION

# Mutants that produce no finding, with the reason each is a valid file under
# the dictionary (an "equivalent mutant"). Written by hand when the survivor
# first appeared; a survivor without an entry here fails tests/test_verification.py.
REVIEWED_SURVIVORS = {
    "minimal: duplicate seg 6 PER*IC*SYNTHETIC CONTACT":
        "1000A PER allows 2 uses.",
    "minimal: swap seg 15 NM1*IL*1*DOE*JANE / seg 16 NM1*PR*2*SYNTHETIC PAYER":
        "2010BA/2010BB share a position and are unordered (design 02 §4.4).",
    "minimal: duplicate seg 18 HI*ABK:Z000":
        "2300 HI allows 4 uses (the guide's HI variants merged; DECISIONS.md).",
    "full: duplicate seg 6 PER*IC*SYNTHETIC CONTACT":
        "1000A PER allows 2 uses.",
    "full: delete seg 19 N3*3 SYNTHETIC WAY":
        "2010BA N3 is situational.",
    "full: delete seg 20 N4*ANYTOWN*ZZ":
        "2010BA N4 is situational.",
    "full: delete seg 21 DMG*D8*19800101*F":
        "2010BA DMG is situational.",
    "full: delete seg 24 DTP*431*D8*20251201":
        "2300 DTP (onset, 431) is situational.",
    "full: delete seg 25 REF*G1*SYNTHETIC":
        "2300 REF (prior authorization, G1) is situational.",
    "full: duplicate seg 26 HI*ABK:Z000*ABF:Z001":
        "2300 HI allows 4 uses.",
    "full: delete seg 27 NM1*82*1*ROE*RICHARD":
        "Loop 2310B (rendering provider) is situational; NM1 is its whole body here.",
    "full: swap seg 30 NM1*IL*1*DOE*JANE / seg 31 NM1*PR*2*SYNTHETIC OTHER PAYER":
        "2330A/2330B share a position and are unordered (design 02 §4.4).",
    "full: swap seg 40 NM1*IL*1*ROE*RICHARD / seg 41 NM1*PR*2*SYNTHETIC PAYER":
        "2010BA/2010BB share a position and are unordered (design 02 §4.4).",
    "full: duplicate seg 49 HI*ABK:Z000":
        "2300 HI allows 4 uses.",
}


@dataclass(frozen=True)
class Hit:
    """A detected mutant: its findings, and how far the nearest one is from the edit."""
    desc: str
    edited: str            # segment ID of the edited segment
    codes: tuple[str, ...]
    distance: int          # segments between the edit and the nearest finding
    nearest: str           # that finding, as "code at seg N REF"


@dataclass(frozen=True)
class Sweep:
    baseline: str
    mutants: int
    survivors: tuple[str, ...]
    hits: tuple[Hit, ...] = ()

    @property
    def detected(self) -> int:
        return self.mutants - len(self.survivors)


def edits(name: str, body: list[str]) -> list[tuple[str, list[str], frozenset[int]]]:
    """Every single-segment delete / duplicate, and every swap of adjacent distinct
    segments, of the transaction body. Segment numbers are the baseline's segment
    indices (ISA = 1, so body[i] is seg i + 4). The third item is the edit site: the
    mutant's segment indices where the edit is (after a delete, the segment that
    moved up into the gap; after a duplicate, the copy; after a swap, both)."""
    out = []
    for i, s in enumerate(body):
        n = i + 4
        out.append((f"{name}: delete seg {n} {s}", body[:i] + body[i + 1:], frozenset({n})))
        out.append((f"{name}: duplicate seg {n} {s}", body[:i + 1] + [s] + body[i + 1:],
                    frozenset({n + 1})))
        if i + 1 < len(body) and body[i + 1] != s:
            m = list(body)
            m[i], m[i + 1] = m[i + 1], m[i]
            out.append((f"{name}: swap seg {n} {s} / seg {n + 1} {body[i + 1]}", m,
                        frozenset({n, n + 1})))
    return out


def mutants(name: str, body: list[str]) -> list[tuple[str, list[str]]]:
    return [(desc, m) for desc, m, _ in edits(name, body)]


@lru_cache(maxsize=None)
def _sweep(name: str, body: tuple[str, ...]) -> Sweep:
    return _run_sweep(name, list(body))


def sweep(name: str, body: list[str]) -> Sweep:
    return _sweep(name, tuple(body))


def _run_sweep(name: str, body: list[str]) -> Sweep:
    d = load_default()
    ms = edits(name, body)
    surv, hits = [], []
    for desc, m, site in ms:
        # SE01 is recomputed for each mutant (envelope()), so the segment count can
        # not be what catches a deletion or duplication: only structural rules can.
        fs = validate(mf.encode(mf.text(mf.envelope(m))), d).findings
        if not fs:
            surv.append(desc)
            continue
        dist = [min(abs(f.segment_index - t) for t in site) for f in fs]
        k = dist.index(min(dist))
        f = fs[k]
        hits.append(Hit(desc, desc.split(" seg ", 1)[1].split(" ", 2)[1].split("*")[0],
                        tuple(x.code for x in fs), dist[k],
                        f"`{f.code}` at seg {f.segment_index} {f.ref()}"))
    return Sweep(name, len(ms), tuple(surv), tuple(hits))


def _counted(codes: tuple[str, ...]) -> str:
    return ", ".join(f"`{c}` ×{n}" if n > 1 else f"`{c}`"
                     for c, n in Counter(codes).most_common())


def error_analysis(sweeps: list[Sweep]) -> list[str]:
    """§3: how many findings one defect produces, and where they land."""
    hits = [h for s in sweeps for h in s.hits]
    sizes = Counter(len(h.codes) for h in hits)
    big = [h for h in hits if len(h.codes) >= 5]
    # The prose below explains cascades by loop triggers; if a cascade ever comes
    # from another segment, the explanation is stale and must be rewritten.
    stale = {h.edited for h in big} - {"HL", "CLM", "SBR"}
    if stale:
        raise SystemExit(f"error-analysis prose is stale: cascades now also from {stale}")
    near = [h for h in hits if h.distance == 0]
    far = [h for h in hits if h.distance]
    L = [
        "## 3. Error analysis",
        "",
        f"How much one defect reports, and where. Computed over the {len(hits)} detected "
        "mutants of §2: each is one edit to a clean file, so every finding it produces "
        "traces to that edit.",
        "",
        "| Findings from one edit | Mutants |",
        "|---|---|",
    ]
    L += [f"| {n} | {sizes[n]} |" for n in sorted(sizes)]
    L += [
        "",
        f"Median {statistics.median(len(h.codes) for h in hits):g}, maximum "
        f"{max(len(h.codes) for h in hits)}. **{sizes[1]}/{len(hits)}** mutants produce exactly "
        f"one finding. The {len(big)} that produce 5 or more:",
        "",
        "| Mutant | Findings | Codes |",
        "|---|---|---|",
    ]
    L += [f"| `{h.desc}` | {len(h.codes)} | {_counted(h.codes)} |"
          for h in sorted(big, key=lambda h: (-len(h.codes), h.desc))]
    L += [
        "",
        "Every one of them edits the first segment of a loop: an `HL`, the `CLM` that opens "
        "2300, or the `SBR` that opens 2320. The walker does "
        "not guess which loop was meant. It reports what no longer fits where it now stands "
        "(segments with no place, loops out of order or over their repeat limit, required "
        "parts now missing), and the HL pass reports a broken parent chain separately. Every finding in a cascade carries its own correct position; the "
        "cost is that one missing segment reads as many problems, and the first finding, not "
        "the count, is the one to act on.",
        "",
        f"**{len(near)}/{len(hits)}** mutants have a finding at the edited segment (for a swap, "
        f"at either of the two). The other {len(far)}, with the finding nearest the edit:",
        "",
        "| Mutant | Nearest finding | Distance (segments) |",
        "|---|---|---|",
    ]
    L += [f"| `{h.desc}` | {h.nearest} | {h.distance} |" for h in far]
    L += [
        "",
        "Two causes. A deleted loop is reported where the walker learns it is absent: at "
        "the segment that ends its parent loop or starts the next one. A moved segment that "
        "is also valid where it lands is not an error there. For example, an `NM1*82` "
        "swapped into 2320 is read as loop 2330D (other payer rendering provider), so the "
        "finding comes at the next segment that no longer fits.",
        "",
    ]
    return L


def fixture_rows() -> list[dict]:
    rows = []
    d = load_default()
    for p in sorted((mf.FIXTURES).glob("*/*/expected.json")):
        doc = json.loads(p.read_text(encoding="utf-8"))
        r = validate((p.parent / "input.x12").read_bytes(), d)
        got = [{k: (str(getattr(f, k)) if k == "anchor" else getattr(f, k)) for k in POSITION}
               for f in r.findings]
        rows.append({"name": f"{p.parent.parent.name}/{p.parent.name}",
                     "primary": doc["primary"], "findings": len(r.findings),
                     "killed": doc["primary"] in got if doc["primary"] else None})
    return rows


def ref(p: dict) -> str:
    s = f"seg {p['segment_index']} {p['segment_id']}"
    if p["element"] is not None:
        s += f"{p['element']:02d}"
        if p["component"] is not None:
            s += f"-{p['component']}"
        if p["repetition"] is not None:
            s += f"#{p['repetition']}"
    return s if p["anchor"] == "at" else f"{p['anchor']} {s}"


def render() -> str:
    rows = fixture_rows()
    mal = [r for r in rows if r["primary"]]
    clean = [r for r in rows if not r["primary"]]
    killed = sum(r["killed"] for r in mal)
    covered = {r["primary"]["code"] for r in mal}
    single = sum(r["findings"] == 1 for r in mal)
    sweeps = [sweep("minimal", mf.MINIMAL), sweep("full", mf.FULL)]
    total = sum(s.mutants for s in sweeps)
    surv = [x for s in sweeps for x in s.survivors]
    reviewed = [x for x in surv if x in REVIEWED_SURVIVORS]
    nonequiv = total - len(reviewed)
    detected = total - len(surv)
    dict_label = ", ".join(d.label for d in load_default().dictionaries)

    L = [
        "# Verification",
        "",
        "Generated by `python tools/verify_report.py --write`. Do not edit by hand: "
        "`pytest` fails when this file differs from what the script computes, so every "
        "number below is reproducible from a fresh clone.",
        "",
        f"- Validator: `x12validator {__version__}`",
        f"- Dictionary: `{dict_label}`",
        "- Inputs: synthetic only, built by `tools/make_fixtures.py` (CLAUDE.md pin 1).",
        "",
        "## 1. Fixture suite",
        "",
        "Each malformed fixture is a named mutation of a clean synthetic baseline. Its "
        "*primary* finding (code and exact position) was written by hand in "
        "`tools/make_fixtures.py`. A fixture **kills** when that finding fires at exactly "
        "that position: same code, segment index, anchor, element, component and "
        "repetition.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Malformed fixtures killed (primary at exact position) | **{killed}/{len(mal)}** |",
        f"| Registered finding codes that are some fixture's primary | "
        f"**{len(covered & set(REGISTRY))}/{len(REGISTRY)}** |",
        f"| Findings on clean baselines ({len(clean)} files) | "
        f"**{sum(r['findings'] for r in clean)}** |",
        f"| Malformed fixtures whose only finding is the primary | {single}/{len(mal)} |",
        "",
        "| Fixture | Primary finding | Position | Findings |",
        "|---|---|---|---|",
    ]
    for r in rows:
        if r["primary"]:
            L.append(f"| `{r['name']}` | `{r['primary']['code']}` | {ref(r['primary'])} "
                     f"| {r['findings']} |")
        else:
            L.append(f"| `{r['name']}` | none (clean) | | {r['findings']} |")
    L += [
        "",
        "## 2. Exhaustive segment-mutation sweep",
        "",
        "For each clean baseline, every single-segment **delete** and **duplicate**, and "
        "every **swap** of adjacent distinct segments, of the transaction body. SE01 is "
        "recomputed for each mutant, so the segment count cannot be what catches it; only "
        "structural rules can. A mutant is *detected* when it produces at least one "
        "finding. This sweep checks for silence, not for exact positions; positions are "
        "what §1 checks.",
        "",
        "| Baseline | Mutants | Detected | Survived |",
        "|---|---|---|---|",
    ]
    for s in sweeps:
        L.append(f"| `{s.baseline}` | {s.mutants} | {s.detected} | {len(s.survivors)} |")
    L += [
        f"| **total** | **{total}** | **{detected}** | **{len(surv)}** |",
        "",
        f"**Detected {detected}/{nonequiv} mutants not judged equivalent.** Each survivor "
        "below was reviewed and judged a valid file under the dictionary (an equivalent "
        "mutant), for the stated reason. The reasons were written during the build and "
        "are listed so a reader can check them. A new survivor without a reason fails the "
        "test suite.",
        "",
        "| Survivor | Why it is a valid file |",
        "|---|---|",
    ]
    for x in surv:
        L.append(f"| `{x}` | {REVIEWED_SURVIVORS.get(x, '**[TKTK] unreviewed**')} |")
    L += [""] + error_analysis(sweeps)
    L += [
        "## 4. What these numbers do not show",
        "",
        "- **Not real-world detection.** Every input here is synthetic and built in this "
        "repo, and the fixtures were written alongside the checker. §1 is a regression floor: "
        "each check fires where it claims, and clean files stay clean. Public test files "
        "from another project, with that project's own assertions as the oracle, are in "
        "`docs/PUBLIC-SAMPLES.md`. No production file has been run.",
        "- **The dictionary is `draft-unverified`.** The loop skeleton and segment shapes "
        "come from cited public sources (`tools/README.md`) but are not yet reviewed "
        "against the implementation guide. A finding is only as right as the dictionary "
        "entry behind it.",
        "- **835 is not covered.** No 835 dictionary ships yet. An 835 file gets envelope "
        "checks only, and `env.unsupported_transaction`.",
        "- **Element values are not mutated.** The sweep moves whole segments. Requirements "
        "the implementation guide adds on top of the base standard (for example a name "
        "element the base standard leaves optional) are out of scope (pin 4) and would "
        "not be caught.",
        "- **Survivor equivalence is a judgment**, made by the build and written down "
        "above. It is not proven independently.",
        "",
    ]
    return "\n".join(L)


def headline() -> dict:
    """The numbers quoted outside VERIFICATION.md (README table, site card)."""
    rows = fixture_rows()
    mal = [r for r in rows if r["primary"]]
    clean = [r for r in rows if not r["primary"]]
    sweeps = [sweep("minimal", mf.MINIMAL), sweep("full", mf.FULL)]
    surv = [x for s in sweeps for x in s.survivors]
    equivalent = sum(x in REVIEWED_SURVIVORS for x in surv)
    total = sum(s.mutants for s in sweeps)
    return {
        "killed": sum(r["killed"] for r in mal), "malformed": len(mal),
        "covered": len({r["primary"]["code"] for r in mal} & set(REGISTRY)),
        "codes": len(REGISTRY), "clean": len(clean),
        "clean_findings": sum(r["findings"] for r in clean),
        "detected": total - len(surv), "nonequiv": total - equivalent,
        "equivalent": equivalent,
    }


def readme_table(h: dict) -> str:
    return "\n".join([
        "| Check | Result |",
        "|---|---|",
        f"| Malformed fixtures whose hand-written primary finding fires at the exact position "
        f"| **{h['killed']}/{h['malformed']}** |",
        f"| Finding codes that are the primary of at least one fixture "
        f"| **{h['covered']}/{h['codes']}** |",
        f"| Findings on clean baselines ({h['clean']} files) | **{h['clean_findings']}** |",
        f"| Segment mutants detected (delete / duplicate / adjacent swap, SE01 recomputed), "
        f"excluding {h['equivalent']} reviewed equivalent mutants "
        f"| **{h['detected']}/{h['nonequiv']}** |",
    ])


SAMPLE_COMMANDS = [["samples/837p-full.x12"],
                   ["tests/fixtures/malformed/out-of-order-loop/input.x12"]]


def cli(args: list[str]) -> str:
    from x12validator.cli import main as cli_main
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli_main(args)
    return buf.getvalue().rstrip("\n")


def readme_sample() -> str:
    parts = [f"$ python -m x12validator {' '.join(a)}\n{cli(a)}" for a in SAMPLE_COMMANDS]
    return "```text\n" + "\n\n".join(parts) + "\n```"


def _replace_block(text: str, name: str, body: str) -> str:
    pat = re.compile(rf"(<!-- {name}:start[^>]*-->\n)(.*?)(\n<!-- {name}:end -->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"README.md has no {name} block")
    return pat.sub(lambda m: m.group(1) + body + m.group(3), text, count=1)


def render_readme(current: str) -> str:
    text = _replace_block(current, "verification", readme_table(headline()))
    return _replace_block(text, "sample", readme_sample())


def public_agreement() -> tuple[int, int]:
    """The independent-oracle result, read from the README's public block. That block
    is written by tools/public_samples.py, and CI's public-samples job fails if it
    differs from a fresh run on the fetched files; reading it here keeps this script
    (and the main suite) offline."""
    m = re.search(r"<!-- public:start.*?\*\*(\d+)/(\d+)\*\* of the errors",
                  README.read_text(encoding="utf-8"), re.S)
    if not m:
        raise SystemExit("README.md public block has no agreement figure")
    return int(m.group(1)), int(m.group(2))


def render_card() -> str:
    h = headline()
    pm, pa = public_agreement()
    return "\n".join([
        "# Card: x12-validator (/builds)",
        "",
        "Generated by `python tools/verify_report.py --write`; the numbers are the same ones "
        "`VERIFICATION.md` publishes. Copy to the site as-is.",
        "",
        "- **Title:** x12-validator",
        "- **Demonstrates:** Parsing and validating a rigid industry interchange format "
        "against its structural rules.",
        f"- **Verification pills:** `{h['killed']}/{h['malformed']} malformed fixtures caught "
        f"at the exact position` · `{h['clean_findings']} findings on clean baselines` · "
        f"`{h['detected']}/{h['nonequiv']} non-equivalent segment mutants detected` · "
        f"`{pm}/{pa} errors named by an independent test suite reported` · "
        "`synthetic data only, "
        "leak-guarded`",
        "- **Try it:** `git clone https://github.com/tjromack/x12-validator.git && cd "
        "x12-validator && python -m x12validator samples/837p-full.x12`",
        "- **Status note:** 837P only; dictionary `draft-unverified`; 835 not yet supported.",
        "- **Write-up:** https://tjromack.com/work/x12-validator/",
        "",
        "## Site entry (`buildOverrides` in the site's `src/data/builds.ts`)",
        "",
        "```ts",
        "\t'x12-validator': {",
        "\t\ttitle: 'x12-validator',",
        "\t\ttryIt: {",
        "\t\t\tlabel: 'python -m x12validator samples/837p-full.x12',",
        "\t\t\thref: 'https://github.com/tjromack/x12-validator#quickstart-about-a-minute',",
        "\t\t\tkind: 'install',",
        "\t\t},",
        "\t\tverifiedBy: [",
        f"\t\t\t'{h['killed']}/{h['malformed']} malformed files caught at exact position',",
        f"\t\t\t'{h['detected']}/{h['nonequiv']} non-equivalent mutants caught',",
        f"\t\t\t'{pm}/{pa} errors from an independent suite found',",
        "\t\t\t'clean-clone CI, Linux and Windows',",
        "\t\t],",
        "\t},",
        "```",
        "",
    ])


def render_shot() -> str:
    """The README's screenshot: the sample commands' real output, drawn as a terminal.
    Generated (not captured) so it cannot drift from what the CLI prints."""
    lines = []
    for a in SAMPLE_COMMANDS:
        lines += [f"$ python -m x12validator {' '.join(a)}", *cli(a).split("\n"), ""]
    lines.pop()
    cw, lh, pad, top = 7.8, 19, 18, 40
    w = round(max(map(len, lines)) * cw + 2 * pad)
    h = top + len(lines) * lh + pad
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="x12validator output: a clean file '
        'with no findings, then a broken file with one positioned error">',
        f'<rect width="{w}" height="{h}" rx="8" fill="#1e1f24"/>',
        '<circle cx="18" cy="16" r="5" fill="#ff5f57"/><circle cx="36" cy="16" r="5" '
        'fill="#febc2e"/><circle cx="54" cy="16" r="5" fill="#28c840"/>',
        '<g font-family="ui-monospace, SFMono-Regular, Consolas, Menlo, monospace" '
        'font-size="13" fill="#d8dee9" xml:space="preserve">',
    ]
    for i, line in enumerate(lines):
        y = top + i * lh + 13
        if line.startswith("$ "):
            body = f'<tspan fill="#8fd18f">$</tspan>{escape(line[1:])}'
        elif line.startswith("error "):
            body = f'<tspan fill="#ff7b72" font-weight="bold">error</tspan>{escape(line[5:])}'
        elif line.startswith("dictionary:"):
            body = f'<tspan fill="#8b93a7">{escape(line)}</tspan>'
        else:
            body = escape(line)
        out.append(f'<text x="{pad}" y="{y}">{body}</text>')
    out += ["</g>", "</svg>", ""]
    return "\n".join(out)


def outputs() -> dict[Path, str]:
    return {OUT: render(), README: render_readme(README.read_text(encoding="utf-8")),
            CARD: render_card(), SHOT: render_shot()}


def unreviewed() -> list[str]:
    return [x for s in (sweep("minimal", mf.MINIMAL), sweep("full", mf.FULL))
            for x in s.survivors if x not in REVIEWED_SURVIVORS]


def main(argv: list[str]) -> int:
    files = outputs()
    if "--write" in argv:
        for p, text in files.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {p.relative_to(ROOT)}")
        return 0
    stale = [p for p, text in files.items()
             if not p.exists() or p.read_text(encoding="utf-8") != text]
    for p in stale:
        print(f"{p.relative_to(ROOT)} is out of date; run with --write")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
