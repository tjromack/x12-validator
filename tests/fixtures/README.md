# tests/fixtures/

The malformed-interchange suite (Phase 6). Layout, one directory per case:

```
fixtures/
  clean/837p-baseline/          input.x12 + expected.json  (expected: zero findings)
  malformed/<case-name>/        input.x12 + expected.json
```

`expected.json` holds:
- `primary`: the one finding the case exists to prove, given as code plus exact position
  (`segment_index`, `segment_id`, `anchor`, `element`, `component`). This decides whether the
  fixture *kills*.
- `findings`: the reviewed snapshot of every finding, so any change in the follow-on findings
  shows up as a diff.

All content is synthetic; see `samples/README.md` for the data rule. The leak test scans this
tree.
