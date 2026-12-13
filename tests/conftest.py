import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from helpers import check_invariants  # noqa: E402

from x12validator import tokenizer as _tok  # noqa: E402


@pytest.fixture
def tok():
    """tokenize() that also asserts the contract invariants on every result."""
    def run(data):
        result = _tok.tokenize(data)
        check_invariants(result)
        return result
    return run
