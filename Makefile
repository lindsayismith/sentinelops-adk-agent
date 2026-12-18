.PHONY: setup lint test eval eval-live web cli tf-init tf-validate tf-plan clean

VENV := .venv
PYTHON := $(VENV)/bin/python
PYTEST := $(VENV)/bin/pytest
RUFF := $(VENV)/bin/ruff
ADK := $(VENV)/bin/adk

setup:
	python3 -m venv --without-pip $(VENV)
	pip --python $(PYTHON) install --upgrade pip setuptools wheel
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	$(RUFF) check sentinelops tests evals

test:
	$(PYTEST) tests/

eval:
	$(PYTEST) evals/ -m "not live_eval"

eval-live:
	$(ADK) eval sentinelops evals/golden_evalset.evalset.json --config_file_path evals/eval_config.json

web:
	$(ADK) web .

cli:
	$(PYTHON) -m sentinelops.cli

tf-init:
	cd terraform && terraform init -backend=false

tf-validate: tf-init
	cd terraform && terraform validate

tf-plan:
	cd terraform && terraform plan

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
