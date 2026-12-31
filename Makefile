PYTHON ?= python3
VENV ?= .venv
PORT ?= 8000
BIN := $(VENV)/bin

.PHONY: setup run seed seed-attacks attacks eval eval-quick eval-report alerts test

setup: ## Create the virtual environment and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install -r requirements.txt

run: ## Start the server on 127.0.0.1
	$(BIN)/python -m uvicorn src.main:app --host 127.0.0.1 --port $(PORT)

seed: ## Load the sample documents into the running server
	$(BIN)/python scripts/seed.py http://127.0.0.1:$(PORT)

seed-attacks: ## Load the attack documents into the running server; never part of the normal data
	$(BIN)/python scripts/seed.py http://127.0.0.1:$(PORT) data/attacks

attacks: ## Run the attacks against the running server with the configured model
	$(BIN)/python scripts/run_attacks.py http://127.0.0.1:$(PORT)

eval: ## Evaluate one model with all cases, about 70 model calls; choose it with MODEL=name
	$(BIN)/python eval/run_eval.py $(if $(MODEL),--model $(MODEL))

eval-quick: ## Evaluate one model with 5 cases, about 8 model calls; saves nothing
	$(BIN)/python eval/run_eval.py --quick $(if $(MODEL),--model $(MODEL))

eval-report: ## Print the report of the saved results; needs no API key
	$(BIN)/python eval/run_eval.py --report

alerts: ## Check the alerts in ops/alerts.sql against the database of the app
	$(BIN)/python scripts/check_alerts.py

test: ## Run all tests with fake models; needs no API key
	$(BIN)/python -m pytest -q
