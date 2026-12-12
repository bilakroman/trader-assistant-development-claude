# govulncheck

The image with `govulncheck` compiled once (version pinned in the `Makefile`). It is the first scan of `make audit`
and runs on `services/market-data`.

## make audit

Use it to check the lock files for known vulnerabilities (CI runs it on pull requests and only warns). Scans, in
order: `govulncheck` (market-data), `pip-audit` (the hash-locked requirement files), `npm audit` (`gateway`, `web`,
level high and above), `composer audit` (each `composer.lock`).

Result: the report of each scanner on stdout; no file. Exit 0 with no finding. The first scanner with a finding ends
the run, so **the later scans do not run**; `make` exits 2 and `Error <n>` names the scanner's code (govulncheck: 3).
It needs network access to the advisory databases.

Background: yes (about 40 s with the images present, longer on the first run).
