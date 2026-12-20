# MockMate

**AI software engineering interviewer, for companies interviewing or people preparing for interviews**
CS6920 capstone · Fall 2026 · StackForge · Jaba Adamia, Jumber Pkhakadze, Giorgi Phurtseladze, Irakli Abutidze

> Status: [Week 3 · what works today: nothing]

## The problem
Two or three sentences. Who hurts, and how, today.

## Demo
[2-minute narrated video, YouTube Unlisted: link] · [backup demo video, Week 14] · **Live: https://mockmate-ruby-theta.vercel.app** (web on Vercel, API on Cloud Run in Frankfurt; how it is deployed: `docs/deploy.md`)

## Run it
```
cp .env.example .env        # then fill in your own values
[one command that installs and starts everything]
[test command]
```

## How it works
[Architecture diagram or a short list: components, which model does what, where data lives.]
Key decisions: [docs/decisions/](docs/decisions/)

## Does it work? (evidence)
| What we measure | Result | Where |
|---|---|---|
| Unit tests | [passing in CI] | [link to latest CI run] |
| Golden set | [x / 5 in Week 4 · x / 10 at threshold 0.70 from Week 11] | evals/ |
| Cost per request | [$] | [log or dashboard] |
| p95 latency | [s] | [log or dashboard] |

## Case study
[docs/case-study.md: what we built, what we delegated, what we measured, what we would change · from Week 13]

## Team and how we work
[Names and roles] · Team rules: [docs/TEAM-REPO.md](docs/TEAM-REPO.md) · Spec: [docs/spec.md](docs/spec.md) · Delegation log: [docs/delegation-log.md](docs/delegation-log.md) · Journals: [docs/journal/](docs/journal/) · Team contract: [TEAM-CONTRACT.md](TEAM-CONTRACT.md)
