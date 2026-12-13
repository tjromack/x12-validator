# tools/

Build-time scripts that produce the validator's data. They are not part of the validator: the
core never imports them and never touches the network. Standard library only.

## Rebuilding the 837P dictionary from its public sources

```bash
python tools/fetch_sources.py /tmp/x12src                     # pyx12 map + Stedi segment pages
python tools/extract_stedi_shapes.py /tmp/x12src/stedi tools/sources/005010-segment-shapes.json
python tools/build_837p_dictionary.py /tmp/x12src/pyx12/837.5010.X222.A1.xml
git diff --exit-code x12validator/dictionaries/ tools/sources/   # no diff = reproduced
```

This was last run on 2026-12-12. A fresh fetch gave a byte-identical dictionary.

| Input | What it gives | Pinned by |
|---|---|---|
| [pyx12](https://github.com/azoner/pyx12) map `837.5010.X222.A1.xml` @ `e180324e` | loop tree, segment order and position, usage, max use, repeats, identifying qualifiers | commit + sha256 `f05e3220…0436` (refused if different) |
| Stedi X12 Release 5010 segment pages (public) | base-standard element count, mandatory elements, composites, repeatable elements | snapshot `tools/sources/005010-segment-shapes.json` (sha256 cited in the dictionary) |

**Attribution.** The loop skeleton is derived from pyx12, © John Holland, under a BSD-style
license
([LICENSE.txt](https://github.com/azoner/pyx12/blob/e180324eeb2abab4e29dee181f4f053f134652de/LICENSE.txt)).
Only structural facts are carried over. Element names, descriptions, code lists and situational
rules are not, and the pyx12 XML itself is not committed.

**Cross-check.** Loop usage and repeats, and segment usage and max use, were compared with
Stedi's public HIPAA 837 page (labelled X222A2), and all of them matched. The segment shapes come
from a single source.

## Public test files (gate 7)

```bash
python tools/public_samples.py --fetch   # download into .cache/, verified by sha256
python tools/public_samples.py --write   # regenerate docs/PUBLIC-SAMPLES.md and the README block
```

| Input | What it gives | Pinned by |
|---|---|---|
| [imsweb/x12-parser](https://github.com/imsweb/x12-parser) `src/test/resources/837_5010/` @ `0ad82249` | 23 public 837P test files, and the errors that project's tests assert for 12 of them | commit + per-file sha256 in `public-samples.json` (refused if different) |

**Attribution.** © Information Management Services, Inc., BSD-3-Clause
([LICENSE](https://github.com/imsweb/x12-parser/blob/0ad82249c7b8caeb7b9d0a4333cfdf8923561ec8/LICENSE)).
The files are never committed, and only finding codes, positions and counts derived from them are
published. The error messages quoted in `docs/PUBLIC-SAMPLES.md` are short quotations from that
project's tests, each linked to its line.

**Not used.** pyx12's test data holds only a 4010 837I. LinuxForHealth/x12's 837P files declare
`005010X222A2`, which v1 does not match, and several follow the implementation guide's own worked
examples, whose copyright is X12's.

The generator's transformations (wrapper flattening, merging variants that can't be told apart,
the rule for when to keep a qualifier) are documented at the top of `build_837p_dictionary.py`.
