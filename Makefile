# Top-level source package and dev requirements file.
# Override on the command line if needed, e.g. `make coverage PACKAGE=foo`.
PACKAGE      ?= atlas_voyages
REQUIREMENTS ?= requires/dev.txt

.PHONY: help init clean clean-pyc clean-test lint format test coverage docs docs-clean docker-up docker-down docker-logs openapi migrate migration rollback gateway stripely-mock adyenta-mock purge-deleted
.DEFAULT_GOAL := help

help: ## show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-14s %s\n", $$1, $$2}'

init: ## install dev requirements into the active virtualenv
	python -m pip install -r $(REQUIREMENTS)

lint: ## check the code with ruff (no changes made)
	ruff check .

format: ## reformat the code with ruff (changes files)
	ruff format .

test: ## run the pytest suite
	pytest

coverage: ## run the pytest suite and write the coverage files (.coverage, coverage.xml)
	pytest --cov=$(PACKAGE) --cov-report=term-missing --cov-report=xml

docs: ## build the Sphinx docs in docs/_build/html (warnings are errors)
	$(MAKE) -C docs html

docs-clean: ## remove the built docs
	$(MAKE) -C docs clean

openapi: ## regenerate compose/openapi/openapi.yaml from the apps
	PYTHONPATH=. python tools/build_openapi.py

docker-up: ## build and start the gateway, the sandboxes and PostgreSQL in Docker (needs .env)
	docker compose up --build -d

docker-down: ## stop the Docker services (the database volume is kept)
	docker compose down

docker-logs: ## follow the logs of the Docker services
	docker compose logs -f

migrate: ## apply database migrations up to the latest (needs GATEWAY_DATABASE_URL)
	alembic upgrade head

migration: ## write a new migration from the model changes: make migration MSG="add x"
	@test -n "$(MSG)" || { echo 'Give a message: make migration MSG="add x"'; exit 1; }
	alembic revision --autogenerate -m "$(MSG)"

rollback: ## undo the last migration (needs GATEWAY_DATABASE_URL)
	alembic downgrade -1

gateway: ## run the gateway API on http://localhost:4000 (needs GATEWAY_API_KEY and the vendor settings)
	uvicorn atlas_voyages.api.gateway.app:create_app --factory --port 4000

stripely-mock: ## run the Stripely sandbox mock on http://localhost:4001/v1
	uvicorn atlas_voyages.api.stripely.app:create_app --factory --port 4001

adyenta-mock: ## run the Adyenta sandbox mock on http://localhost:4002/soap/Payment/v12
	uvicorn atlas_voyages.api.adyenta.app:create_app --factory --port 4002

purge-deleted: ## permanently delete soft-deleted rows (nightly job, needs DATABASE_URL)
	python -m atlas_voyages.core.maintenance.purge

clean: clean-pyc ## run all clean targets (currently: clean-pyc)

clean-pyc: ## remove Python file artifacts
	find . -name '*.pyc' -not -path './.git/*' -exec rm -f {} +
	find . -name '__pycache__' -not -path './.git/*' -exec rm -fr {} +

clean-test: ## remove test and coverage artifacts
	rm -fr .pytest_cache .ruff_cache htmlcov/
	rm -f .coverage coverage.xml
