"""Checks judged after the finish of the system set, on the facts only: AC-I3-01 and AC-I4-02.

The runner (sets/system/ops.sh, `set_prepare` and `set_finish`) created the simulated working project before
the start, stopped the test project after the checks, started the working project again on its own secrets,
removed it, ran `make clean-test`, and collected the image lists and the resolved Compose configurations.
AC-I3-01 moved from the iteration 3 suite (checks/test_i3_infra.py).
"""

from __future__ import annotations

import json
import re

import pytest

from acceptance.hostfacts import HostFacts
from acceptance.jsontypes import JsonObject
from acceptance.portplan import PortPlan
from acceptance.stackfacts import StackInspection

LOOPBACK = "127.0.0.1"
TEST_PORT_OFFSET = 10000
WORKING_PORTS = {
    "web": 8080,
    "grafana": 3000,
    "alloy": 12201,
    "rabbitmq": 15672,
    "prometheus": 9090,
    "postgres": 5432,
    "redis": 6379,
    "kafka": 9094,
}
BUILT_IMAGE = re.compile(r"^trader-assistant/(?P<service>[a-z0-9-]+):local$")
# The names Compose gives the image of a built service without `image:`: <project>-<service>, for the test
# projects and the simulated working project of this run; for the working project trader-assistant-<service>
# (the toolchain images trader-assistant-dev-<unit>, -secrets, -contracts, ... are named by the Makefile).
TEST_PROJECT_IMAGE = re.compile(r"^(ta-test|ta-work-sim)[a-z0-9-]*:")
WORKING_PROJECT_PREFIX = "trader-assistant-"


class ImageList:
    """`docker images` as `<repository>:<tag> <id>` lines."""

    def __init__(self, text: str) -> None:
        """Parse the lines."""
        self.by_name = dict(line.split(" ", 1) for line in text.splitlines() if " " in line)

    def project_images_new_since(self, before: ImageList, services: set[str]) -> list[str]:
        """Images named after a project (of these services) that are new or name another image now."""
        return sorted(
            name
            for name, image_id in self.by_name.items()
            if self._named_after_a_project(name, services) and before.by_name.get(name) != image_id
        )

    @staticmethod
    def _named_after_a_project(name: str, services: set[str]) -> bool:
        if TEST_PROJECT_IMAGE.match(name):
            return True
        repository = name.split(":", 1)[0]
        return (
            repository.startswith(WORKING_PROJECT_PREFIX)
            and repository[len(WORKING_PROJECT_PREFIX) :] in services
        )


class BuiltServices:
    """The services with `build:` of a resolved Compose configuration and their image names."""

    def __init__(self, config: JsonObject) -> None:
        """Read the services."""
        services: JsonObject = config["services"]
        self.images = {
            name: str(service.get("image", "")) for name, service in services.items() if "build" in service
        }


@pytest.mark.kind("prod")
def test_AC_I4_02_image_names_shared_by_the_projects(host_facts: HostFacts) -> None:
    """Built services name trader-assistant/<service>:local in both projects; no project-named image."""
    working = BuiltServices(host_facts.json("config-working.json"))
    test = BuiltServices(host_facts.json("config-test.json"))
    assert working.images, "the working configuration has no built service"
    for name, image in working.images.items():
        match = BUILT_IMAGE.match(image)
        assert match is not None and match.group("service") == name, f"{name}: image {image!r}"
    assert test.images == working.images, f"image names differ: {test.images} != {working.images}"
    before = ImageList(host_facts.text("images-before.txt"))
    after = ImageList(host_facts.text("images-after.txt"))
    created = after.project_images_new_since(before, set(working.images))
    assert not created, f"images named after a project were created by the run: {created}"
    check = host_facts.operation("compose-check-without-gateway-image")
    assert check.exit_code != 0, "make compose-check passed on a copy without the image of gateway"
    output = host_facts.text("compose-check-without-gateway-image.log")
    assert "gateway" in output and "image" in output, (
        f"compose-check did not name the image of gateway:\n{output}"
    )


@pytest.mark.kind("prod")
def test_AC_I3_01_test_project_never_touches_the_working_project(host_facts: HostFacts) -> None:
    """A test project never touches the working project; test ports are working ports + 10000; clean-test."""
    init = json.loads(host_facts.text("test-init-exit.json"))
    assert init == {"kafka-init": 0, "rabbitmq-init": 0}, f"init containers of the test project: {init}"
    before, after = host_facts.text("work-volumes-before.txt"), host_facts.text("work-volumes-after-test.txt")
    assert before.strip() and before == after, (
        f"the volumes of the working project changed:\n{before}\n--- after ---\n{after}"
    )
    working = json.loads(host_facts.text("work-up-init-exit.json"))
    assert working == {"kafka-init": 0}, f"a later make up of the working project: {working}"
    assert host_facts.operation("work-up").exit_code == 0, (
        "make up of the working project did not reach ready"
    )
    plan = PortPlan.from_environment()
    assert set(plan.by_service) == set(WORKING_PORTS), (
        f"published ports of the test project: {plan.by_service}"
    )
    for service, port in plan.by_service.items():
        assert int(port) == WORKING_PORTS[service] + TEST_PORT_OFFSET, (
            f"{service}: {port} against {WORKING_PORTS[service]}"
        )
    inspection = StackInspection(host_facts.json("inspect-replay.json"))
    for service, container in inspection.containers.items():
        assert all(host_ip == LOOPBACK for host_ip, _ in container.published_ports), (
            f"{service}: {container.published_ports}"
        )
    foreign = host_facts.text("foreign-test-projects.txt").split()
    assert not foreign, f"make clean-test was not run: test projects of others exist: {foreign}"
    assert host_facts.operation("clean-test").exit_code == 0, "make clean-test failed"
    left = host_facts.text("after-clean-test.txt").splitlines()
    assert not [line for line in left if line.startswith("ta-test")], f"ta-test objects remain: {left}"
    assert host_facts.text("other-before-clean-test.txt") == host_facts.text("other-after-clean-test.txt"), (
        "make clean-test removed objects of other projects"
    )
