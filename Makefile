.PHONY: install run test docker-build docker-run docker-test web-install web-dev web-test

# Windows sets OS=Windows_NT; its venv puts executables in Scripts/, not bin/.
ifeq ($(OS),Windows_NT)
    PY_BOOT := python
    VENV_BIN := .venv/Scripts
else
    PY_BOOT := python3
    VENV_BIN := .venv/bin
endif

PY := $(VENV_BIN)/python
IMAGE := mockmate-api

install:
	$(PY_BOOT) -m venv .venv
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m uvicorn src.app:app --reload --port 8000

test:
	$(PY) -m pytest -q tests

docker-build:
	docker build -t $(IMAGE) .

docker-run:
	docker run --rm -p 8000:8000 --env-file .env $(IMAGE)

docker-test:
	docker run --rm \
		-v "$(CURDIR)/tests:/app/tests:ro" \
		-v "$(CURDIR)/evals:/app/evals:ro" \
		-v "$(CURDIR)/pytest.ini:/app/pytest.ini:ro" \
		$(IMAGE) python -m pytest -q tests

# Web UI (Next.js + Tailwind, docs/decisions/0014). Needs Node 22+.
web-install:
	cd web && npm install

web-dev:
	cd web && npm run dev

web-test:
	cd web && npm test && npm run lint && npm run typecheck
