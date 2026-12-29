PYTHON ?= python3
VENV ?= .venv
PORT ?= 8000
BIN := $(VENV)/bin

.PHONY: setup run seed test

setup: ## Create the virtual environment and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install -r requirements.txt

run: ## Start the server on 127.0.0.1
	$(BIN)/python -m uvicorn src.main:app --host 127.0.0.1 --port $(PORT)

seed: ## Load the sample documents into the running server
	$(BIN)/python scripts/seed.py http://127.0.0.1:$(PORT)

test: ## Run all tests with fake models; needs no API key
	$(BIN)/python -m pytest -q
