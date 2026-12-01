# 0014 · The web UI is a Next.js + Tailwind app in `web/`, UI only for now

**Date:** Week 13 · **Decided by:** PhkhakadzeJumber, reviewed like any product change · **Supersedes:** the Frontend lines of `0002-system-design.md`

**Context.** `0002` planned a FastAPI-served static page with no framework and no build step, moving to React only "when the static page outgrows itself". The redesigned UI in Figma ("MockMate — Redesign (Quiet)": Session start, Interview room, Session report, Sign in, Create account) has five screens, shared components, a code editor and a design-token system. That is past the point a hand-written static page holds well, so the move `0002` anticipated is now.

**Decision.**
- The web UI lives in `web/`: **Next.js** (App Router, TypeScript) and **Tailwind CSS v4**, scaffolded with `create-next-app`. Next.js serves it on its own port; FastAPI is unchanged.
- **Design tokens come from Figma.** The variable collection "MockMate v2 · Quiet" is the Tailwind theme in `web/src/app/globals.css`, one-to-one, with the Figma name next to each token. Fonts load through `next/font`: Geist, Geist Mono, and Instrument Serif for hero moments only.
- **Components match the Figma components:** `Logo` (Logo v2), `Button` (Button v2), `Tag` (Tag v2), `TopBar` (TopBar v2). `/design` renders them as a living style guide.
- **UI only for now: no API calls.** The screens arrive with sample data in a second pull request. Wiring them to `/api/v1/sessions` and the streamed turn is a later slice; FastAPI already allows the web origin (`CORS_ORIGINS`, CORS middleware from #42).
- **The code editor is CodeMirror 6** (second pull request), themed with the same tokens.
- **Tests run on Jest through `next/jest`,** Next.js's built-in Jest configuration, with Testing Library. No Vite, Vitest or Babel config.

**Alternatives.**
- **Keep the static page (`0002`).** Rejected: five screens with shared components and an editor would mean hand-rolled templating and duplicated markup.
- **React + Vite (`0002`'s original migration target).** Rejected: the team asked for Next.js and Tailwind, and for no Vite. Next.js also gives routing, font loading and static prerendering without extra setup.
- **Vitest for tests.** Tried first and removed: it runs on Vite.

**Consequences.**
- New dependencies, all inside `web/`: `next`, `react` and `react-dom`; and in development `tailwindcss`, `typescript`, `eslint`, `jest` and Testing Library. Nothing changes in `requirements.txt` or the Python app.
- `npm audit` reports 18 moderate findings, all in Jest's development tooling (old `glob` and `minimatch`). None ship to the browser. `npm audit fix --force` would downgrade Jest, so they wait for an upstream Jest release.
- CI does not run the web checks yet. Adding a job means editing `.github/workflows/`, which `AGENTS.md` says to ask about first. Until then, `npm test`, `npm run lint`, `npm run typecheck` and `npm run build` in `web/` are run before each web pull request.
- Next.js 16 changed APIs from older versions. The matching documentation ships in `web/node_modules/next/dist/docs/`, and that is the reference for this code.
