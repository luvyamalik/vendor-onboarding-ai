# Phase 10 deployment guide

This guide deploys the architecture stack:

```text
Browser → Vercel React → Render Docker FastAPI → Supabase Postgres / Storage
                      → Render Docker worker → Tesseract + Groq
```

A dedicated Render worker is the intended topology. Use `backend/start-colocated.sh` only if a second Render service is not feasible.

## What is already prepared

- `backend/Dockerfile` installs Python dependencies, Tesseract, and English language data
- `backend/start-api.sh`, `backend/start-worker.sh`, `backend/start-colocated.sh`
- `render.yaml` for the API web service and dedicated worker
- `frontend/vercel.json` for SPA routing
- Demo env loading that refuses the configured development Supabase project

## Required accounts and secrets

These values were not available in this workspace during Phase 10. Missing local credentials do not prove the accounts are absent.

1. A **separate** Supabase project for demo/production, not `db.vobhdrkxjsuufhzojnlw.supabase.co`
2. Demo `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`
3. Independently generated `JWT_SECRET` and `AUDIT_HASH_KEY`, each at least 32 characters, different from each other and from development
4. `DEVELOPMENT_SUPABASE_PROJECT_REF=vobhdrkxjsuufhzojnlw` or `DEVELOPMENT_DATABASE_HOST=db.vobhdrkxjsuufhzojnlw.supabase.co`
5. `DEVELOPMENT_JWT_SECRET_SHA256` and `DEVELOPMENT_AUDIT_HASH_KEY_SHA256`, the SHA-256 hex digests of the development secrets
6. `GROQ_API_KEY`
7. Render account access, or `RENDER_API_KEY`
8. Vercel account access, or `VERCEL_TOKEN`
9. Docker Desktop with WSL2, or a Render build of this repository
10. A Git remote. This repository currently has no `origin`. Do not push without approval.

## Supabase demo setup

1. Create the separate project.
2. From the repo root, with demo credentials in the process environment or untracked `backend/.env.demo`:

```text
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py --demo --check-env
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py --demo
python -m app.seed.seed_demo --demo
```

Run the seed command from `backend/`. Set `SEED_VENDOR_PASSWORD`, `SEED_VENDOR2_PASSWORD`, and `SEED_ADMIN_PASSWORD` first. Each password must be at least 12 characters, must not be weak or a placeholder, and all three must be different. Do not commit those values.

3. Create a **private** Storage bucket named `vendor-docs` with a 5 MB limit and PDF/JPEG/PNG MIME types.
4. Confirm the bucket `public` flag is false.

`--demo` refuses to apply migrations or seed if `DATABASE_URL` or `SUPABASE_URL` targets the configured development project. The development project is identified by `DEVELOPMENT_SUPABASE_PROJECT_REF` or `DEVELOPMENT_DATABASE_HOST`, not by reading `backend/.env`.

## Docker image

```text
docker build -t vendor-onboarding-api ./backend
docker run --rm vendor-onboarding-api tesseract --list-langs
```

`eng` must be listed. The image does not copy `.env` files.

## Render

1. Connect the approved Git remote, or build from this Dockerfile.
2. Create the API as a Docker web service using `./start-api.sh`.
3. Create the worker as a Docker worker using `./start-worker.sh`.
4. Set `APP_ENV=demo` and the demo secrets on **both** services.
5. Set the development project ref/host and the development secret SHA-256 fingerprints on **both** services.
6. Set API `CORS_ORIGINS` to the Vercel URL.
7. Keep `FORWARDED_ALLOW_IPS` on the private Render proxy and Cloudflare ranges. Do not set it to `*`.
8. Health check path: `/api/health`.
9. Do not attach a persistent disk for documents.

If only one Render service is possible, set the start command to `./start-colocated.sh` and record that fallback.

## Vercel

1. Set the project root to `frontend/`.
2. Set `VITE_API_BASE_URL` to the Render API URL.
3. Do not add backend secrets to Vercel.
4. After deploy, add the Vercel origin to Render `CORS_ORIGINS` if it was not known earlier.

## Smoke tests

After both services are live:

1. `GET /api/health` returns database, storage, Tesseract, and `eng` as `ok`
2. `GET /api/health/worker` shows a fresh heartbeat
3. Opening the deployed frontend `/` creates a guest vendor session and lands on `/vendor/submit`
4. `/login` still accepts seeded vendor and admin credentials
5. Vendor and admin login succeed on the deployed frontend
6. One digital PDF packet and one image/scanned packet reach a terminal decision
7. Admin can open a signed document preview
8. Vendor A cannot fetch vendor B's document URL
9. A guest session can review only its own demo submissions and cannot open seeded or other vendors' admin records
10. CORS allows only the configured frontend origin

Do not run these smoke tests against the development database. Do not start an unrestricted worker on the shared development queue.
