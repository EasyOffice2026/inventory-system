# Nexera Inventory

Photo-first raw-material inventory (stones and fabrics) for Nexera clients. Standalone product: own repo, database and deployment.

- `backend/` FastAPI + SQLAlchemy (SQLite on the Fly volume, or `DATABASE_URL`)
- `frontend/` React + Vite + Tailwind (English / Arabic)

## Develop

```bash
cd backend && python -m venv .venv && .venv/bin/pip install . pytest httpx && .venv/bin/python -m pytest -q
INIT_OWNER_USERNAME=owner INIT_OWNER_PASSWORD=changeme123 .venv/bin/uvicorn app.main:app --reload --port 8000
cd frontend && npm ci && npm run dev   # proxies /api to :8000
```

## Deploy

`fly deploy` (app `nexera-inventory`, volume `inventory_data` at `/data`). Secrets: `JWT_SECRET`, and for the first boot `INIT_OWNER_USERNAME`, `INIT_OWNER_PASSWORD`, `INIT_OWNER_NAME`, `INIT_COMPANY_NAME`, `INIT_COMPANY_NAME_AR`.
