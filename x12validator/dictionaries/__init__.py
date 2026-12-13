"""I/O shell: load the packaged dictionaries. The core never imports this module;
the CLI (and later the web view) call load_default() and pass the set in."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

from ..dictionary import DictionarySet, make_set, parse_dictionary


@lru_cache(maxsize=1)
def load_default() -> DictionarySet:
    files = sorted((f for f in resources.files(__package__).iterdir()
                    if f.name.endswith(".json")), key=lambda f: f.name)
    return make_set(parse_dictionary(json.loads(f.read_text(encoding="utf-8")))
                    for f in files)
