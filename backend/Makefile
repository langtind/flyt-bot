UV ?= uv
PYTHON ?= python
APP_MODULE := api.main:app
CLI_SCRIPT := ../tools/cli/run.py

NAVN ?= Arild
STED ?= Oslo
SAMPLE_FILE ?= ../sample.txt

.PHONY: help install backend cli-sample cli-fixtures tests

help:
	@echo "Available targets:"
	@echo "  install      Install or update project dependencies with uv"
	@echo "  backend      Start FastAPI backend with uvicorn (reload on changes)"
	@echo "  cli-sample   Run CLI against SAMPLE_FILE (default: sample.txt)"
	@echo "  cli-fixtures Run CLI with bundled test fixtures"
	@echo "  tests        Execute pytest suite"

install:
	$(UV) sync

backend:
	$(UV) run uvicorn $(APP_MODULE) --reload

cli-sample:
	$(UV) run $(PYTHON) $(CLI_SCRIPT) --file $(SAMPLE_FILE) --navn "$(NAVN)" --sted "$(STED)"

cli-fixtures:
	$(UV) run $(PYTHON) $(CLI_SCRIPT) --test-fixtures --navn "$(NAVN)"

tests:
	$(UV) run pytest -v
