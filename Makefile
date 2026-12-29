PYTHON ?= python3
VENV ?= .venv
PORT ?= 8000
BIN := $(VENV)/bin

.PHONY: setup run seed seed-attacks attacks test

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

test: ## Run all tests with fake models; needs no API key
	$(BIN)/python -m pytest -q
