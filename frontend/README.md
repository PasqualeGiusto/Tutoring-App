# Regents Tutor -- frontend

Next.js (app router) + TypeScript. Plain SVG for the whiteboard, no
component library -- see `/CLAUDE.md`.

## Setup

```bash
cd frontend
cp .env.local.example .env.local
pnpm install
pnpm dev
```

This is currently a Stage 0 placeholder shell (`app/page.tsx` just pings
the backend's `/health`) -- the real whiteboard UI arrives in Stage 5.

## Status

Verified working: `pnpm install` + `pnpm dev` starts Next.js 14.2.35 on
`http://localhost:3000` (HTTP 200) against Node v24.18.0 / pnpm 11.17.0,
installed via `nvm` (`nvm install --lts`, `corepack enable`). Node wasn't
present on this machine before Stage 0 -- if you're on a fresh machine and
`pnpm`/`node` aren't found, install `nvm` first:
<https://github.com/nvm-sh/nvm>, then `nvm install --lts && corepack enable`.
