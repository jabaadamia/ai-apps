.PHONY: install run test docker-build docker-run docker-test web-install web-dev web-test deploy-api deploy-web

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

# Deployment (docs/deploy.md, docs/decisions/0016-deployment.md): the API on Cloud Run in Frankfurt,
# next to Neon, as its own service account that can read only its three secrets; the web on Vercel.
# One-time setup (service account, secrets, Vercel project) is in docs/deploy.md.
GCP_PROJECT ?= $(shell gcloud config get-value project 2>/dev/null)
GCP_REGION ?= europe-west3
API_SERVICE ?= mockmate-api
API_SERVICE_ACCOUNT = mockmate-api@$(GCP_PROJECT).iam.gserviceaccount.com

deploy-api:
	gcloud run deploy $(API_SERVICE) --project $(GCP_PROJECT) --region $(GCP_REGION) --source . --quiet \
		--service-account $(API_SERVICE_ACCOUNT) --allow-unauthenticated \
		--port 8000 --cpu 1 --memory 1Gi --timeout 300 --concurrency 40 \
		--min-instances 0 --max-instances 1 \
		--set-secrets AZURE_OPENAI_API_KEY=mockmate-azure-openai-api-key:latest,AZURE_OPENAI_ENDPOINT=mockmate-azure-openai-endpoint:latest,OPENROUTER_API_KEY=mockmate-openrouter-api-key:latest,DATABASE_URL=mockmate-database-url:latest,MOCKMATE_PROXY_SECRET=mockmate-proxy-secret:latest \
		--set-env-vars LLM_PROVIDER=azure,MODEL_ID=gpt-4o,VOICE_MODEL=gpt-audio-mini,STT_MODEL=gpt-4o-mini-transcribe,MOCKMATE_COOKIE_SECURE=true,MOCKMATE_TRUST_PROXY_HEADERS=true,CORS_ORIGINS=none

deploy-web:
	cd web && vercel deploy --prod
