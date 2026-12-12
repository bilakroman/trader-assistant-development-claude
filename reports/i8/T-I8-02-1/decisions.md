2026-12-12 15:00 one helper tools/stack/secrets-root.sh gives the root to make, guards and runners; reason: one place, guards must not take it from the environment
2026-12-12 15:00 guards accept exactly one directory (dev: deploy/dev; test: deploy/test/<project>), not "inside"; reason: brief item 4, a symlink to prod is refused too
2026-12-12 15:00 the compose default stays the prod directory (../secrets/deploy/prod); reason: same behaviour as before for the owner's raw compose commands; every tool sets SECRETS_PATH
2026-12-12 15:00 acceptance container gets the secrets as a nested read-only mount at /run-data/secrets; reason: no change of check code
2026-12-12 15:00 asked main to add tests/acceptance/measure-check.sh to the write set; allowed by main
2026-12-12 15:00 deploy/secrets (old real files) is not masked in containers; reason: not part of secrets/, goes away when the owner allows the deletion; reported
2026-12-12 15:00 no acceptance set run; reason: brief does not name one; selftests and a manual mount check instead
2026-12-12 15:13 a tool judged unfit: none
