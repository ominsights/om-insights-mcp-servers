.DEFAULT_GOAL := help

SERVICE_NAME := mcp-server
PORT ?= 8001
TRANSPORT ?= streamable-http
PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
PIP ?= $(PYTHON) -m pip
PYTEST ?= $(PYTHON) -m pytest
AWS_REGION ?= ap-south-1
CODEARTIFACT_DOMAIN ?= ominsights
CODEARTIFACT_REPOSITORY ?= ominsights-python
CODEARTIFACT_DOMAIN_OWNER ?= 119623945317
LOAD_ENV := if [ -f ../.env.local ]; then set -a; source ../.env.local; set +a; elif [ -f .env ]; then set -a; source .env; set +a; fi

BLUE := \033[96m
GREEN := \033[92m
RESET := \033[0m

help: ## Show available commands
	@printf '$(GREEN)$(SERVICE_NAME) available commands:$(RESET)\n'
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  $(BLUE)%-22s$(RESET) %s\n", $$1, $$2}'

setup-codeartifact: ## Configure pip to install private packages from CodeArtifact
	@aws codeartifact login --tool pip --domain $(CODEARTIFACT_DOMAIN) --domain-owner $(CODEARTIFACT_DOMAIN_OWNER) --repository $(CODEARTIFACT_REPOSITORY) --region $(AWS_REGION)

install: ## Install dependencies from pinned requirements
	@$(PIP) install -r requirements.txt

install-local-shared: ## Override packaged shared layer with sibling editable checkout
	@$(PIP) install -e ../ominsights-shared

run: ## Run MCP server locally on port $(PORT)
	@bash -lc '$(LOAD_ENV); $(PYTHON) -m mcp_server.app --transport "$${MCP_TRANSPORT:-$(TRANSPORT)}" --port "$${MCP_PORT:-$(PORT)}"'

test: test-unit ## Run the safe MCP unit suite

test-unit: ## Run isolated unit tests only
	@$(PYTEST) tests -q -m "unit"

test-coverage: ## Run unit tests with line and branch coverage gates
	@$(PYTEST) tests -q -m "unit" --cov=mcp_server --cov=scripts --cov-branch --cov-report=term-missing --cov-report=json:/tmp/ominsights-mcp-coverage.json
	@$(PYTHON) -c "import json; data=json.load(open('/tmp/ominsights-mcp-coverage.json')); t=data['totals']; line_pct=t['covered_lines']*100.0/t['num_statements']; branch_total=t.get('num_branches', 0); branch_pct=100.0 if branch_total == 0 else t.get('covered_branches', 0)*100.0/branch_total; print(f'line coverage: {line_pct:.2f}%'); print(f'branch coverage: {branch_pct:.2f}%'); raise SystemExit(0 if line_pct >= 75 and branch_pct >= 60 else 'coverage below MCP unit thresholds')"

verify: ## Verify core app helpers import without starting the server
	@bash -lc '$(LOAD_ENV); $(PYTHON) -c "from mcp_server.app import normalize_transport; assert normalize_transport('\''http'\'') == '\''streamable-http'\''; print('\''mcp-server import smoke passed'\'')"'

docker-build: ## Build the MCP Server container image
	@./scripts/build_image.sh

release-check: test verify docker-build ## Run the local pre-deploy release gate
	@echo '$(GREEN)[✓] Release gate passed$(RESET)'

seed-tools: ## Seed local MCP tool definitions into MongoDB
	@bash -lc '$(LOAD_ENV); $(PYTHON) -m scripts.seed_tools'

clean: ## Remove local caches and build artifacts
	@rm -rf build dist .pytest_cache .ruff_cache
	@find . -type d -name "__pycache__" -prune -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true

.PHONY: help setup-codeartifact install install-local-shared run test test-unit test-coverage verify docker-build release-check seed-tools clean
