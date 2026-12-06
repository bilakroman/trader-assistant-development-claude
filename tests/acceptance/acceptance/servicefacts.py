"""The facts and rules of one service's isolation: user, secrets, Docker socket (AC-I2-14, AC-I6-13).

The runner on the host writes one fact document per container (`sets/common/ops.sh`, `collect-service-facts`);
the rules here judge it without Docker, so the selftest can run them on recorded documents.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from acceptance.jsontypes import JsonObject
from acceptance.stackfacts import ContainerView, ProcessList

# A shorter value is no secret worth searching for: it would match unrelated text (a port, a flag).
MIN_SECRET_LENGTH = 8
USER_ID_PATTERN_SEPARATOR = ":"
ROOT_USER_ID = 0


@dataclass(frozen=True)
class ServiceFacts:
    """What the runner recorded about one container: inspection, processes, image configuration, history."""

    service: str
    container: ContainerView
    top: str
    image_environment: Sequence[str]
    image_history: str

    @classmethod
    def from_document(cls, document: JsonObject) -> ServiceFacts:
        """Read a fact document written by `collect-service-facts`."""
        service = str(document["service"])
        return cls(
            service=service,
            container=ContainerView(service, document["inspect"]),
            top=str(document["top"]),
            image_environment=[str(entry) for entry in document["image"]["Config"].get("Env") or []],
            image_history=str(document["history"]),
        )

    @property
    def container_environment(self) -> list[str]:
        """The `KEY=value` entries of the container's environment."""
        return [str(entry) for entry in self.container.document["Config"].get("Env") or []]


class SecretValues:
    """The values of the throwaway secret files of a run."""

    def __init__(self, values: Iterable[str]) -> None:
        """Keep the values long enough to be searched for."""
        self._values = [
            value for value in (item.strip() for item in values) if len(value) >= MIN_SECRET_LENGTH
        ]

    def found_in(self, text: str) -> bool:
        """Whether any secret value appears in text."""
        return any(value in text for value in self._values)

    def __len__(self) -> int:
        """The number of values that are searched for."""
        return len(self._values)


class ServiceIsolationRules:
    """The three rules of AC-I2-14 that concern one service; each returns the violations it finds."""

    def __init__(self, secrets: SecretValues) -> None:
        """Use the secrets of the run for the secret rule."""
        self._secrets = secrets

    def user_violations(self, facts: ServiceFacts) -> list[str]:
        """Root processes of a running container, or a configured user that is not a non-zero numeric id."""
        container = facts.container
        if not container.running:
            return self._configured_user_violations(facts)
        rows = ProcessList(facts.top).rows
        if not rows:
            return [f"{facts.service}: no process list"]
        violations = [
            f"{facts.service}: root process {row.command} (pid {row.pid})"
            for row in rows
            if row.uid == ROOT_USER_ID
        ]
        if not any(row.pid == container.main_process_id for row in rows):
            violations.append(f"{facts.service}: main process {container.main_process_id} is not listed")
        return violations

    def secret_violations(self, facts: ServiceFacts) -> list[str]:
        """Secret values in the container environment, the image environment or the image history."""
        places = {
            "container environment": "\n".join(facts.container_environment),
            "image environment": "\n".join(facts.image_environment),
            "image history": facts.image_history,
        }
        return [
            f"{facts.service}: a secret value is in the {place}"
            for place, text in places.items()
            if self._secrets.found_in(text)
        ]

    def socket_violations(self, facts: ServiceFacts) -> list[str]:
        """A mount or bind of the Docker socket."""
        return [f"{facts.service}: mounts the Docker socket"] if facts.container.mounts_docker_socket else []

    @staticmethod
    def _configured_user_violations(facts: ServiceFacts) -> list[str]:
        user = facts.container.configured_user
        identifier = user.split(USER_ID_PATTERN_SEPARATOR, 1)[0]
        if identifier.isdigit() and int(identifier) != ROOT_USER_ID:
            return []
        return [f"{facts.service}: configured user {user!r} is not a non-zero numeric id"]
