# MockMate · Deployment runbook

How MockMate runs on the internet, and how to put a new version there. Why it is built this way: `docs/decisions/0016-deployment.md`.

```
Browser ──► Vercel (web/, Next.js)  ── /api/v1/* forwarded by web/src/proxy.ts ──►  Cloud Run "mockmate-api" (Dockerfile, FastAPI)
                                                                                      ├─► Neon Postgres (Frankfurt)
                                                                                      └─► Azure AI Foundry (models: text, voice, transcription)
```

| Piece | Where | Region |
|---|---|---|
| Web UI | Vercel project `mockmate` (from `web/`): **https://mockmate-ruby-theta.vercel.app** | Vercel's edge, and functions in Frankfurt (`fra1`, `web/vercel.json`) |
| API | Cloud Run service `mockmate-api`, Google Cloud project `project-fc284478-bec0-4016-92e`: `https://mockmate-api-747174227322.europe-west3.run.app` | `europe-west3` (Frankfurt), next to Neon |
| Database | Neon (unchanged) | Frankfurt |

## Ship a new version: automatic (#82)

Merge the pull request into `main`. That is all. GitHub Actions deploys what changed:

| The merge changes | Workflow | What it does | Then checks |
|---|---|---|---|
| `src/`, `data/`, `requirements.txt`, `Dockerfile` | `.github/workflows/deploy-api.yml` | runs the tests, builds the image, pushes it to Artifact Registry (`mockmate` repository, tagged with the commit), rolls out Cloud Run `mockmate-api` | `/health/ready` says ready |
| `web/` | `.github/workflows/deploy-web.yml` | runs the web tests, lint and typecheck, deploys to Vercel production | the site's `/api/v1/auth/me` reaches the API |
| only docs, homework, evals, tests | nothing | nothing | |

- Results are in the repo's **Actions** tab; a failed run emails the person who merged. A failed deploy changes nothing: the site keeps the previous version.
- When a merge changes both, both run at the same time. Add new API endpoints before the web uses them (two pull requests), or merge the web change after the API run is green.
- Run either by hand: **Actions → deploy-api / deploy-web → Run workflow** (from `main` only).
- **Keyless.** The API workflow signs in to Google Cloud with a short-lived GitHub token (Workload Identity Federation, pool `github`, provider `ai-apps`). Google accepts it only from this repository (id `1397119521`) on `refs/heads/main`. It acts as `mockmate-deployer`, which may push to the `mockmate` image repository, roll out `mockmate-api` and run it as `mockmate-api`, and nothing else: no project-wide role, no access to the app's secrets, no other service.
- **The Vercel token** is the repository secret `VERCEL_TOKEN` (an account token named `github-actions-ai-apps-deploy`, 90 days, created on 2026-12-20). When it expires, web deploys fail: create a new token in Vercel (Account Settings → Tokens) and replace the secret (only the repository owner can).
- Images: the `mockmate` repository keeps the 5 most recent and deletes older ones after a day.

### Manual (backup)

From the repo root, on `main`:

```
make deploy-api     # builds the Dockerfile in Cloud Build and rolls out a new Cloud Run revision
make deploy-web     # builds web/ on Vercel and promotes it to production
```

**A change to a Cloud Run setting or secret** (the `--set-env-vars` / `--set-secrets` in the `Makefile`) is not picked up by the automatic deploy, which only replaces the image and keeps the service's settings. Run `make deploy-api` once after changing them.

## How the pieces trust each other

- **The browser talks only to the Vercel site.** `web/src/proxy.ts` forwards `/api/v1/*` to Cloud Run (`MOCKMATE_API_ORIGIN`). The sign-in cookie is therefore set by the site the person is on: a first-party, `httpOnly`, `Secure`, `SameSite=Lax` cookie that Safari and private windows keep.
- **The visitor's IP travels with the request.** The proxy sends it in `x-mockmate-client-ip`, together with `x-mockmate-proxy-key`, a secret only the proxy and the API hold (`MOCKMATE_PROXY_SECRET`). The API uses that IP only when the secret matches (`src/services/rate_limit.py::client_ip`). A request that reaches Cloud Run directly is counted by the address it really came from (`MOCKMATE_TRUST_PROXY_HEADERS=true` reads the address Google's front end appends).
- **A visitor is an IPv4 address, or an IPv6 /64 block** (`visitor_address`): one home or phone connection gets a whole /64 and its devices change address inside it, so counting exact IPv6 addresses would hand out a new guest session per address.
- **The rules are the same as locally:** a guest gets 1 session per 24 hours per visitor, a signed-in person has no session limit, and sign-in attempts are limited per visitor and per account (#60). The guest counter is in Neon (`rate_limit_hits`), so it survives the API stopping when idle.

## Settings

**Cloud Run** (`make deploy-api` sets all of them; a deploy replaces the previous values):

| Name | Value | Kind |
|---|---|---|
| `LLM_PROVIDER` | `azure` | plain |
| `AZURE_OPENAI_ENDPOINT` | the team's Azure AI Foundry endpoint | Secret Manager: `mockmate-azure-openai-endpoint` |
| `AZURE_OPENAI_API_KEY` | the team's Azure AI Foundry key | Secret Manager: `mockmate-azure-openai-api-key` |
| `OPENROUTER_API_KEY` | the team's OpenRouter key (kept so switching back is one setting; unused while `LLM_PROVIDER=azure`) | Secret Manager: `mockmate-openrouter-api-key` |
| `DATABASE_URL` | the Neon connection string | Secret Manager: `mockmate-database-url` |
| `MOCKMATE_PROXY_SECRET` | 32 random bytes, also set on Vercel | Secret Manager: `mockmate-proxy-secret` |
| `MOCKMATE_COOKIE_SECURE` | `true` | plain |
| `MOCKMATE_TRUST_PROXY_HEADERS` | `true` | plain |
| `CORS_ORIGINS` | `none` (the browser never calls the API across sites) | plain |

Production runs on **Azure AI Foundry** (`LLM_PROVIDER=azure`), the same provider the team uses locally. Models are set explicitly in the `Makefile` (`MODEL_ID`, `VOICE_MODEL`, `STT_MODEL`), because the code default `gpt-6-luna` is gone (its subscription ended): `gpt-4o` (typed turns), `gpt-audio-mini` (spoken replies), `gpt-4o-mini-transcribe` (transcription). They are deployment names on the team's Azure AI resource (`jubaphkhakadze-8376-resource`, Sweden Central); the endpoint and KEY 1 are in the Azure Portal under that resource → Keys and Endpoint. `gpt-4o` retires on 14 April 2027. On OpenRouter the speech models did not work, which is why production moved. To change a model, add it to `--set-env-vars` in the `Makefile`, for example `MODEL_ID=...`.

**Vercel** (Production environment):

| Name | Value | Notes |
|---|---|---|
| `MOCKMATE_API_ORIGIN` | the Cloud Run URL, e.g. `https://mockmate-api-….europe-west3.run.app` | read by the proxy at request time |
| `MOCKMATE_PROXY_SECRET` | the same value as the Cloud Run secret | Sensitive |
| `NEXT_PUBLIC_API_SAME_ORIGIN` | `true` | baked in at build time: the browser calls `/api/v1/*` on the site itself |

## Least privilege

- The API runs as its own service account, `mockmate-api@<project>.iam.gserviceaccount.com`, not the default compute account. Its only permission is `roles/secretmanager.secretAccessor` **on each of its five secrets**, not on the project.
- The container runs as a non-root user (`Dockerfile`), with no `.env` in the image (`.dockerignore`) or in the upload (`.gcloudignore`).
- No key is in a file or in the repository: Cloud Run reads them from Secret Manager, Vercel keeps its one secret as a Sensitive variable.
- At most one instance (`--max-instances 1`): the sign-in rate limits are kept in memory, and one instance keeps them exact; it also caps the bill.

## One-time setup (already done for production; for a new project only)

Run in Git Bash from the repo root, signed in with `gcloud auth login`.

```
PROJECT=$(gcloud config get-value project)
SA=mockmate-api@$PROJECT.iam.gserviceaccount.com

# 1. The service account the API runs as
gcloud iam service-accounts create mockmate-api --display-name "MockMate API (Cloud Run)"

# 2. The secrets. Pipe values in: never type a key into a command line or a file in the repo.
#    The person who holds the keys runs the ones that read .env (they read from their own .env).
grep '^AZURE_OPENAI_API_KEY=' .env | cut -d= -f2- | tr -d '\r\n' | gcloud secrets create mockmate-azure-openai-api-key --data-file=-
grep '^AZURE_OPENAI_ENDPOINT=' .env | cut -d= -f2- | tr -d '\r\n' | gcloud secrets create mockmate-azure-openai-endpoint --data-file=-
grep '^OPENROUTER_API_KEY=' .env | cut -d= -f2- | tr -d '\r\n' | gcloud secrets create mockmate-openrouter-api-key --data-file=-
grep '^DATABASE_URL=' .env | cut -d= -f2- | tr -d '\r\n' | gcloud secrets create mockmate-database-url --data-file=-
python -c "import secrets; print(secrets.token_urlsafe(32), end='')" | gcloud secrets create mockmate-proxy-secret --data-file=-

# 3. The API may read exactly these five secrets
for s in mockmate-azure-openai-api-key mockmate-azure-openai-endpoint mockmate-openrouter-api-key mockmate-database-url mockmate-proxy-secret; do
  gcloud secrets add-iam-policy-binding $s --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor
done

# 4. The API
make deploy-api

# 5. The web: link web/ to a Vercel project, set its three variables, deploy
cd web && vercel link --yes --project mockmate
printf '%s' "$(gcloud run services describe mockmate-api --region europe-west3 --format 'value(status.url)')" | vercel env add MOCKMATE_API_ORIGIN production
gcloud secrets versions access latest --secret mockmate-proxy-secret | vercel env add MOCKMATE_PROXY_SECRET production --sensitive
printf 'true' | vercel env add NEXT_PUBLIC_API_SAME_ORIGIN production
cd .. && make deploy-web
```

To rotate a secret: `... | gcloud secrets versions add <name> --data-file=-`, then `make deploy-api` (and for the proxy secret, update it on Vercel and `make deploy-web` too).

## Checking it

- `curl https://<cloud-run-url>/health` → `{"status": "ok"}`
- On the site: create an account, sign in, start a session, send a typed answer (it streams), run the tests, end and read the report, sign out.
- As a guest from one network: one session starts, a second is refused with the sign-in prompt; from another network a guest can still start one.
- Logs: `gcloud run services logs read mockmate-api --region europe-west3 --limit 50` (API), `vercel logs <deployment-url>` (web).

## Cost

Cloud Run scales to zero, so an idle API costs nothing, and the first request after a quiet spell waits a few seconds while it starts. For Demo Day, keep one instance warm for the session and turn it off after:

```
gcloud run services update mockmate-api --region europe-west3 --min-instances 1   # before
gcloud run services update mockmate-api --region europe-west3 --min-instances 0   # after
```

Guests on one Wi-Fi share one public IP and therefore one guest session a day. For a demo room, ask people to create an account, or raise the cap for the day with `--update-env-vars MOCKMATE_GUEST_SESSION_LIMIT=50`.
