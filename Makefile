# uk-school-term-dates: development and release tasks.  Run `make` for the list.
#
# Rehearsals (publish-test) upload VERSION.devTIMESTAMP, so they never use up the
# real version number; TestPyPI refuses any version twice. publish uploads VERSION.
#
# Publishing never stores a credential: the publish targets ask for your PyPI API
# token at a hidden prompt and hand it only to the `uv publish` process, through an
# environment variable that exists for that one command. The username is PyPI's
# fixed name for token uploads, `__token__`.

.DEFAULT_GOAL := help
SHELL := /bin/bash

VERSION := $(shell sed -n 's/^version = "\([^"]*\)".*/\1/p' pyproject.toml)
PYPI_USER := __token__
TESTPYPI_URL := https://test.pypi.org/legacy/
TESTPYPI_CHECK := https://test.pypi.org/simple/

.PHONY: help install lint test data check docs build clean publish-test publish

help:  ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'
	@echo "  (version in pyproject.toml: $(VERSION))"

install:  ## Create the dev environment
	uv sync

lint:  ## ruff check + format check
	uv run ruff check
	uv run ruff format --check

test:  ## Run the test suite
	uv run pytest -q

data:  ## Rebuild generated files from data/, then sense-check them
	uv run python scripts/build.py
	uv run python scripts/sense_check.py

check: lint  ## Everything CI runs: lint, generated files up to date, sense check, tests
	uv run python scripts/build.py --check
	uv run python scripts/sense_check.py
	uv run pytest -q

docs:  ## Generate the HTML API reference from the docstrings into build/api and open it
	rm -rf build/api
	uv run --no-project --with pdoc --with-editable . pdoc uk_school_term_dates -o build/api --docformat google
	@echo "API reference: build/api/uk_school_term_dates.html"
	@command -v open >/dev/null && open build/api/uk_school_term_dates.html || true

clean:  ## Remove build output
	rm -rf dist build

build: clean check  ## Build sdist + wheel after all checks; refuse runtime dependencies
	uv build --out-dir dist
	@wheel=$$(find dist -name '*.whl'); \
	if unzip -p "$$wheel" '*.dist-info/METADATA' | grep -q '^Requires-Dist:'; then \
	  echo "error: the wheel declares runtime dependencies; this package must have none"; exit 1; \
	fi; \
	echo "built $(VERSION): no runtime dependencies"

publish-test: check  ## Upload a rehearsal build to TestPyPI as VERSION.devTIMESTAMP (asks for a TestPyPI token)
	@set -e; \
	devver="$(VERSION).dev$$(date -u +%Y%m%d%H%M%S)"; \
	stage=$$(mktemp -d); \
	git ls-files -z | rsync -a --from0 --files-from=- ./ "$$stage/"; \
	sed -i.bak "s/^version = \"$(VERSION)\"/version = \"$$devver\"/" "$$stage/pyproject.toml"; \
	grep -q "^version = \"$$devver\"" "$$stage/pyproject.toml" || { echo "error: could not set rehearsal version"; exit 1; }; \
	(cd "$$stage" && uv build -q --out-dir "$$stage/dist"); \
	wheel=$$(find "$$stage/dist" -name '*.whl'); \
	if unzip -p "$$wheel" '*.dist-info/METADATA' | grep -q '^Requires-Dist:'; then \
	  echo "error: the wheel declares runtime dependencies"; exit 1; fi; \
	echo "rehearsal build: $$devver (the real release stays $(VERSION))"; \
	read -rsp "TestPyPI API token (input hidden): " token; echo; \
	[ -n "$$token" ] || { echo "no token given; nothing uploaded"; rm -rf "$$stage"; exit 1; }; \
	UV_PUBLISH_PASSWORD="$$token" uv publish --username $(PYPI_USER) \
	  --publish-url $(TESTPYPI_URL) --check-url $(TESTPYPI_CHECK) "$$stage"/dist/*; \
	rm -rf "$$stage"; \
	echo "try it: uv pip install --pre --index-url $(TESTPYPI_CHECK) uk-school-term-dates==$$devver"

publish: build  ## Upload to PyPI (clean main, confirms the version, asks for a PyPI API token)
	@[ -z "$$(git status --porcelain)" ] || { echo "error: uncommitted changes"; exit 1; }
	@[ "$$(git rev-parse --abbrev-ref HEAD)" = main ] || { echo "error: publish from main"; exit 1; }
	@git fetch -q origin main && [ "$$(git rev-parse HEAD)" = "$$(git rev-parse origin/main)" ] \
	  || { echo "error: main is not in sync with origin/main"; exit 1; }
	@read -rp "Publish uk-school-term-dates $(VERSION) to PyPI? Type the version to confirm: " v; \
	[ "$$v" = "$(VERSION)" ] || { echo "not confirmed; nothing uploaded"; exit 1; }
	@read -rsp "PyPI API token (input hidden): " token; echo; \
	[ -n "$$token" ] || { echo "no token given; nothing uploaded"; exit 1; }; \
	UV_PUBLISH_PASSWORD="$$token" uv publish --username $(PYPI_USER) dist/*
	git tag -a "v$(VERSION)" -m "uk-school-term-dates $(VERSION)"
	git push origin "v$(VERSION)"
