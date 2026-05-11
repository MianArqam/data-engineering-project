# Hybrid Soccer — React showcase

Premium front-end layered on top of the exact same Postgres marts/live tables surfaced by FastAPI routes in `web/backend/app.py`.

| Command | Purpose |
|---------|---------|
| `npm install` | install React/Vite toolchain |
| `npm run dev` | hot-reload SPA at `http://localhost:5173/ui/` (proxies `/api` → `:8000`) |
| `npm run build` | emits static assets consumed by uvicorn (`web/frontend/dist`) |
| `npm run preview` | smoke-test the production bundle locally |

`vite.config.ts` pins `base: "/ui/"` so deployments can coexist with FastAPI `/docs` plus `/openapi.json` without collisions.
