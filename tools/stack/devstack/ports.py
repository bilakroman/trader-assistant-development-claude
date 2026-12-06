"""The host ports of the dev project: the working ports plus one offset (design-i6.md, TD-6 (a) 1)."""

from dataclasses import dataclass

# The Linux range of outgoing (ephemeral) ports starts here; no published port may be in it.
EPHEMERAL_PORT_START = 32768


class PortPlanError(ValueError):
    """The offsets give a port that is not allowed."""


@dataclass(frozen=True)
class HostPort:
    """One host port variable of the stack and its working value."""

    variable: str
    working_port: int

    @classmethod
    def parse(cls, entry: str) -> "HostPort":
        """Read `NAME:PORT`, as in HOST_PORT_DEFAULTS of tools/stack/test-stack.mk."""
        variable, separator, port = entry.partition(":")
        if not separator or not variable or not port.isdigit():
            raise PortPlanError(f"malformed port entry '{entry}': expected NAME:PORT")
        return cls(variable, int(port))


class PortPlan:
    """The dev ports: each working port plus the dev offset, checked against the working and test ports."""

    def __init__(self, ports: list[HostPort], dev_offset: int, test_offset: int) -> None:
        """Validate the plan; raise PortPlanError on the first port that is not allowed."""
        if dev_offset in (0, test_offset):
            raise PortPlanError(f"the dev offset {dev_offset} must differ from 0 and from the test offset")
        self._ports = tuple(ports)
        self._dev_offset = dev_offset
        taken = {port.working_port for port in ports} | {port.working_port + test_offset for port in ports}
        for port in ports:
            self._check(port, taken)

    def _check(self, port: HostPort, taken: set[int]) -> None:
        dev_port = port.working_port + self._dev_offset
        if dev_port >= EPHEMERAL_PORT_START:
            raise PortPlanError(f"{port.variable}: dev port {dev_port} is not below {EPHEMERAL_PORT_START}")
        if dev_port in taken:
            raise PortPlanError(f"{port.variable}: dev port {dev_port} equals a working or a test port")

    def assignments(self) -> list[str]:
        """Return the `NAME=PORT` assignments of the dev project, in the order of the entries."""
        return [f"{port.variable}={port.working_port + self._dev_offset}" for port in self._ports]
