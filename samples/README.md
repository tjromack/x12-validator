# samples/

Clean example interchanges for the try-it path (`python -m x12validator samples/<file>`).

**Synthetic or public only.** Every file here is either built by hand from obviously fake values,
or taken from public X12 example material. Public sources are cited below, one entry per file. No
real claim, member, provider or payer data, ever (CLAUDE.md pin 1). The leak test scans this
directory.

| File | Origin | Citation |
|---|---|---|
| `837p-minimal.x12` | Hand-built, synthetic (`tools/make_fixtures.py`, `MINIMAL`) | n/a: no external source |
| `837p-full.x12` | Hand-built, synthetic (`tools/make_fixtures.py`, `FULL`) | n/a: no external source |

Both are copies of the clean fixture baselines (`tests/fixtures/clean/`), checked to stay
byte-identical. Try: `python -m x12validator samples/837p-full.x12`
