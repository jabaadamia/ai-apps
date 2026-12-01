.PHONY: install run test web-install web-dev web-test

# Windows sets OS=Windows_NT; its venv puts executables in Scripts/, not bin/.
ifeq ($(OS),Windows_NT)
    PY_BOOT := python
    VENV_BIN := .venv/Scripts
else
    PY_BOOT := python3
    VENV_BIN := .venv/bin
endif

PY := $(VENV_BIN)/python

install:
	$(PY_BOOT) -m venv .venv
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m uvicorn src.app:app --reload --port 8000

test:
	$(PY) -m pytest -q tests

# Web UI (Next.js + Tailwind, docs/decisions/0014). Needs Node 22+.
web-install:
	cd web && npm install

web-dev:
	cd web && npm run dev

web-test:
	cd web && npm test && npm run lint && npm run typecheck
