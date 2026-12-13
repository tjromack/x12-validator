"""Code-registry meta-tests (contract §6).

Until the fixture suite exists (Phase 6), "proven by a test" means the code
literal appears in a test file that asserts on it. Phase 6 tightens this to
"is the primary expectation of a malformed fixture".
"""

from pathlib import Path

from x12validator.codes import REGISTRY

TESTS = Path(__file__).parent


def test_every_registered_code_is_asserted_by_a_test():
    corpus = "".join(p.read_text(encoding="utf-8") for p in TESTS.glob("test_*.py")
                     if p.name != "test_codes.py")
    missing = [c for c in REGISTRY if f'"{c}"' not in corpus]
    assert missing == []


def test_codes_are_namespaced_and_lowercase():
    for code in REGISTRY:
        ns, _, name = code.partition(".")
        assert ns in {"tok", "env", "seg", "ele", "loop", "hl"} and name, code
        assert code == code.lower(), code
