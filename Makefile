# Single entry point for every routine command. Every target runs in containers;
# the host needs only Docker with Compose, make and git.

SHELL := /bin/bash
.DEFAULT_GOAL := help

PROJECT ?= $(or $(COMPOSE_PROJECT_NAME),trader-assistant)
ENV_FILES := --env-file deploy/.env.example $(if $(wildcard deploy/.env),--env-file deploy/.env)
export COMPOSE := docker compose -p $(PROJECT) -f deploy/compose.yaml $(ENV_FILES)
NETWORK := $(PROJECT)_backend
WAIT_TIMEOUT_S ?= 180

PYTHON_IMAGE := python:3.12.16-slim
SERVICES := market-data strategy-execution gateway web
# Directories with a dev/ toolchain: the services and the tools.
DEV_UNITS := $(SERVICES) tools
DEV_USER := --user $(shell id -u):$(shell id -g) -e HOME=/tmp

# Per-unit toolchain convention (see the "Toolchain convention" section of each service README): <unit>/dev/Dockerfile builds the toolchain image
# with <unit>/ as build context; <unit>/dev/<script>.sh runs inside it with <unit>/ mounted at /work.
# The contract set is mounted read-only at /contracts so tests can validate against the authoritative schemas.
# $(1) unit, $(2) script (lint|test|integration), $(3) extra `docker run` flags.
define RUN_DEV
	@if [ -f $(dir_of_$(1))/dev/Dockerfile ] && [ -f $(dir_of_$(1))/dev/$(2).sh ]; then \
	  echo "== $(1): $(2)"; \
	  docker build -q -f $(dir_of_$(1))/dev/Dockerfile -t trader-assistant-dev-$(1):local $(dir_of_$(1)) >/dev/null && \
	  docker run --rm $(DEV_USER) -v $(CURDIR)/$(dir_of_$(1)):/work -v $(CURDIR)/contracts:/contracts:ro -w /work $(3) trader-assistant-dev-$(1):local sh dev/$(2).sh; \
	else echo "== $(1): nothing to do ($(2))"; fi
endef
$(foreach s,$(SERVICES),$(eval dir_of_$(s) := services/$(s)))
dir_of_tools := tools

.PHONY: help up down clean contracts lint test integration acceptance measure boundaries $(addprefix lint-,$(DEV_UNITS)) $(addprefix test-,$(DEV_UNITS)) $(addprefix integration-,$(SERVICES))

help: ## Show this help
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  %-24s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

up: ## Build images, start all containers, wait up to 180 s for readiness
	$(COMPOSE) build
	$(COMPOSE) up -d
	WAIT_TIMEOUT_S=$(WAIT_TIMEOUT_S) deploy/wait-ready.sh

down: ## Stop and remove containers and the network of this project
	$(COMPOSE) down --remove-orphans

clean: ## Like down, and also remove the volumes of this project
	$(COMPOSE) down --remove-orphans --volumes

contracts: ## Validate the contract set (contracts/validate.py)
	docker run --rm -v $(CURDIR)/contracts:/contracts:ro -v $(CURDIR)/tools/contracts:/req:ro \
	  -e PYTHONDONTWRITEBYTECODE=1 -e PIP_ROOT_USER_ACTION=ignore -e PIP_DISABLE_PIP_VERSION_CHECK=1 \
	  -w /contracts $(PYTHON_IMAGE) \
	  sh -c 'pip install -q --require-hashes -r /req/requirements.txt && python validate.py'

boundaries: ## Run tools/check-boundaries on all services
	docker run --rm $(DEV_USER) -v $(CURDIR):/repo:ro -w /repo -e PYTHONDONTWRITEBYTECODE=1 \
	  -e PYTHONPATH=tools/check-boundaries $(PYTHON_IMAGE) python -m boundaries services

lint: $(addprefix lint-,$(DEV_UNITS)) boundaries ## Formatters and linters of all services and tools, plus check-boundaries

test: $(addprefix test-,$(DEV_UNITS)) ## Unit tests of all services and tools (no broker needed)

# The strategy-execution test counts candles from a fresh run and reads the shared events topic, so on the full stack the
# market-data feed must be silent and the run restarted first. The feed is started again afterwards, whatever the result.
integration: ## Integration and smoke tests against the running broker (run `make up` first)
	@$(COMPOSE) ps --status running --services | grep -qx kafka || { echo "kafka is not running: run 'make up' first" >&2; exit 1; }
	$(COMPOSE) stop market-data
	$(COMPOSE) restart strategy-execution
	$(MAKE) $(addprefix integration-,$(SERVICES)); status=$$?; $(COMPOSE) start market-data; exit $$status

$(addprefix lint-,$(DEV_UNITS)): lint-%:
	$(call RUN_DEV,$*,lint,)

$(addprefix test-,$(DEV_UNITS)): test-%:
	$(call RUN_DEV,$*,test,)

$(addprefix integration-,$(SERVICES)): integration-%:
	@$(COMPOSE) ps --status running --services | grep -qx kafka || { echo "kafka is not running: run 'make up' first" >&2; exit 1; }
	$(call RUN_DEV,$*,integration,--network $(NETWORK) -e KAFKA_BOOTSTRAP=kafka:9092)

acceptance: ## Run tests/acceptance (restarts the stack, restores the default one; takes about 20 minutes)
	PROJECT=$(PROJECT) tests/acceptance/run.sh

measure: ## Sample memory and CPU of the running containers and print a table
	tools/measure/sample.sh | docker run --rm -i -e PYTHONDONTWRITEBYTECODE=1 -v $(CURDIR)/tools/measure:/app:ro -w /app $(PYTHON_IMAGE) python -m measure
