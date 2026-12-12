# The developer's permanent project ta-dev (docs/design-i6.md, TD-6 (a)). Included by the Makefile; see
# tools/stack/README.md.
#
# Every dev target asks tools/stack/dev-guard.sh first: it accepts only ta-dev and the secrets directory
# secrets/deploy/dev. A project given on the command line (PROJECT= or DEV_PROJECT=) that is not
# ta-dev is refused (NC-I6-03). The production project and the test projects are never used here.

DEV_PROJECT := ta-dev
DEV_SECRETS_DIR ?= $(SECRETS_ROOT)/deploy/dev
# Host port = working port + DEV_PORT_OFFSET (8080 -> 15580); the plan is checked by tools/stack/dev-stack ports.
DEV_PORT_OFFSET := 7500
DEV_MEMORY_MARGIN_MIB := 500
DEV_STACK := tools/stack/dev-stack
# The overlays: project-wide settings, then one file per service (written with the dev images, T-I6-02-2/-3).
DEV_OVERLAYS := deploy/compose.dev.yaml $(sort $(wildcard deploy/dev/*.yaml))

# Computed once, on first use: NAME=PORT for every host port variable (empty when the plan is refused).
DEV_PORT_ENV = $(eval DEV_PORT_ENV := $$(shell $(DEV_STACK) ports --offset $(DEV_PORT_OFFSET) \
  --test-offset $(TEST_PORT_OFFSET) $(HOST_PORT_DEFAULTS)))$(DEV_PORT_ENV)
DEV_WEB_PORT = $(patsubst WEB_PORT=%,%,$(filter WEB_PORT=%,$(DEV_PORT_ENV)))

# What dev-up starts: the services named by SERVICES on the command line (with their dependencies), else everything.
# SERVICES of the Makefile (the application services) is not a selection: only a command-line value is.
DEV_SELECTION = $(if $(filter command line,$(origin SERVICES)),$(SERVICES))

# The working copy of each service: DEV_SRC_<SERVICE> (upper case, dashes as underscores), default the repository root.
# The services are the directories of services/ (SERVICES may be overridden by the selection above).
DEV_SRC_SERVICES := $(notdir $(wildcard services/*))
dev_src_var = DEV_SRC_$(subst -,_,$(shell printf '%s' '$(1)' | tr 'a-z' 'A-Z'))
dev_src_dir = $(abspath $(or $($(call dev_src_var,$(1))),$(CURDIR)))
DEV_SRC_ENV = $(eval DEV_SRC_ENV := $(foreach s,$(DEV_SRC_SERVICES),$(call dev_src_var,$(s))=$(call dev_src_dir,$(s))))$(DEV_SRC_ENV)

# deploy/.env belongs to the working stack: the dev project reads only deploy/.env.example, like a test run.
DEV_COMPOSE = env $(DEV_PORT_ENV) $(DEV_SRC_ENV) SECRETS_PATH=$(abspath $(DEV_SECRETS_DIR)) \
  docker compose -p $(DEV_PROJECT) -f deploy/compose.yaml $(addprefix -f ,$(DEV_OVERLAYS)) --env-file deploy/.env.example
# The environment of the apply scripts (tools/stack/dev-apply): the compose command of ta-dev and the working copies.
# DEV_COMPOSE is the one variable they read; the Makefile's exported COMPOSE (the working stack) is never used there.
DEV_APPLY = env $(DEV_SRC_ENV) DEV_COMPOSE="$(DEV_COMPOSE)" tools/stack/dev-apply
# The registry of the users (tools/stack/README.md, "The registry of the users"): AGENT names the agent (default: the
# name of the working directory), AGENT_PID its process (default: the nearest 'claude' ancestor of make).
AGENT ?= $(notdir $(CURDIR))
DEV_REGISTRY = $(DEV_STACK) registry
DEV_CLAIM = $(DEV_REGISTRY) claim --agent '$(AGENT)' $(if $(AGENT_PID),--pid $(AGENT_PID))
DEV_GUARD = tools/stack/dev-guard.sh $(DEV_PROJECT) $(DEV_SECRETS_DIR) $(if $(filter command line,$(origin PROJECT)),$(PROJECT))

define DEV_CHECK
	@$(DEV_GUARD)
	@$(if $(DEV_PORT_ENV),,echo "dev: the port plan is refused (see the message above)" >&2; exit 1)
endef

define DEV_PAGE_HINT
	@if $(DEV_COMPOSE) ps --status running --services | grep -qx web; then \
	  echo "dev: the page is at http://127.0.0.1:$(DEV_WEB_PORT)/"; fi
	@[ -f $(DEV_SECRETS_DIR)/app_account ] || echo "dev: no application account yet: make dev-set-password"
endef

dev-up: ## Start ta-dev with debug: SERVICES="<svc> ..." (with what they need; restarts them when up) or all; FORCE=1 past the memory check
	$(DEV_CHECK)
	@$(foreach s,$(DEV_SRC_SERVICES),test -d $(call dev_src_dir,$(s))/services/$(s) || \
	  { echo "dev-up: $(call dev_src_var,$(s))=$(call dev_src_dir,$(s)) has no services/$(s)" >&2; exit 1; };)
	@$(MAKE) --no-print-directory secrets SECRETS_DIR=$(DEV_SECRETS_DIR)
	@set -o pipefail; running=$$($(DEV_COMPOSE) ps --status running --services) && \
	  $(DEV_COMPOSE) config --format json $(DEV_SELECTION) | \
	  $(DEV_STACK) preflight --margin-mib $(DEV_MEMORY_MARGIN_MIB) --running "$$running" $(if $(filter 1,$(FORCE)),--force)
	@set -o pipefail; started=$$($(DEV_COMPOSE) config --format json $(DEV_SELECTION) | $(DEV_STACK) services) && \
	  $(DEV_CLAIM) $$started && \
	  $(DEV_APPLY)/prebuild.sh $$started
	@echo "dev-up: building the images of $(or $(DEV_SELECTION),the whole stack) (project $(DEV_PROJECT))"
	@$(DEV_COMPOSE) build --with-dependencies $(DEV_SELECTION)
	@# With SERVICES: start what is missing without recreating anything, then recreate the named services that
	@# had a container (TD-16), so that no dependency restarts. Without SERVICES: a plain `up -d`.
	@existing=$$($(DEV_COMPOSE) ps --all --services) && \
	  recreate=$$($(DEV_STACK) restart --existing "$$existing" $(DEV_SELECTION)) || exit 1; \
	if $(DEV_COMPOSE) up -d $(if $(DEV_SELECTION),--no-recreate) $(DEV_SELECTION) && \
	  { [ -z "$$recreate" ] || { echo "dev-up: restarting $$recreate" && \
	    $(DEV_COMPOSE) up -d --no-deps --force-recreate $$recreate; }; }; then \
	  COMPOSE="$(DEV_COMPOSE)" WAIT_TIMEOUT_S=$(WAIT_TIMEOUT_S) deploy/wait-ready.sh; \
	else \
	  COMPOSE="$(DEV_COMPOSE)" WAIT_TIMEOUT_S=$(FAILED_UP_WAIT_S) deploy/wait-ready.sh; \
	  echo "make dev-up: docker compose up -d failed; see the message above" >&2; \
	  exit 1; \
	fi
	$(DEV_PAGE_HINT)

dev-apply: ## Apply the working copy of one running service of ta-dev: SERVICE=<svc> (prints the time; deploy/dev/<svc>.md)
	$(DEV_CHECK)
	@$(DEV_CLAIM) '$(SERVICE)'
	@$(DEV_APPLY)/apply.sh $(SERVICE)

dev-status: ## The users of ta-dev (agent, service, time), its containers, the page address and the secrets directory
	$(DEV_CHECK)
	@$(DEV_REGISTRY) status
	@$(DEV_COMPOSE) ps -a
	@echo "dev: secrets in $(DEV_SECRETS_DIR)"
	$(DEV_PAGE_HINT)

dev-down: ## Stop and remove the containers of ta-dev (refused while another agent holds a service); volumes and secrets stay
	$(DEV_CHECK)
	@$(DEV_REGISTRY) others --agent '$(AGENT)' || { echo "dev-down: refused, other agents use ta-dev (make dev-leave releases yours)" >&2; exit 1; }
	@# rm -v first: the anonymous volumes of the images (kafka) carry no project label and would outlive their containers;
	@# the named volumes (the data) stay until dev-clean.
	@$(DEV_COMPOSE) rm --stop --force --volumes
	@$(DEV_COMPOSE) down --remove-orphans
	@$(DEV_REGISTRY) clear

dev-leave: ## Release the services of AGENT; when no agent is left, run dev-down
	$(DEV_CHECK)
	@$(DEV_REGISTRY) release --agent '$(AGENT)'
	@if $(DEV_REGISTRY) empty; then echo "dev-leave: the last agent left, stopping ta-dev"; $(MAKE) --no-print-directory dev-down; \
	else echo "dev-leave: agent '$(AGENT)' left; other agents still use ta-dev"; fi

dev-clean: ## List the containers, networks, volumes and secrets of ta-dev; CONFIRM=1 removes exactly those
	$(DEV_CHECK)
	@CONFIRM=$(CONFIRM) tools/stack/clean-dev.sh $(DEV_PROJECT) $(DEV_SECRETS_DIR) \
	  $(if $(filter command line,$(origin PROJECT)),$(PROJECT))

dev-set-password: ## Ask for the application user name and password of ta-dev (its secrets; make set-password is the working stack's)
	$(DEV_CHECK)
	@$(MAKE) --no-print-directory set-password SECRETS_DIR=$(DEV_SECRETS_DIR)
