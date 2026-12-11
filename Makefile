COMPOSE := docker compose
DEV     := $(COMPOSE) run --rm dev
FLYWAY  := $(COMPOSE) run --rm flyway -configFiles=/flyway/conf/flyway.conf
API_HOST_PORT ?= $(or $(shell sed -n 's/^API_HOST_PORT=//p' .env 2>/dev/null),8080)
DBT     := $(DEV) sh -c 'cd dbt/jaffle_shop && dbt "$$@"' dbt
# Node runs in a container; node_modules and the pnpm/corepack caches live in
# named volumes so the host's frontend/node_modules is never touched.
NODE_IMAGE := node:24.24.0-slim
PNPM    := docker run --rm -v "$(CURDIR)/frontend:/app" \
	-v ledgerline-frontend-node-modules:/app/node_modules -v ledgerline-node-cache:/cache \
	-e COREPACK_HOME=/cache/corepack -e COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
	-e npm_config_store_dir=/cache/pnpm-store -w /app $(NODE_IMAGE) \
	sh -c 'corepack pnpm install --frozen-lockfile --reporter=silent && corepack pnpm "$$@"' pnpm
ASK_SCHEMA_FILES := $(addprefix frontend/features/chat/ask-response,.schema.json .examples.json .ts)

.PHONY: help up down reset migrate db-info dbt-build reindex seed wait-corpus psql search ask test lint fmt schema schema-check frontend-lint

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-12s %s\n", $$1, $$2}'

.env:
	cp .env.example .env

up: .env ## Start the stack, build dbt on first run, ingest the corpus
	$(COMPOSE) up -d --build --wait postgres lgtm api web
	$(COMPOSE) up -d --build dbt ingest
	$(COMPOSE) build dev

down: ## Stop the stack, keep data
	$(COMPOSE) down

reset: ## Stop the stack and drop all volumes
	$(COMPOSE) down -v --remove-orphans

migrate: ## Apply pending Flyway migrations
	$(FLYWAY) migrate

db-info: ## Show Flyway migration status
	$(FLYWAY) info

dbt-build: ## Seed, build, test and document jaffle_shop into analytics
	$(DBT) deps
	$(DBT) seed
	$(DBT) build --exclude resource_type:seed
	$(DBT) docs generate

reindex: ## Clear and rebuild the corpus
	$(COMPOSE) run --rm ingest --force

seed: dbt-build reindex ## Rebuild dbt and the corpus

wait-corpus: ## Wait until /corpus/status is ready (max 5 min)
	@for i in $$(seq 60); do \
		body=$$(curl -fsS localhost:$(API_HOST_PORT)/corpus/status 2>/dev/null || true); \
		case "$$body" in \
			*'"state":"ready"'*) echo "corpus ready"; exit 0 ;; \
			*'"state":"failed"'*) echo "$$body"; exit 1 ;; \
		esac; \
		sleep 5; \
	done; \
	echo "timed out waiting for corpus: $$body"; exit 1

search: ## Search the corpus: make search Q="..."
	$(DEV) python -m ledgerline.retrieval "$(Q)"

ask: ## Ask the agent: make ask Q="..."
	$(DEV) python -m ledgerline.cli "$(Q)"

psql: ## Open psql as the superuser
	$(COMPOSE) exec postgres sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

test: ## Run unit and integration tests
	$(DEV) pytest

lint: ## ruff + mypy --strict
	$(DEV) sh -c 'ruff check . && ruff format --check . && mypy src'

schema: ## Export the AskResponse JSON Schema and generate its Zod schema
	$(DEV) python -m ledgerline.response.export
	$(PNPM) exec node scripts/generate-ask-schema.mjs

schema-check: schema ## Fail if generated schema files drift; parse examples with Zod
	git diff --exit-code -- $(ASK_SCHEMA_FILES)
	$(PNPM) exec node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON scripts/check-ask-contract.mjs

frontend-lint: ## Frontend typecheck + eslint
	$(PNPM) run typecheck
	$(PNPM) run lint

fmt: ## Auto-format and fix lint
	$(DEV) sh -c 'ruff format . && ruff check --fix .'
