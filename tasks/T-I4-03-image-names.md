# T-I4-03 Explicit image names

Complexity: simple
Depends on: T-I4-01
Can run in parallel with: T-I4-02

## Goal

Every built service has a fixed image name; test projects stop creating
duplicate images.

## Allowed paths

`deploy/compose.yaml` (the `image:` lines of `gateway` and `strategy-execution`),
`tools/compose-check/**` (or wherever `make compose-check` lives), `Makefile`
(only if a target refers to the old generated names).

## Contracts

None change. `docs/design-i4.md` ("Image names").

## Deliverables

1. `image: trader-assistant/gateway:local` and
   `image: trader-assistant/strategy-execution:local`.
2. `make compose-check` fails when a service with `build:` has no `image:` or
   one outside `trader-assistant/*:local`; a unit test of the check covers
   both cases.
3. In the report: the images found on the host before the change (name,
   size), as input for the owner. Do not delete any of them.

## Verification

- `make compose-check` exits 0; on a temporary copy without the `image:` of
  `gateway` it exits non-zero (the real file is not changed for this).
- `docker compose config` of the working project and of `ta-test` resolve the
  same image names.
- `make test` of the compose check exits 0.
