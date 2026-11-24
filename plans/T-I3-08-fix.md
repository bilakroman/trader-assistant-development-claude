# Plan T-I3-08-fix
Agent: worker (T-I3-08-fix)   Branch: task/T-I3-08-fix from integration/i3 (247ecf5)

## Context collected
- reports/T-I3-07.md and change-requests/CR-T-I3-07-1.md (branch task/T-I3-07), contracts streams.md rules 8-9, ws-protocol.md "Rewind", design-i3.md web rule 6, acceptance-i3.md AC-I3-08/09, NC-I3-01.

## Steps
- [ ] 1. Gateway: CANDLE_SOURCES = contract enum (synthetic, provider, histdata) + unit test
- [ ] 2. Makefile: CR-T-I3-07-1 option 1 (acceptance-regression-run)
- [ ] 3. Makefile: `make up` runs wait-ready.sh also when `up -d` fails, exits non-zero (NC-I3-01)
- [ ] 4. Web: find why the page does not follow a rewind; fix + unit tests
- [ ] 5. Unit tests, lint (gateway, web), compose-check
- [ ] 6. End-to-end in ta-test-08f (replay): rewind and NC-I3-01
- [ ] 7. Report, PR into integration/i3

## Deviations
none yet
