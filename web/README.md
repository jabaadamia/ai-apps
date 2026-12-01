# MockMate web UI

Next.js (App Router, TypeScript) and Tailwind CSS v4. UI only for now: no API calls yet. See `docs/decisions/0014-nextjs-tailwind-web-ui.md`.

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
| `/sign-in` | 04 Sign in |
| `/sign-up` | 05 Create account |
| `/design` | the living style guide |

Buttons that need a backend (Run tests, sending an answer, voice, hints, Sign in, GitHub and Google) are UI only and do nothing yet.

## Where things are

- `src/app/globals.css`: the design tokens, one-to-one with the Figma variables "MockMate v2 · Quiet".
- `src/components/`: `Logo`, `Button`, `Tag`, `TopBar`, `Label`, `CodeEditor`, and the screen parts in `interview/` and `auth/`.
- `src/lib/sample.ts`: sample data, typed like the backend's responses so the API can replace it later.
- Don't use Tailwind's `text-base`: it clashes with the `base` colour token and paints text near-black. A test guards this.

## Rules

- Instrument Serif (`font-serif`) is for hero moments only: a page headline, the report score. Everything else is Geist (`font-sans`) or Geist Mono (`font-mono`).
- Ember (`ember`) marks live things only: the timer, streaming, focus, selection.
- MockMate is practice only. No screen presents a result as a hiring decision, and nothing about a person is kept across sessions (ADR 0012).
