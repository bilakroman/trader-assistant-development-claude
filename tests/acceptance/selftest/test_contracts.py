"""AC-I4-14, the part without a stack: the contract set 1.5.0 and its examples, read by the library's
validator.

`make contracts` (contracts/validate.py) stays the gate step; this check proves that the validator every set
uses (acceptance/contracts.py) loads the schemas of 1.5.0, accepts the M3 examples and every valid example of
the sets 1.0.0 .. 1.2.0, and rejects the invalid ones. No Docker, no stack.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError, ValidationLedger

CONTRACT_SET = "Contract set version: `1.5.0`."
INVALID_PREFIX = "invalid."
SCHEMA_SUFFIX = ".schema.json"
M3_EXAMPLES = ("candle-message.closed.histdata-m3.json", "candle-message.closed.synthetic-m3.json")


@pytest.fixture(scope="module")
def contracts_dir(suite_dir: Path) -> Path:
    """contracts/ of the repository."""
    return suite_dir.parents[1] / "contracts"


@pytest.mark.kind("tool")
def test_AC_I4_14_contract_examples_validate_with_the_library(contracts_dir: Path, tmp_path: Path) -> None:
    """Set 1.5.0; every valid example (M3 included) validates, every invalid one is rejected."""
    assert CONTRACT_SET in (contracts_dir / "README.md").read_text(encoding="utf-8")
    validator = ContractValidator(contracts_dir, ValidationLedger(tmp_path / "ledger.jsonl"))
    kinds = {kind.value: kind for kind in ContractKind}
    examples = sorted((contracts_dir / "examples").glob("*.json"))
    names = [path.name for path in examples]
    assert set(M3_EXAMPLES) <= set(names), f"the M3 examples are missing: {names}"
    for path in examples:
        schema = path.name.removeprefix(INVALID_PREFIX).split(".")[0] + SCHEMA_SUFFIX
        assert schema in kinds, f"{path.name}: no kind of the library for {schema}"
        document = json.loads(path.read_text(encoding="utf-8"))
        if path.name.startswith(INVALID_PREFIX):
            with pytest.raises(ContractViolationError):
                validator.validate(kinds[schema], document, f"example:{path.name}")
            continue
        validator.validate(kinds[schema], document, f"example:{path.name}")
