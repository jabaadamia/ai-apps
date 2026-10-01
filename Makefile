.PHONY: install run test

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt

run:
	.venv/bin/uvicorn src.app:app --reload --port 8000

test:
	.venv/bin/python -m pytest -q tests
