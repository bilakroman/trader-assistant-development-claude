"""The list of elements, its reader and the table of example changes (AC-I5-11, NC-I5-03)."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from plan_elements.cli import DEFAULT_LIST, EXIT_ERROR, EXIT_OK, Application
from plan_elements.element_list import ElementList, ElementListLoader
from plan_elements.errors import ChangedPathsError, ElementListError
from plan_elements.git import GitPaths, StreamPaths, SubprocessRunner
from plan_elements.pattern import PathPattern
from plan_elements.plan import Plan
from plan_elements.push import CHANGED, FULL, NONE, PushPlanner, WarmUp

SERVICES = ["market-data", "strategy-execution", "gateway", "web", "strategy-outcomes", "strategy-management"]
SERVICE_SETS = [
    "market-data",
    "strategy-execution",
    "strategy-management",
    "strategy-outcomes",
    "gateway",
    "web",
]
ALL_SETS = {*SERVICE_SETS, "system"}
ALL_UNIT_CHECKS = {
    *(f"lint-{u}" for u in [*SERVICES, "tools"]),
    *(f"test-{u}" for u in [*SERVICES, "tools"]),
    *(f"boundaries-{s}" for s in SERVICES),
}
ALL_UNIT_IMAGES = {f"dev-{u}" for u in [*SERVICES, "tools"]}
ALL_IMAGES = ALL_UNIT_IMAGES | {
    "secrets",
    "govulncheck",
    "contracts",
    "pip-audit",
    "python",
    "node",
    "composer",
}
MINIMAL = """
[vocabulary]
services = ["a"]
tools_unit = "tools"
service_sets = ["a"]
system_set = "system"
extra_checks = ["contracts"]
images = ["dev-a", "dev-tools"]

[[element]]
name = "first"
paths = ["x/**"]
checks = ["lint-a"]
images = ["dev-a"]
sets = ["a"]
reason = "first matched"

[[element]]
name = "second"
paths = ["x/**", "y/**"]
checks = ["test-a"]
images = []
sets = []
reason = "second matched"
"""


@pytest.fixture(scope="module")
def element_list() -> ElementList:
    return ElementListLoader().load(DEFAULT_LIST)


def plan_of(element_list: ElementList, *paths: str) -> Plan:
    return Plan(element_list.vocabulary, tuple(element_list.assign(path) for path in paths))


def service_row(service: str) -> tuple[set[str], set[str], set[str]]:
    checks = {f"lint-{service}", f"test-{service}", f"boundaries-{service}", "compose-check"}
    return checks, {f"dev-{service}"}, {service}


TABLE: list[tuple[list[str], tuple[set[str], set[str], set[str]]]] = [
    (["services/gateway/internal/x.go"], service_row("gateway")),
    (
        ["services/web/src/a.ts", "services/gateway/b.go"],
        (
            service_row("web")[0] | service_row("gateway")[0],
            {"dev-web", "dev-gateway"},
            {"web", "gateway"},
        ),
    ),
    (["contracts/streams.md"], (ALL_UNIT_CHECKS | {"contracts"}, ALL_UNIT_IMAGES | {"contracts"}, ALL_SETS)),
    (
        ["contracts/schemas/x.json"],
        (ALL_UNIT_CHECKS | {"contracts"}, ALL_UNIT_IMAGES | {"contracts"}, ALL_SETS),
    ),
    (["deploy/compose.yaml"], (ALL_UNIT_CHECKS | {"compose-check"}, ALL_UNIT_IMAGES, ALL_SETS)),
    (["Makefile"], (set(), set(), set())),
    (["tests/acceptance/select.py"], ({"acceptance-selftest", "acceptance-lint"}, set(), set())),
    (["tests/acceptance/sets/gateway/x.py"], (set(), set(), {"gateway"})),
    (["tests/acceptance/sets/common/x.py"], ({"acceptance-selftest", "acceptance-lint"}, set(), set())),
    (["tests/fixtures/x"], (set(), set(), ALL_SETS)),
    (["docs/x.md"], (set(), set(), set())),
    (["reports/x.md"], (set(), set(), set())),
    (["tools/elements/README.md"], (set(), set(), set())),
    ([".github/workflows/ci.yaml"], (ALL_UNIT_CHECKS, ALL_IMAGES, set())),
    (["tools/dev/lint.sh"], ({"lint-tools", "test-tools"}, {"dev-tools"}, set())),
    (["tools/secrets/ta_secrets/x.py"], ({"lint-tools", "test-tools"}, {"dev-tools", "secrets"}, ALL_SETS)),
    (
        ["tools/contracts/requirements.txt"],
        ({"lint-tools", "test-tools"}, {"dev-tools", "contracts"}, ALL_SETS),
    ),
    (["tools/stack/guard.sh"], ({"lint-tools", "test-tools"}, {"dev-tools"}, ALL_SETS)),
    (["tools/elements/elements.toml"], ({"lint-tools", "test-tools"}, {"dev-tools"}, set())),
]


@pytest.mark.parametrize(("paths", "expected"), TABLE, ids=[row[0][0] for row in TABLE])
def test_example_change_needs_what_the_table_says(
    element_list: ElementList, paths: list[str], expected: tuple[set[str], set[str], set[str]]
) -> None:
    plan = plan_of(element_list, *paths)

    assert (set(plan.checks()), set(plan.images()), set(plan.sets())) == expected


@pytest.mark.parametrize("path", ["scripts/x.sh", ".gitignore", "somewhere/else.bin"])
def test_unmapped_path_needs_everything_with_its_reason(element_list: ElementList, path: str) -> None:
    plan = plan_of(element_list, path)

    assert plan.unmapped()
    assert set(plan.sets()) == ALL_SETS
    assert set(plan.checks()) >= ALL_UNIT_CHECKS | {"contracts", "compose-check"}
    assert set(plan.images()) == ALL_IMAGES
    assert plan.reasons_of_sets() == {"unmapped path": [path]}


def test_unmapped_path_is_never_nothing() -> None:
    rendered = json_plan("unknown/file")

    assert rendered["nothing"] is False
    assert rendered["unmapped"] is True


def json_plan(*paths: str) -> dict[str, object]:
    out = io.StringIO()
    Application(io.StringIO("\n".join(paths)), out, io.StringIO(), RecordingRunner([])).run(
        ["--changed-from", "-", "--format", "json"]
    )
    result: dict[str, object] = json.loads(out.getvalue())
    return result


def test_the_list_file_itself_is_covered(element_list: ElementList) -> None:
    assignment = element_list.assign("tools/elements/elements.toml")

    assert assignment.element == "tools-other"


def test_first_matching_element_wins() -> None:
    loaded = ElementListLoader().parse(MINIMAL)

    assert loaded.assign("x/file").element == "first"
    assert loaded.assign("y/file").element == "second"


def test_set_placeholder_needs_a_known_set(element_list: ElementList) -> None:
    assert element_list.assign("tests/acceptance/sets/nothing/x.py").element == "acceptance-code"
    assert element_list.assign("tests/acceptance/sets/web/x.py").reason == "checks of set web changed"


def test_documentation_anywhere_needs_nothing(element_list: ElementList) -> None:
    plan = plan_of(element_list, "services/gateway/README.md", "docs/design.md")

    assert plan.checks() == () and plan.images() == () and plan.sets() == ()
    assert not plan.unmapped()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("not toml [", "not valid TOML"),
        ("", "no [vocabulary]"),
        (MINIMAL.replace("[[element]]", "[[elem]]"), "no [[element]]"),
        (MINIMAL.replace('name = "second"', 'name = "first"'), "duplicate element"),
        (MINIMAL.replace('checks = ["lint-a"]', 'checks = ["lint-zzz"]'), "unknown check 'lint-zzz'"),
        (MINIMAL.replace('images = ["dev-a"]', 'images = ["nope"]'), "unknown image 'nope'"),
        (MINIMAL.replace('sets = ["a"]\nreason', 'sets = ["nope"]\nreason'), "unknown set 'nope'"),
        (MINIMAL.replace('paths = ["x/**"]', "paths = []", 1), "no paths"),
        (MINIMAL.replace('reason = "first matched"\n', ""), "missing field(s) reason"),
        (MINIMAL.replace('reason = "first matched"', 'reason = "r"\nextra = 1'), "unknown field(s) extra"),
        (MINIMAL.replace('name = "first"', 'name = "unknown"'), "applied by the reader"),
    ],
)
def test_malformed_list_is_an_error(text: str, message: str) -> None:
    with pytest.raises(
        ElementListError, match=message.replace("[", r"\[").replace("(", r"\(").replace(")", r"\)")
    ):
        ElementListLoader().parse(text)


def test_missing_list_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ElementListError, match="cannot read"):
        ElementListLoader().load(tmp_path / "absent.toml")


def test_pattern_semantics() -> None:
    assert PathPattern.compile("**/*.md").captured_set("a/b/c.md") == ""
    assert PathPattern.compile("**/*.md").captured_set("c.md") == ""
    assert PathPattern.compile("a/*").captured_set("a/b/c") is None
    assert PathPattern.compile("s/{set}/**").captured_set("s/web/x") == "web"


class RecordingRunner:
    """CommandRunner double that answers by the git sub-command."""

    def __init__(self, answers: list[list[str]]) -> None:
        self.answers = answers
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> list[str]:
        self.commands.append(list(command))
        return self.answers.pop(0)

    def succeeds(self, command: Sequence[str]) -> bool:
        self.commands.append(list(command))
        return True


def test_git_paths_join_committed_uncommitted_and_untracked_without_repeats() -> None:
    runner = RecordingRunner([["a", "b"], ["b", "c"], ["d", "a"]])

    paths = GitPaths(runner, "origin/main").collect()

    assert paths == ["a", "b", "c", "d"]
    assert runner.commands[0] == ["git", "diff", "--name-only", "origin/main...HEAD"]


def test_stream_paths_skip_blank_lines_and_repeats() -> None:
    assert StreamPaths(io.StringIO("a\n\n b \na\n")).collect() == ["a", "b"]


def run_git(repo: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not in the toolchain image")
def test_git_collection_on_a_temporary_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run_git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "base.txt").write_text("1")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-qm", "base")
    run_git(tmp_path, "checkout", "-q", "-b", "work")
    (tmp_path / "committed.txt").write_text("1")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-qm", "work")
    (tmp_path / "base.txt").write_text("2")
    (tmp_path / "untracked.txt").write_text("1")
    monkeypatch.chdir(tmp_path)

    paths = GitPaths(SubprocessRunner(subprocess.run), "main").collect()

    assert sorted(paths) == ["base.txt", "committed.txt", "untracked.txt"]


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not in the toolchain image")
def test_git_failure_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ChangedPathsError):
        GitPaths(SubprocessRunner(subprocess.run), "main").collect()


def test_missing_command_is_an_error() -> None:
    def fail(*_: object, **__: object) -> object:
        raise FileNotFoundError("git")

    with pytest.raises(ChangedPathsError, match="cannot run git"):
        SubprocessRunner(fail).run(["git", "status"])


def test_cli_text_github_and_json_outputs(element_list: ElementList) -> None:
    def run(*options: str) -> tuple[int, str]:
        out = io.StringIO()
        code = Application(
            io.StringIO("services/gateway/x.go\n"), out, io.StringIO(), RecordingRunner([])
        ).run(["--changed-from", "-", *options])
        return code, out.getvalue()

    code, text = run()
    assert code == EXIT_OK
    assert "services/gateway/x.go -> service-gateway" in text
    code, github = run("--format", "github")
    assert "checks=lint-gateway test-gateway boundaries-gateway compose-check" in github.splitlines()
    assert "sets=gateway" in github.splitlines()
    assert "nothing=false" in github.splitlines()
    code, document = run("--format", "json")
    assert json.loads(document)["sets"] == [
        {"name": "gateway", "reasons": {"service gateway changed": ["services/gateway/x.go"]}}
    ]


def test_cli_nothing_required_for_documentation_only() -> None:
    out = io.StringIO()

    code = Application(io.StringIO("docs/x.md\n"), out, io.StringIO(), RecordingRunner([])).run(
        ["--changed-from", "-"]
    )

    assert code == EXIT_OK
    assert "nothing required" in out.getvalue()


def test_cli_reports_a_broken_list(tmp_path: Path) -> None:
    broken = tmp_path / "broken.toml"
    broken.write_text("not toml [")
    err = io.StringIO()

    code = Application(io.StringIO(""), io.StringIO(), err, RecordingRunner([])).run(
        ["--changed-from", "-", "--list", str(broken)]
    )

    assert code == EXIT_ERROR
    assert "not valid TOML" in err.getvalue()


def test_cli_reads_changed_paths_from_a_file(tmp_path: Path) -> None:
    source = tmp_path / "changes.txt"
    source.write_text("Makefile\n")
    out = io.StringIO()

    code = Application(io.StringIO(""), out, io.StringIO(), RecordingRunner([])).run(
        ["--changed-from", str(source), "--format", "github"]
    )

    assert code == EXIT_OK
    assert "nothing=true" in out.getvalue().splitlines()


ZEROS = "0" * 40


class PushRunner:
    """CommandRunner double of a push: whether `before` is an ancestor of `after`, and the changed paths."""

    def __init__(self, paths: list[str], ancestor: bool = True) -> None:
        self.paths = paths
        self.ancestor = ancestor
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str]) -> list[str]:
        self.commands.append(list(command))
        return self.paths

    def succeeds(self, command: Sequence[str]) -> bool:
        self.commands.append(list(command))
        return self.ancestor


def push_of(element_list: ElementList, *paths: str) -> WarmUp:
    return PushPlanner(PushRunner(list(paths)), element_list).plan("b" * 40, "a" * 40)


PUSH_TABLE: list[tuple[str, list[str], str, tuple[str, ...]]] = [
    (
        "documentation only",
        ["docs/design-i5.md", "reports/x.md", "plans/y.md", "services/web/README.md"],
        NONE,
        (),
    ),
    ("Makefile only", ["Makefile"], NONE, ()),
    ("one service", ["services/web/src/main.tsx"], CHANGED, ("dev-web",)),
    (
        "Dockerfile of one service",
        ["services/strategy-management/Dockerfile"],
        CHANGED,
        ("dev-strategy-management",),
    ),
    (
        "two services",
        ["services/gateway/internal/x.go", "services/market-data/y.py"],
        CHANGED,
        ("dev-market-data", "dev-gateway"),
    ),
    ("tools", ["tools/elements/plan_elements/push.py"], CHANGED, ("dev-tools",)),
    ("tool with its own image", ["tools/secrets/ta_secrets/x.py"], CHANGED, ("dev-tools", "secrets")),
]


@pytest.mark.parametrize(
    ("paths", "kind", "images"), [row[1:] for row in PUSH_TABLE], ids=[row[0] for row in PUSH_TABLE]
)
def test_push_warms_the_images_of_the_changed_elements(
    element_list: ElementList, paths: list[str], kind: str, images: tuple[str, ...]
) -> None:
    warm_up = push_of(element_list, *paths)

    assert (warm_up.kind, warm_up.images, warm_up.paths) == (kind, images, len(paths))


def test_push_diffs_before_against_after(element_list: ElementList) -> None:
    runner = PushRunner(["docs/x.md"])

    PushPlanner(runner, element_list).plan("b" * 40, "a" * 40)

    assert runner.commands == [
        ["git", "merge-base", "--is-ancestor", "b" * 40, "a" * 40],
        ["git", "diff", "--name-only", "b" * 40, "a" * 40],
    ]


def test_push_of_documentation_needs_no_image(element_list: ElementList) -> None:
    warm_up = push_of(element_list, "docs/x.md")

    assert warm_up.reason == "push changes need no image"


def test_push_with_an_unmapped_path_warms_every_image(element_list: ElementList) -> None:
    warm_up = push_of(element_list, "services/web/src/a.ts", "scripts/new.sh")

    assert (warm_up.kind, set(warm_up.images), warm_up.reason) == (FULL, ALL_IMAGES, "unmapped path")


def test_push_of_a_new_branch_warms_every_image_without_git(element_list: ElementList) -> None:
    runner = PushRunner(["docs/x.md"])

    warm_up = PushPlanner(runner, element_list).plan(ZEROS, "a" * 40)

    assert (warm_up.kind, set(warm_up.images)) == (FULL, ALL_IMAGES)
    assert warm_up.images == element_list.vocabulary.images
    assert "new branch" in warm_up.reason
    assert runner.commands == []


def test_push_with_an_unreachable_before_warms_every_image(element_list: ElementList) -> None:
    runner = PushRunner(["docs/x.md"], ancestor=False)

    warm_up = PushPlanner(runner, element_list).plan("b" * 40, "a" * 40)

    assert (warm_up.kind, set(warm_up.images)) == (FULL, ALL_IMAGES)
    assert "not an ancestor" in warm_up.reason
    assert len(runner.commands) == 1


def run_push_cli(runner: PushRunner, *options: str) -> tuple[int, list[str], str]:
    out = io.StringIO()
    err = io.StringIO()
    code = Application(io.StringIO(""), out, err, runner).run(
        ["--push", "b" * 40, "a" * 40, "--format", "github", *options]
    )
    return code, out.getvalue().splitlines(), err.getvalue()


def test_cli_push_mode_prints_images_and_no_check() -> None:
    code, lines, _ = run_push_cli(PushRunner(["services/web/src/a.ts"]))

    assert code == EXIT_OK
    assert lines == ["warmup=changed", "images=dev-web", "reason=images of the changed elements", "paths=1"]


def test_cli_push_mode_of_documentation_plans_no_image() -> None:
    code, lines, _ = run_push_cli(PushRunner(["docs/x.md"]))

    assert code == EXIT_OK
    assert lines[:2] == ["warmup=none", "images="]


def test_cli_push_mode_reports_a_git_failure() -> None:
    class FailingRunner(PushRunner):
        def run(self, command: Sequence[str]) -> list[str]:
            raise ChangedPathsError("git diff failed")

    code, lines, err = run_push_cli(FailingRunner([]))

    assert (code, lines) == (EXIT_ERROR, [])
    assert "git diff failed" in err


def test_cli_push_and_changed_from_exclude_each_other() -> None:
    with pytest.raises(SystemExit):
        Application(io.StringIO(""), io.StringIO(), io.StringIO(), PushRunner([])).run(
            ["--push", "b", "a", "--changed-from", "-"]
        )


def test_subprocess_runner_succeeds_by_exit_code() -> None:
    class Result:
        def __init__(self, returncode: int) -> None:
            self.returncode = returncode

    assert SubprocessRunner(lambda *_, **__: Result(0)).succeeds(["git", "x"]) is True
    assert SubprocessRunner(lambda *_, **__: Result(1)).succeeds(["git", "x"]) is False


def git_head(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not in the toolchain image")
def test_push_on_a_temporary_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, element_list: ElementList
) -> None:
    run_git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("1")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-qm", "base")
    before = git_head(tmp_path)
    (tmp_path / "Makefile").write_text("1")
    run_git(tmp_path, "add", ".")
    run_git(tmp_path, "commit", "-qm", "work")
    after = git_head(tmp_path)
    run_git(tmp_path, "checkout", "-q", "-b", "rewritten", before)
    run_git(tmp_path, "commit", "-q", "--allow-empty", "-m", "forced")
    forced = git_head(tmp_path)
    monkeypatch.chdir(tmp_path)
    planner = PushPlanner(SubprocessRunner(subprocess.run), element_list)

    assert planner.plan(before, after).kind == NONE
    assert planner.plan(forced, after).kind == FULL
    assert planner.plan("f" * 40, after).kind == FULL
