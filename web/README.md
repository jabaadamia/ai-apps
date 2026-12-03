# MockMate web UI

Next.js (App Router, TypeScript) and Tailwind CSS v4 (`docs/decisions/0014-nextjs-tailwind-web-ui.md`). Accounts are real and call the API (`docs/decisions/0015-email-password-auth.md`); the interview screens still use sample data.

The API address is `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). For sign-in, run the API too: `make run` at the repo root. To keep test accounts out of the shared database, start it with an empty `DATABASE_URL` (in PowerShell: `$env:DATABASE_URL=""; make run`).

## Run it

```bash
cd web
npm install
npm run dev        # http://localhost:3000
```

| Command | What it does |
|---|---|
| `npm run dev` | development server |
| `npm run build` | production build (fails on a broken page) |
| `npm test` | Jest + Testing Library, through `next/jest` |
| `npm run lint` | ESLint (Next.js rules) |
| `npm run typecheck` | TypeScript, no emit |

## Pages

Built from the Figma page "MockMate — Redesign (Quiet)". All data is sample data from `src/lib/sample.ts`.

| Route | Screen |
|---|---|
| `/` | 01 Session start |
| `/session/demo` | 02 Interview room (CodeMirror 6 editor) |
| `/session/demo/report` | 03 Session report |
| `/sign-in` | 04 Sign in: works (`POST /api/v1/auth/login`) |
| `/sign-up` | 05 Create account: works (`POST /api/v1/auth/register`) |
| `/design` | the living style guide |

The top bar shows "Sign in", or the signed-in person's initials with "Sign out". Interview buttons that need a backend (Run tests, sending an answer, voice, hints) are still UI only.

## Where things are

- `src/app/globals.css`: the design tokens, one-to-one with the Figma variables "MockMate v2 · Quiet".
- `src/components/`: `Logo`, `Button`, `Tag`, `TopBar`, `Label`, `CodeEditor`, and the screen parts in `interview/` and `auth/`.
- `src/lib/api.ts`: the API client (sends the httpOnly sign-in cookie with `credentials: "include"`, turns `{"error", "field"}` into `ApiError`).
- `src/lib/sample.ts`: sample data for the interview screens, typed like the backend's responses so the API can replace it later.
- Don't use Tailwind's `text-base`: it clashes with the `base` colour token and paints text near-black. A test guards this.

## Rules

- Instrument Serif (`font-serif`) is for hero moments only: a page headline, the report score. Everything else is Geist (`font-sans`) or Geist Mono (`font-mono`).
- Ember (`ember`) marks live things only: the timer, streaming, focus, selection.
- MockMate is practice only. No screen presents a result as a hiring decision, and nothing about a person is kept across sessions (ADR 0012).
