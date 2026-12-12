# compose-check

Checks the rendered Compose configuration (`docker compose config --format json`) against the table of containers: limits, networks, ports, health checks, hardening, derived names and image names. Run with `make compose-check`.

## Modes

- Whole stack (default): every rule for every service.
- One service: `make compose-check SERVICE=<name>` (`--service <name>` of the module). Only the rules of that service run; a problem of another service never fails it. An unknown name exits 2 and lists the services.

Exit codes: 0 conforming, 1 violations, 2 unknown service.

## The sum of the memory limits

The sum of the memory limits is not checked. The limits are calculated from the budget, not the budget from them; the agent who changes a limit checks the total by the table of the containers and tells the owner if the budget is exceeded (D-083 item 7).

## Result and background use

`compose-check: ok`, or one line per violation, on stdout; no file. Through `make` a non-zero code appears as
`Error <n>` and `make` exits 2. It is short: no background needed.
