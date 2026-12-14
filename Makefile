# Single entry point for every routine command. Every target runs in containers;
# the host needs only Docker with Compose, make and git.

SHELL := /bin/bash
.DEFAULT_GOAL := help

PROJECT ?= $(or $(COMPOSE_PROJECT_NAME),trader-assistant)
# deploy/.env is the working stack's local configuration; test runs set LOCAL_ENV_FILE to nothing (tools/stack/test-stack.mk).
LOCAL_ENV_FILE ?= deploy/.env
ENV_FILES := --env-file deploy/.env.example $(if $(wildcard $(LOCAL_ENV_FILE)),--env-file $(LOCAL_ENV_FILE))
export COMPOSE = docker compose -p $(PROJECT) -f deploy/compose.yaml $(ENV_FILES)
# The texts of `make owner-message` and `make agent-log` are free text: make must not expand them for the environment of
# any command.
unexport LABEL TEXT LOG AUTHOR
# Every secret used in the work lives under `secrets/` of the main working copy (docs/design-i8.md, "Secrets"): the same
# directory from every working copy. `secrets/deploy/prod` is the working stack's.
SECRETS_ROOT := $(shell tools/stack/secrets-root.sh)
$(if $(SECRETS_ROOT),,$(error cannot find the secrets directory: not a git working copy))
# Containers that mount the whole working copy at /repo get an empty directory in place of its secrets/ (NC-I8-02).
SECRETS_MASK = $(if $(wildcard $(CURDIR)/secrets),--tmpfs /repo/secrets)
# Directory of the secret files, as an absolute path for Compose and for the containers that mount it.
export SECRETS_PATH = $(abspath $(SECRETS_DIR))
# The host directory with the histdata CSV files: the environment or the command line wins over deploy/.env (empty when unset).
HISTDATA_DIR ?= $(shell sed -n 's/^HISTDATA_DIR=//p' /dev/null $(wildcard $(LOCAL_ENV_FILE)) | tail -n 1)
export HISTDATA_DIR
# The instrument of the stack, for the targets that act on its stored candles.
MARKET_INSTRUMENT ?= $(shell sed -n 's/^MARKET_INSTRUMENT=//p' /dev/null deploy/.env.example $(wildcard $(LOCAL_ENV_FILE)) | tail -n 1)
NETWORK := $(PROJECT)_backend
WAIT_TIMEOUT_S ?= 300
# After a failed `docker compose up -d` the wait script only looks for the cause, so it does not wait long.
FAILED_UP_WAIT_S ?= 5
# Images are built one at a time: the target laptop has two or three cores.
export COMPOSE_PARALLEL_LIMIT ?= 1

PYTHON_IMAGE := python:3.12.16-slim
SERVICES := market-data strategy-execution gateway web strategy-outcomes strategy-management
# Directories with a dev/ toolchain: the services and the tools.
DEV_UNITS := $(SERVICES) tools
# Tool containers (lint, test, audit) get at most DEV_CPUS cores, so one heavy job cannot saturate the 2-3 core target.
DEV_CPUS ?= 2
DEV_USER := --user $(shell id -u):$(shell id -g) -e HOME=/tmp --cpus $(DEV_CPUS)

# Per-unit toolchain convention (see the "Toolchain convention" section of each service README): the target `dev` of
# services/<service>/Dockerfile (tools: tools/dev/Dockerfile) builds the toolchain image with <unit>/ as build context;
# <unit>/dev/<script>.sh runs inside it with <unit>/ mounted at /work. A unit without the script has nothing to do.
# The contract set is mounted read-only at /contracts so tests can validate against the authoritative schemas.
# $(1) unit, $(2) script (lint|test|integration), $(3) extra `docker run` flags.
define RUN_DEV
	@if [ -f $(dir_of_$(1))/dev/$(2).sh ]; then \
	  echo "== $(1): $(2)"; \
	  $(call ENSURE_IMAGE,dev-$(1)) && \
	  docker run --rm $(DEV_USER) -v $(CURDIR)/$(dir_of_$(1)):/work -v $(CURDIR)/contracts:/contracts:ro -w /work $(3) trader-assistant-dev-$(1):local sh dev/$(2).sh; \
	else echo "== $(1): nothing to do ($(2))"; fi
endef
$(foreach s,$(SERVICES),$(eval dir_of_$(s) := services/$(s)))
dir_of_tools := tools

include tools/stack/test-stack.mk
include tools/stack/dev-stack.mk

.PHONY: dev-up dev-apply dev-status dev-down dev-leave dev-clean dev-set-password agent-status agent-status-watch ci-wait wait-for wait-sweep usage-statusline-install usage-check usage-wait-stop usage-wait-resume load-collector-start load-collector-stop load-collector-status load-wait-critical owner-message agent-log run-times ci-times ci-image-names ci-cache-report ci-cache-clean integration-replay replay-flow-run import-histdata replay-reset integration-run outage-run acceptance-image acceptance-plan acceptance-set acceptance-dev acceptance-system acceptance-all acceptance-selftest acceptance-catalog acceptance-measure secrets secrets-image set-password check-secrets compose-check audit admin-info admin-tools-up admin-tools-down infra-check help up down clean contracts lint test integration acceptance measure boundaries $(addprefix boundaries-,$(SERVICES)) elements-plan outage-strategy-execution $(addprefix lint-,$(DEV_UNITS)) $(addprefix test-,$(DEV_UNITS)) $(addprefix integration-,$(SERVICES))

help: ## Show this help
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-24s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

up: check-secrets ## Build images, start all containers, wait up to 300 s for readiness
	$(COMPOSE) build
	@# When `up -d` fails (market-data exits 2 in replay mode with nothing imported, NC-I3-01) the wait script still
	@# runs, with a short timeout, so that it can name the cause; make then exits non-zero either way.
	@if $(COMPOSE) up -d; then \
	  WAIT_TIMEOUT_S=$(WAIT_TIMEOUT_S) deploy/wait-ready.sh; \
	else \
	  WAIT_TIMEOUT_S=$(FAILED_UP_WAIT_S) deploy/wait-ready.sh; \
	  echo "make up: docker compose up -d failed; see the message above" >&2; \
	  exit 1; \
	fi

down: ## Stop and remove containers and the network of this project
	$(COMPOSE) down --remove-orphans

clean: ## Like down, and also remove the volumes of this project (and of no other project)
	$(COMPOSE) down --remove-orphans --volumes

# Loads the CSV files of HISTDATA_DIR (read-only mount) into the imported candles of the project. Flags: HISTDATA_INSTRUMENTS
# (comma-separated) and IMPORT_ARGS (for example --replace). A refused import (replay of the instrument running) fails the target.
import-histdata: check-secrets ## Import the histdata CSV files of HISTDATA_DIR into PostgreSQL (HISTDATA_INSTRUMENTS, IMPORT_ARGS)
	@if [ -z "$(HISTDATA_DIR)" ]; then echo "HISTDATA_DIR is not set: name the host directory with the <INSTRUMENT>_M1_utc.csv files, for example 'make import-histdata HISTDATA_DIR=/path/to/histdata'" >&2; exit 1; fi
	@if [ ! -d "$(HISTDATA_DIR)" ]; then echo "HISTDATA_DIR '$(HISTDATA_DIR)' is not a directory" >&2; exit 1; fi
	@export HISTDATA_DIR="$(abspath $(HISTDATA_DIR))"; $(COMPOSE) build market-data && $(COMPOSE) --profile tools run --rm market-data-import $(IMPORT_ARGS)

# The unix socket of PostgreSQL trusts local connections, so the delete runs under the market-data account itself.
replay-reset: ## Delete the replayed candles (source histdata, MARKET_INSTRUMENT); refuses while market-data runs
	@if $(COMPOSE) ps --status running --services | grep -qx market-data; then echo "market-data is running: stop it first (make down, or stop the market-data container)" >&2; exit 1; fi
	@$(COMPOSE) up -d --wait postgres
	@echo "DELETE FROM candles WHERE source = 'histdata' AND instrument = :'instrument';" | \
	  $(COMPOSE) exec -T postgres psql -v ON_ERROR_STOP=1 -U market_data -d market_data -v instrument=$(MARKET_INSTRUMENT) -f -

contracts: ## Validate the contract set (contracts/validate.py)
	@$(call ENSURE_IMAGE,contracts)
	docker run --rm -v $(CURDIR)/contracts:/contracts:ro -w /contracts $(CONTRACTS_IMAGE) python validate.py

BOUNDARIES_RUN = docker run --rm $(DEV_USER) -v $(CURDIR):/repo:ro $(SECRETS_MASK) -w /repo -e PYTHONDONTWRITEBYTECODE=1 \
  -e PYTHONPATH=tools/check-boundaries $(PYTHON_IMAGE) python -m boundaries

$(addprefix boundaries-,$(SERVICES)): boundaries-%:
	@$(BOUNDARIES_RUN) services/$*

# Any other name is an error: the services are listed and the exit code is 2.
boundaries-%:
	@echo "unknown service '$*'; services: $(SERVICES)" >&2; exit 2

boundaries: ## Run tools/check-boundaries on all services (the per-service targets in turn, one total)
	@total=0; violations=0; \
	for service in $(SERVICES); do \
	  line="$$($(MAKE) --no-print-directory boundaries-$$service)" || { echo "$$line"; exit 1; }; \
	  echo "$$line"; \
	  total=$$((total + $$(echo "$$line" | sed -E 's/.*: ([0-9]+) service.*/\1/'))); \
	  violations=$$((violations + $$(echo "$$line" | sed -E 's/.*, ([0-9]+) violation.*/\1/'))); \
	done; \
	echo "check-boundaries: $$total service(s), $$violations violation(s)"

lint: $(addprefix lint-,$(DEV_UNITS)) boundaries ## Formatters and linters of all services and tools, plus check-boundaries

test: $(addprefix test-,$(DEV_UNITS)) ## Unit tests of all services and tools (no broker needed)

# The strategy-management integration test reads the status queue that strategy-management-worker consumes and the command
# queue that strategy-execution consumes. Both containers are therefore stopped for that last step and started again
# afterwards (also when a test fails); the exit status of the tests is kept. The strategy-execution test needs the live
# market-data feed, so market-data keeps running.
QUEUE_CONSUMERS := strategy-management-worker strategy-execution
integration: ## Start the ta-test stack if needed and run the integration and smoke tests against it
	$(call TEST_RUN,test-stack-up integration-run)

integration-run:
	@$(COMPOSE) ps --status running --services | grep -qx kafka || { echo "kafka is not running: run 'make up' first" >&2; exit 1; }
	@$(MAKE) $(addprefix integration-,$(filter-out strategy-management,$(SERVICES))) || exit $$?; \
	running=$$($(COMPOSE) ps --status running --services | grep -x $(addprefix -e ,$(QUEUE_CONSUMERS)) | tr '\n' ' '); \
	if [ -n "$$running" ]; then $(COMPOSE) stop $$running; fi; \
	$(MAKE) integration-strategy-management; status=$$?; \
	if [ -n "$$running" ]; then $(COMPOSE) start $$running; fi; \
	exit $$status

$(addprefix lint-,$(DEV_UNITS)): lint-%:
	$(call RUN_DEV,$*,lint,)

$(addprefix test-,$(DEV_UNITS)): test-%:
	$(call RUN_DEV,$*,test,)

# The integration tests of these services use the real service accounts: the secret files are mounted read-only, as in the container.
INTEGRATION_FLAGS_gateway = -v $(SECRETS_PATH):/run/secrets:ro
INTEGRATION_FLAGS_market-data = -v $(SECRETS_PATH):/run/secrets:ro
INTEGRATION_FLAGS_strategy-outcomes = -v $(SECRETS_PATH):/run/secrets:ro
INTEGRATION_FLAGS_strategy-execution = -v $(SECRETS_PATH):/run/secrets:ro $(OUTAGE_FLAGS)
INTEGRATION_FLAGS_strategy-management = -v $(SECRETS_PATH):/run/secrets:ro

# The per-service targets run against the project given by PROJECT and refuse the working one (tools/stack/guard.sh).
$(addprefix integration-,$(SERVICES)): integration-%:
	@tools/stack/guard.sh $(PROJECT) $(SECRETS_DIR)
	@$(COMPOSE) ps --status running --services | grep -qx kafka || { echo "kafka is not running: run 'make up' first" >&2; exit 1; }
	$(call RUN_DEV,$*,integration,--network $(NETWORK) -e KAFKA_BOOTSTRAP=kafka:9092 $(INTEGRATION_FLAGS_$*))

# T-I3-06: the stack in replay mode on the fixture files of tests/integration/fixtures, one run of each demo strategy to the end of the data.
REPLAY_FLOW_RATE ?= 20
integration-replay: ## Start a replay-mode ta-test stack on the integration fixtures and drive a run of every demo strategy
	$(call TEST_RUN,replay-flow-run)

replay-flow-run: test-secrets
	@export MARKET_DATA_MODE=replay REPLAY_CANDLES_PER_SECOND=$(REPLAY_FLOW_RATE) && \
	$(COMPOSE) stop market-data && \
	$(MAKE) --no-print-directory import-histdata HISTDATA_DIR=tests/integration/fixtures && \
	$(MAKE) --no-print-directory up && \
	NETWORK=$(NETWORK) tests/integration/replay-flow.sh

# NC-I2-07 at service level: the host stops RabbitMQ between the two phases of the strategy-execution outage test (a test
# container has no Docker access). Needs `make up`. The state directory is a small temporary directory under /tmp.
outage-strategy-execution: ## Stop RabbitMQ for 5 s after run.start in the ta-test stack and check that the executor survives
	$(call TEST_RUN,test-stack-up outage-run)

outage-run:
	@set -e; state=$$(mktemp -d); chmod 777 $$state; \
	$(MAKE) --no-print-directory integration-strategy-execution OUTAGE_FLAGS="-e OUTAGE_PHASE=prepare -e OUTAGE_DIR=/outage -v $$state:/outage"; \
	$(COMPOSE) stop rabbitmq; sleep 5; $(COMPOSE) start rabbitmq; \
	$(MAKE) --no-print-directory integration-strategy-execution OUTAGE_FLAGS="-e OUTAGE_PHASE=verify -e OUTAGE_DIR=/outage -v $$state:/outage"

# --- Acceptance sets (docs/design-i4.md, "Acceptance suite: sets") -------------------------------------------------------
# Every set runs in its own project (ta-test-<set>, the system set in ta-test) on throwaway secrets and removes it on exit.
# The selection compares with BASE (default origin/main; on a task branch the branch it was cut from).
BASE ?= origin/main
SET ?=
ACCEPTANCE_IMAGE := trader-assistant/acceptance:local
ALL_ACCEPTANCE_SETS := market-data strategy-execution strategy-management strategy-outcomes gateway web system
# A container of the acceptance image without network and without a stack; the repository is mounted read-only.
ACCEPTANCE_TOOL = docker run --rm -i --network none $(DEV_USER) -e PYTHONDONTWRITEBYTECODE=1 -e DOCS_DIR=/repo/docs -e PYTHONPATH=/repo/tools/elements \
  -v $(CURDIR):/repo:ro $(SECRETS_MASK) -w /repo/tests/acceptance $(ACCEPTANCE_IMAGE)
# The changed paths of the working copy against BASE: committed since the merge base, uncommitted, untracked.
ACCEPTANCE_CHANGES = { git diff --name-only $(BASE)...HEAD && git diff --name-only HEAD && git ls-files --others --exclude-standard; }

acceptance-image:
	@docker build -q -t $(ACCEPTANCE_IMAGE) tests/acceptance >/dev/null

acceptance: acceptance-image ## Run the acceptance sets the selection gives for the change against BASE (default origin/main)
	@changes="$$($(ACCEPTANCE_CHANGES))" || { echo "cannot compare with $(BASE)" >&2; exit 2; }; \
	printf '%s\n' "$$changes" | $(ACCEPTANCE_TOOL) python select.py plan --base $(BASE) --changed-from - || exit 2; \
	sets="$$(printf '%s\n' "$$changes" | $(ACCEPTANCE_TOOL) python select.py sets --base $(BASE) --changed-from -)" || exit 2; \
	if [ -z "$$sets" ]; then exit 0; fi; \
	tests/acceptance/run-sets.sh $$sets

elements-plan: ## Print the checks, images and sets the change against BASE needs, from tools/elements/elements.toml; runs nothing
	@tools/elements/elements --base $(BASE)

acceptance-plan: acceptance-image ## Print the acceptance sets the change against BASE needs and why; runs nothing
	@changes="$$($(ACCEPTANCE_CHANGES))" || { echo "cannot compare with $(BASE)" >&2; exit 2; }; \
	printf '%s\n' "$$changes" | $(ACCEPTANCE_TOOL) python select.py plan --base $(BASE) --changed-from -

acceptance-set: ## Run one acceptance set: make acceptance-set SET=<market-data|...|web|system>
	@tests/acceptance/run-set.sh $(SET)

acceptance-dev: ## Dev run of one service on its permanent dev image (kinds behaviour, dev): make acceptance-dev SERVICE=<service>
	@tests/acceptance/run-set.sh --dev $(SERVICE)

acceptance-system: ## Run the system set (the whole stack in ta-test on the test ports)
	@tests/acceptance/run-set.sh system

acceptance-all: ## Run every service set, then the system set; report all, with their durations
	@tests/acceptance/run-sets.sh $(ALL_ACCEPTANCE_SETS)

acceptance-selftest: acceptance-image ## Selection and catalog self-check (no stack), then the plan of the working copy
	@$(ACCEPTANCE_TOOL) sh -c 'python -m pytest -p no:cacheprovider --confcutdir=selftest -o addopts= -q selftest && python -m acceptance.setcatalog check'
	@echo "== selection of the working copy (as make acceptance-plan BASE=$(BASE))"
	@$(MAKE) --no-print-directory acceptance-plan BASE=$(BASE)

acceptance-measure: acceptance-image ## AC-I2-15 at the gate: make measure of PROJECT's stack (a run active >= 10 min), judged
	@PROJECT=$(PROJECT) tests/acceptance/measure-check.sh

acceptance-catalog: acceptance-image ## Regenerate the Tests column of tests/acceptance/CATALOG.md from the code
	@docker run --rm --network none $(DEV_USER) -e PYTHONDONTWRITEBYTECODE=1 -v $(CURDIR):/repo $(SECRETS_MASK) -w /repo/tests/acceptance \
	  $(ACCEPTANCE_IMAGE) python -m acceptance.setcatalog write /repo/docs

agent-status: ## Read-only status of the Claude Code agents: states, background tasks, plans, stuck work (ARGS=--line)
	@tools/agent-status/agent-status $(ARGS)

# tools/ci-wait/ci-wait.sh waits until the CI run of the pull request's head exists, then watches its checks (D-071).
# The target carries its own timeout (the watch itself has none), so it is run as is: no outer `timeout`, and no pipe
# such as `| tail`, which would replace its exit code with the pipe's (D-072). Exit 124: CI_WAIT_TIMEOUT passed.
CI_WAIT_INTERVAL ?= 5
CI_WAIT_TIMEOUT ?= 3600
ci-wait: ## Wait for the CI of pull request PR (default: current branch's), check every CI_WAIT_INTERVAL s (5), give up after CI_WAIT_TIMEOUT s (3600, exit 124); prints the result
	@CI_WAIT_INTERVAL=$(CI_WAIT_INTERVAL) timeout $(CI_WAIT_TIMEOUT) tools/ci-wait/ci-wait.sh $(PR)

# tools/usage-limit: the five-hour usage limit of the account (D-042). The status line of every Claude Code session
# writes the limits to a shared file; the lead's commands below only read it and use no model tokens while they wait.
# Each wait carries its own outer timeout, so a hang ends as a failure (D-071); run the targets as they are: no outer
# `timeout` and no pipe such as `| tail`, which would replace their exit codes (D-072).
USAGE_LIMIT := tools/usage-limit/usage-limit
usage-statusline-install: ## Install the usage status line for the current user (refreshed every 60 s); once per machine
	@$(USAGE_LIMIT) install

usage-check: ## Five-hour usage level; exit 0 normal, 3 hold heavy work (>= 85 %), 4 pause (>= 90 %), 1 no fresh data
	@$(USAGE_LIMIT) check

usage-wait-stop: ## Run in the background: ends with 0 at >= 90 % of the five-hour limit, 3 after 6 h without it (start again)
	@timeout 22200 $(USAGE_LIMIT) wait-stop

usage-wait-resume: ## Run in the background after a pause: ends with 0 five minutes after the five-hour window resets
	@timeout 20400 $(USAGE_LIMIT) wait-resume

# tools/load-monitor: host load of the development machine (D-082). The collector runs detached in the user session (not a
# system service) and appends a row every 15 s to a CSV file in LOAD_MONITOR_DIR; the monitor ends once, with the first
# critical signal. Run load-wait-critical as it is, like usage-wait-stop: no outer `timeout`, no pipe (D-072).
LOAD_MONITOR := tools/load-monitor/load-monitor
load-collector-start: ## Start the load collector detached (one instance; a second start does nothing); prints a cleanup request for old files
	@$(LOAD_MONITOR) start

load-collector-stop: ## Stop the load collector
	@$(LOAD_MONITOR) stop

load-collector-status: ## Show whether the load collector runs, its newest file and any cleanup request
	@$(LOAD_MONITOR) status

load-wait-critical: ## Run in the background: ends with 0 on critical load (D-082), 1 error, 3 after 6 h without it, 4 collector stopped
	@timeout 22200 $(LOAD_MONITOR) wait-critical

# tools/owner-message: one message to the owner by the Bot API of Telegram (D-102). LABEL and TEXT reach the tool in
# the environment and unexpanded, so quotes and `$$` in the text are sent as written; the token and the chat id are read
# by the tool from secrets/work and are never an argument.
OWNER_MESSAGE := tools/owner-message/owner-message
owner-message: export OWNER_MESSAGE_LABEL = $(value LABEL)
owner-message: export OWNER_MESSAGE_TEXT = $(value TEXT)
owner-message: ## Send one message to the owner: LABEL=Решение|Прерывание|Пауза TEXT="..."; 0 sent, 1 send failed, 2 refused, 3 no credentials
	@$(OWNER_MESSAGE)

# tools/agent-log: one entry of a decision or incident log (D-095, BL-6); the tool sets the time. LOG, AUTHOR and TEXT
# reach it in the environment and unexpanded; a relative LOG is taken from the main working copy.
AGENT_LOG := tools/agent-log/agent-log
agent-log: export AGENT_LOG_LOG = $(value LOG)
agent-log: export AGENT_LOG_AUTHOR = $(value AUTHOR)
agent-log: export AGENT_LOG_TEXT = $(value TEXT)
agent-log: ## Append one entry to a log with the time set by the command: LOG=<file> AUTHOR=<name> TEXT="..."; 0 written, 1 write failed, 2 refused
	@$(AGENT_LOG)

# tools/run-times: the time of runs by named blocks (TD-7). RUN is a run id, a path, latest, <set>:latest or list;
# COMPARE is a space-separated list of runs to compare with; LOAD=1 adds the host load and memory per block.
RUN_TIMES := tools/run-times/run-times
run-times: ## Time of a run by blocks: make run-times RUN=<id|path|latest|list> [COMPARE="<id> <id>"] [LOAD=1]
	@$(RUN_TIMES) $(RUN) $(if $(COMPARE),--compare $(COMPARE)) $(if $(LOAD),--load)

# The steps of a CI run as journal CSV (read-only query of GitHub); OUT=<dir> also writes <dir>/ci-<id>.csv without overwriting
# (the history of CI runs is ${RUN_HISTORY_DIR:-~/.claude/run-history}/ci/).
ci-times: ## Steps of a CI run as CSV: make ci-times RUN=<run id> [OUT=<dir>] [FROM_FILE=<json>]
	@$(if $(RUN),,$(error RUN=<CI run id> is required))$(RUN_TIMES) ci $(RUN) $(if $(OUT),--out $(OUT)) $(if $(FROM_FILE),--from-file $(FROM_FILE))

# tools/wait: one wait, one result line, detection of a wait without progress (T-I5-05; tools/wait/AGENT-RULES.md).
# Run the targets as they are: no outer `timeout` (WAIT_MAX_S is the tool's own safety time) and no pipe (D-072).
# make turns a non-zero exit into its own exit 2 ("Error N"): the result line is the authoritative result.
WAIT_FOR := tools/wait/wait-for
wait-for: ## One wait, one result: WAIT="pid N|file P|ci-run ID|container NAME|probe -- CMD" [RESULT_FILE=]; 0 done, 10 failed, 1 error, 5 stuck, 3 timeout
	@$(if $(WAIT),,$(error WAIT="<subcommand> <arguments>" is required; see tools/wait/README.md))$(WAIT_FOR) $(if $(RESULT_FILE),--result-file $(RESULT_FILE)) $(WAIT)

wait-sweep: ## Processes whose working directory is under DIR (never this tool or its ancestors); exit 6 when some; KILL=1 ends them by pid
	@$(if $(DIR),,$(error DIR=<directory> is required))$(WAIT_FOR) sweep $(DIR) $(if $(KILL),--kill)

AGENT_STATUS_INTERVAL ?= 30
agent-status-watch: ## agent-status refreshed every AGENT_STATUS_INTERVAL seconds (30) until Ctrl+C; same ARGS
	@watch -n $(AGENT_STATUS_INTERVAL) tools/agent-status/agent-status $(ARGS)

measure: ## Sample memory and CPU of the running containers and print a table
	tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v $(CURDIR)/tools/measure:/app:ro -w /app $(PYTHON_IMAGE) python -m measure

# --- Iteration 2: secrets, checks, administrator access ---------------------------------------------------------------

SECRETS_IMAGE := trader-assistant-secrets:local
SECRETS_DIR := $(SECRETS_ROOT)/deploy/prod
GOVULNCHECK_VERSION := v1.1.4
GOVULNCHECK_IMAGE := trader-assistant-govulncheck:local
# pip-audit itself is pinned, with hashes, in tools/pip-audit/requirements.txt (the helper image of the audit).
PIP_AUDIT_LOCK_FILES := services/strategy-execution/requirements.txt tools/secrets/requirements.txt \
  tools/contracts/requirements.txt tools/pip-audit/requirements.txt
NODE_IMAGE := node:22.23.5-bookworm-slim
GO_IMAGE := golang:1.26.11-bookworm
COMPOSER_IMAGE := composer:2.8.12
AUDIT_USER := --user $(shell id -u):$(shell id -g) -e HOME=/tmp --cpus $(DEV_CPUS)
# Passwords are typed into the container's standard input only; with a terminal they are hidden.
TTY_FLAG := $(shell [ -t 0 ] && echo -t)

secrets-image:
	@$(call ENSURE_IMAGE,secrets)

secrets: secrets-image ## Create every missing file in secrets/deploy/prod/ with a random value (never overwrites)
	@(umask 077 && mkdir -p $(SECRETS_DIR)) && chmod 700 $(SECRETS_DIR)
	@docker run --rm $(DEV_USER) -e SECRETS_DIR=/secrets -v $(SECRETS_PATH):/secrets $(SECRETS_IMAGE) generate

set-password: secrets-image ## Ask for the application user name and password, write secrets/deploy/prod/app_account (Argon2id)
	@(umask 077 && mkdir -p $(SECRETS_DIR)) && chmod 700 $(SECRETS_DIR)
	@docker run --rm -i $(TTY_FLAG) $(DEV_USER) -e SECRETS_DIR=/secrets -v $(SECRETS_PATH):/secrets $(SECRETS_IMAGE) set-password

check-secrets: secrets-image
	@(umask 077 && mkdir -p $(SECRETS_DIR))
	@docker run --rm $(DEV_USER) -e SECRETS_DIR=/secrets -e SECRETS_DISPLAY_DIR=$(SECRETS_PATH) -v $(SECRETS_PATH):/secrets:ro $(SECRETS_IMAGE) check

# Rendered twice: with the default ports and with every host port shifted by the test offset, which proves that the ports come from the variables.
compose-check: ## Check the rendered Compose configuration against the containers table; SERVICE=<name> checks one service only
	@shifted=$$(mktemp) && trap 'rm -f "$$shifted"' EXIT && \
	$(TEST_PORT_ENV) $(COMPOSE) config --format json >"$$shifted" && \
	$(COMPOSE) config --format json | docker run --rm -i $(DEV_USER) -e PYTHONDONTWRITEBYTECODE=1 \
	  -v $(CURDIR)/tools/compose-check:/app:ro -v "$$shifted":/shifted.json:ro -w /app $(PYTHON_IMAGE) \
	  python -m compose_check --shifted /shifted.json --port-offset $(TEST_PORT_OFFSET) $(if $(SERVICE),--service $(SERVICE))

infra-check: ## Negative access checks against the running stack (run `make up` first)
	PROJECT=$(PROJECT) SECRETS_DIR=$(SECRETS_PATH) tools/infra-check/run.sh

admin-info: ## Print the administrator endpoints, user names and password file paths (never passwords)
	@SECRETS_DIR=$(SECRETS_PATH) deploy/admin-info.sh

admin-tools-up: check-secrets ## Start the optional admin-tools profile (Kafka UI on 127.0.0.1:8081)
	$(COMPOSE) --profile admin-tools up -d kafka-ui

admin-tools-down: ## Stop and remove the admin-tools profile
	$(COMPOSE) --profile admin-tools stop kafka-ui
	$(COMPOSE) --profile admin-tools rm --force kafka-ui

audit: ## Vulnerability scan of every lock file (govulncheck, pip-audit, npm audit, composer audit); fails on findings
	$(call ENSURE_IMAGE,govulncheck)
	docker run --rm $(AUDIT_USER) -e GOPATH=/tmp/go -e GOCACHE=/tmp/gocache -v $(CURDIR)/services/market-data:/src:ro -w /src $(GOVULNCHECK_IMAGE) govulncheck ./...
	$(call ENSURE_IMAGE,pip-audit)
	docker run --rm $(AUDIT_USER) -v $(CURDIR):/repo:ro $(SECRETS_MASK) -w /repo $(PIP_AUDIT_IMAGE) \
	  sh -c 'for f in $(PIP_AUDIT_LOCK_FILES); do \
	    echo "== pip-audit $$f"; pip-audit -r $$f --disable-pip --no-deps --progress-spinner off || exit 1; done'
	for unit in gateway web; do \
	  echo "== npm audit services/$$unit"; \
	  docker run --rm $(AUDIT_USER) -v $(CURDIR)/services/$$unit:/src:ro -w /src $(NODE_IMAGE) npm audit --omit=dev --audit-level=high || exit 1; \
	done
	@if find services -name composer.lock -not -path '*/vendor/*' | grep -q .; then \
	  for lock in $$(find services -name composer.lock -not -path '*/vendor/*'); do \
	    dir=$$(dirname $$lock); echo "== composer audit $$dir"; \
	    docker run --rm $(AUDIT_USER) -v $(CURDIR)/$$dir:/app:ro -w /app $(COMPOSER_IMAGE) composer audit --locked || exit 1; \
	  done; \
	else echo "== composer audit: no composer.lock yet"; fi

# --- Iteration 4: toolchain images and the CI build cache (design-i4 "CI builds", D-069) -------------------------------

# Every image a check builds, by name; the name is also the scope of the image's build cache in CI.
# A check builds its image itself (`docker build`, a hit of the host's layer cache when nothing changed). With
# TOOLCHAIN_PREBUILT=1 it builds nothing and only requires the image to exist: CI sets it after its step
# `Build toolchain images` has built every image with buildx from the GitHub Actions cache and loaded it under the tag
# below. The engine's own builder does not see that cache, so a `docker build` there would download the toolchain again.
CONTRACTS_IMAGE := trader-assistant-contracts:local
PIP_AUDIT_IMAGE := trader-assistant-pip-audit:local
TOOLCHAIN_IMAGES := $(addprefix dev-,$(DEV_UNITS)) secrets govulncheck contracts pip-audit
$(foreach u,$(DEV_UNITS),$(eval IMAGE_TAG_dev-$(u) := trader-assistant-dev-$(u):local)$(eval IMAGE_CONTEXT_dev-$(u) := $(dir_of_$(u))))
IMAGE_TAG_secrets := $(SECRETS_IMAGE)
IMAGE_CONTEXT_secrets := tools/secrets
IMAGE_TAG_govulncheck := $(GOVULNCHECK_IMAGE)
IMAGE_CONTEXT_govulncheck := tools/govulncheck
IMAGE_ARGS_govulncheck := --build-arg GO_IMAGE=$(GO_IMAGE) --build-arg GOVULNCHECK_VERSION=$(GOVULNCHECK_VERSION)
IMAGE_TAG_contracts := $(CONTRACTS_IMAGE)
IMAGE_CONTEXT_contracts := tools/contracts
IMAGE_TAG_pip-audit := $(PIP_AUDIT_IMAGE)
IMAGE_CONTEXT_pip-audit := tools/pip-audit
# A service builds its toolchain as the target `dev` of its one Dockerfile (TD-3; the runtime is the target `prod`,
# built by Compose only); tools keeps its toolchain in tools/dev/Dockerfile; the helper images have theirs at the root
# of their context.
$(foreach s,$(SERVICES),$(eval IMAGE_ARGS_dev-$(s) := --target dev))
IMAGE_DOCKERFILE = $(if $(filter dev-tools,$(1)),$(IMAGE_CONTEXT_$(1))/dev/Dockerfile,$(IMAGE_CONTEXT_$(1))/Dockerfile)
IMAGE_BUILD_ARGS = $(IMAGE_ARGS_$(1)) -f $(call IMAGE_DOCKERFILE,$(1)) -t $(IMAGE_TAG_$(1)) $(IMAGE_CONTEXT_$(1))
ENSURE_IMAGE = $(if $(filter 1,$(TOOLCHAIN_PREBUILT)),docker image inspect $(IMAGE_TAG_$(1)) >/dev/null,docker build -q $(call IMAGE_BUILD_ARGS,$(1)) >/dev/null)

# Images the checks only run (`docker run`); the CI build step pulls them, so that no check downloads anything.
RUN_IMAGES := python node composer
IMAGE_TAG_python := $(PYTHON_IMAGE)
IMAGE_TAG_node := $(NODE_IMAGE)
IMAGE_TAG_composer := $(COMPOSER_IMAGE)

# CI only (step `Build toolchain images`; needs a buildx builder of the docker-container driver and the Actions runtime
# variables). One target per image, so that the step can name the image that failed. No retry (D-069).
ci-image-names:
	@echo $(TOOLCHAIN_IMAGES) $(RUN_IMAGES)

$(addprefix ci-image-,$(TOOLCHAIN_IMAGES)): ci-image-%:
	docker buildx build --load --progress plain --cache-from type=gha,scope=$* --cache-to type=gha,scope=$*,mode=max \
	  $(call IMAGE_BUILD_ARGS,$*)

$(addprefix ci-image-,$(RUN_IMAGES)): ci-image-%:
	docker pull -q $(IMAGE_TAG_$*)

# tools/ci-cache/ci-cache.sh reads the repository's Actions caches through `gh` on the host; the report and the selection
# run in a container without network or token.
export CI_CACHE_MAX_AGE_DAYS ?= 3
export CI_CACHE_FORMAT ?= text
export CI_CACHE_IMAGE := $(PYTHON_IMAGE)
export SCOPE CONFIRM

ci-cache-report: ## Print the Actions cache usage, by ref and by scope, and the ten largest entries (CI_CACHE_FORMAT=text|github)
	@tools/ci-cache/ci-cache.sh report

ci-cache-clean: ## List Actions cache entries to delete (closed pull requests, unused CI_CACHE_MAX_AGE_DAYS, SCOPE=); CONFIRM=1 deletes them
	@tools/ci-cache/ci-cache.sh clean
