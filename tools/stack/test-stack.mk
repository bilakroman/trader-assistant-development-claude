# Test stacks (docs/design-i3.md, "Test stacks are separate from the working stack"). Included by the Makefile.
#
# Every target that runs a test against a stack goes through TEST_RUN: it asks tools/stack/guard.sh for permission, then
# calls make again with the project name, the secrets directory, the env files and the host ports set on the command
# line, so nothing is inherited from the shell. The working project is never used.

WORKING_PROJECT := trader-assistant
TEST_PROJECT ?= ta-test
TEST_PORT_OFFSET ?= 10000
TEST_SECRETS_ROOT ?= /tmp/trader-assistant-test-secrets
TEST_SECRETS_DIR = $(TEST_SECRETS_ROOT)/$(TEST_PROJECT)
TEST_ACCOUNT_NAME := test

# Working defaults of the host ports; a test run publishes them plus TEST_PORT_OFFSET.
HOST_PORT_DEFAULTS := WEB_PORT:8080 GRAFANA_PORT:3000 PROMETHEUS_PORT:9090 RABBITMQ_UI_PORT:15672 POSTGRES_PORT:5432 \
  REDIS_PORT:6379 KAFKA_ADMIN_PORT:9094 KAFKA_UI_PORT:8081 GELF_PORT:12201
TEST_PORT_ENV = $(foreach entry,$(HOST_PORT_DEFAULTS),$(word 1,$(subst :, ,$(entry)))=$(shell echo $$(( $(word 2,$(subst :, ,$(entry))) + $(TEST_PORT_OFFSET) ))))

# deploy/.env belongs to the working stack: a test run reads only deploy/.env.example. The caller's shell cannot pick the project.
TEST_STACK_VARS = PROJECT=$(TEST_PROJECT) SECRETS_DIR=$(TEST_SECRETS_DIR) LOCAL_ENV_FILE= $(TEST_PORT_ENV)

# $(1): the targets to run, in order, against the test stack.
define TEST_RUN
	@tools/stack/guard.sh $(TEST_PROJECT) $(TEST_SECRETS_DIR)
	@$(MAKE) --no-print-directory $(TEST_STACK_VARS) $(1)
endef

# Inner targets, called with the test variables set (never directly against the working project: the guard refuses).
.PHONY: test-secrets test-stack-up test-up clean-test

test-secrets:
	@tools/stack/guard.sh $(PROJECT) $(SECRETS_DIR)
	@if [ ! -f $(SECRETS_DIR)/app_account ]; then \
	  $(MAKE) --no-print-directory secrets && \
	  password=$$(head -c 18 /dev/urandom | base64 | tr -d '/+=\n') && \
	  printf '%s' "$$password" >$(SECRETS_DIR)/test-account-password && chmod 600 $(SECRETS_DIR)/test-account-password && \
	  printf '%s\n%s\n%s\n' $(TEST_ACCOUNT_NAME) "$$password" "$$password" | $(MAKE) --no-print-directory set-password; \
	fi

# The volumes of the test project outlive a run, so the secrets they were initialised with outlive it too (same directory).
test-stack-up: test-secrets up

clean-test: ## Remove every ta-test* project (containers, networks, volumes) and its throwaway secrets
	tools/stack/clean-test.sh $(TEST_SECRETS_ROOT)

test-up: ## Start the ta-test stack on throwaway secrets and the test ports (host port = working port + 10000) and wait for it
	$(call TEST_RUN,test-stack-up)
