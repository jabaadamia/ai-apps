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

## Where things are

- `src/app/globals.css`: the design tokens, one-to-one with the Figma variables "MockMate v2 · Quiet".
- `src/components/`: `Logo`, `Button`, `Tag`, `TopBar`, matching the Figma components.
- `/design`: the living style guide.

## Rules

- Instrument Serif (`font-serif`) is for hero moments only: a page headline, the report score. Everything else is Geist (`font-sans`) or Geist Mono (`font-mono`).
- Ember (`ember`) marks live things only: the timer, streaming, focus, selection.
- MockMate is practice only. No screen presents a result as a hiring decision, and nothing about a person is kept across sessions (ADR 0012).
