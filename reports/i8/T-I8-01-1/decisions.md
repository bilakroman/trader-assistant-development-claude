# Decisions T-I8-01-1
2026-12-12 14:38 worktree from origin/integration/i8 (d7ac7e0); brief names no other base.
2026-12-12 14:40 stack commands that start or remove whole stacks (up, test-up, integration*, clean-test, infra-check, acceptance runs) are described by reading: brief forbids `make up`, clean-test would remove other agents' projects, common brief forbids acceptance-dev.
2026-12-12 14:42 usage, load-collector, secrets and set-password checked on throwaway files and directories, so that no shared state or host setting changes.
2026-12-12 14:44 dev stack checked with SERVICES=web (covers prebuild of gateway and web); dev password set only into a throwaway DEV_SECRETS_DIR so that the lead's dev password stays.
2026-12-12 14:50 Makefile help comments left unchanged: none found wrong.
2026-12-12 14:52 tool judged unfit / unexpected result: none for waits (all commands short or run in the foreground).
