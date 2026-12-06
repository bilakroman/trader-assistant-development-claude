"""AC-I4-04: the selection of acceptance sets for example changes (docs/design-i4.md, "Selection")."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from plan_elements.model import UNMAPPED_REASON

from acceptance.selection import NOTHING_SELECTED, SelectionPolicy

ALL = (
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-outcomes",
    "gateway",
    "web",
    "system",
)
EXAMPLES = [
    ("one service", ["services/gateway/src/server.ts"], ("gateway",)),
    ("one service, several files", ["services/web/src/a.tsx", "services/web/package.json"], ("web",)),
    (
        "two services",
        ["services/market-data/internal/aggregate.go", "services/strategy-outcomes/src/Kernel.php"],
        ("market-data", "strategy-outcomes"),
    ),
    ("contracts", ["contracts/schemas/candle.schema.json"], ALL),
    ("deploy/compose.yaml", ["deploy/compose.yaml"], ALL),
    ("contract documentation", ["contracts/streams.md"], ALL),
    # D-083 item 6: the Makefile and the code shared by the acceptance sets select no set (their checks are
    # the self-test, the lint of the acceptance code and the target itself). Every set before.
    ("Makefile", ["Makefile"], ()),
    ("shared library", ["tests/acceptance/acceptance/oracle.py"], ()),
    ("stubs", ["tests/acceptance/stubs/server.py"], ()),
    ("runner", ["tests/acceptance/run-set.sh"], ()),
    ("selection", ["tests/acceptance/select.py"], ()),
    ("image", ["tests/acceptance/Dockerfile"], ()),
    (
        "code shared by the sets",
        ["tests/acceptance/sets/conftest.py", "tests/acceptance/sets/common/test_x.py"],
        (),
    ),
    ("fixtures", ["tests/fixtures/histdata/EURUSD_M1_utc.csv"], ALL),
    ("a test of one set", ["tests/acceptance/sets/strategy-outcomes/test_events.py"], ("strategy-outcomes",)),
    ("the system set's checks", ["tests/acceptance/sets/system/test_stack.py"], ("system",)),
    (
        "documentation only",
        [
            "docs/design-i4.md",
            "README.md",
            "services/web/README.md",
            "tests/acceptance/CATALOG.md",
            "reports/T-I4-04.md",
            "plans/T-I4-04.md",
            "change-requests/CR-T-I4-04-1.md",
            "tasks/T-I4-05-move-checks.md",
        ],
        (),
    ),
    ("CI files", [".github/workflows/ci.yaml"], ()),
    ("a tool no set uses", ["tools/ci-cache/report.sh", "tools/check-boundaries/check.py"], ()),
    ("a tool the sets use", ["tools/secrets/secrets/cli.py"], ALL),
    ("the tools of the dev scripts", ["tools/dev/lint.sh"], ()),
    ("the list of elements itself", ["tools/elements/elements.toml"], ()),
    ("a test of the gateway set", ["tests/acceptance/sets/gateway/x.py"], ("gateway",)),
    ("one service and documentation", ["services/gateway/src/a.ts", "docs/x.md"], ("gateway",)),
    ("unmapped path", ["somewhere/else.txt"], ALL),
    ("a service directory that is no set", ["services/unknown-service/x.txt"], ALL),
]


@pytest.mark.kind("tool")
@pytest.mark.parametrize(("name", "paths", "expected"), EXAMPLES, ids=[e[0] for e in EXAMPLES])
def test_AC_I4_04_selection_examples(
    policy: SelectionPolicy, name: str, paths: list[str], expected: tuple[str, ...]
) -> None:
    """The printed sets equal the expected ones for every example change."""
    assert policy.select(paths).sets() == expected, name


@pytest.mark.kind("tool")
def test_AC_I4_04_unmapped_path_reason(policy: SelectionPolicy) -> None:
    """An unmapped path selects every set with the reason `unmapped path`."""
    selection = policy.select(["somewhere/else.txt"])
    for set_name in ALL:
        assert UNMAPPED_REASON in selection.reasons_of(set_name), set_name
    assert any(UNMAPPED_REASON in line for line in selection.render("origin/main"))


@pytest.mark.kind("tool")
def test_AC_I4_04_documentation_only_needs_no_set(policy: SelectionPolicy) -> None:
    """Documentation only: no set; the plan says `no acceptance set needed` (make acceptance exits 0)."""
    selection = policy.select(["docs/acceptance-i4.md", "reports/i4-summary.md"])
    assert selection.sets() == ()
    assert selection.render("origin/main")[-1] == NOTHING_SELECTED


@pytest.mark.kind("tool")
def test_AC_I4_04_every_set_says_why(policy: SelectionPolicy) -> None:
    """Every selected set is printed with at least one reason and one path."""
    selection = policy.select(["services/web/src/a.tsx", "contracts/streams.md"])
    lines = selection.render("origin/integration/i4")
    for set_name in selection.sets():
        reasons = selection.reasons_of(set_name)
        assert reasons and all(paths for paths in reasons.values()), set_name
        assert f"  {set_name}" in lines


@pytest.mark.kind("tool")
def test_AC_I4_04_command_line_prints_the_library_plan(
    policy: SelectionPolicy, suite_dir: Path, tmp_path: Path
) -> None:
    """select.py (what `make acceptance-plan` runs) prints exactly the plan and the sets of the library."""
    paths = ["services/gateway/src/a.ts", "docs/x.md", "somewhere/else.txt"]
    changed = tmp_path / "changed.txt"
    changed.write_text("\n".join(paths) + "\n", encoding="utf-8")
    selection = policy.select(paths)
    for command, expected in (
        ("plan", "\n".join(selection.render("B"))),
        ("sets", " ".join(selection.sets())),
    ):
        result = subprocess.run(
            [sys.executable, "select.py", command, "--base", "B", "--changed-from", str(changed)],
            cwd=suite_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.rstrip("\n") == expected, command
