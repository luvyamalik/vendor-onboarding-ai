# Vendor Onboarding AI

India-only private limited vendor onboarding with a React portal, FastAPI API, Postgres worker, Supabase Storage, Tesseract OCR, and Groq extraction.

`ARCHITECTURE.md` is the design source of truth. Deployment targets are Vercel for the frontend, Render Docker for the API and worker, and Supabase for Postgres and private document storage.

## Local development

1. Copy `backend/.env.example` to untracked `backend/.env` and fill development values, including demo seed passwords if you will reseed.
2. Copy `frontend/.env.example` to untracked `frontend/.env`.
3. Start the API from `backend/` with the local virtualenv or system Python.
4. Start the frontend from `frontend/` with `npm run dev`.
5. Do not start an unrestricted worker against the shared development database.
6. Open `http://localhost:5173/` to start a guest reviewer session. Use `/login` for seeded vendor and admin accounts.

Development uses `APP_ENV=development`. Demo uses `APP_ENV=demo` and never loads `backend/.env`. Public reviewers receive a unique guest vendor JWT. The same session can switch between the vendor portal and a scoped admin portal. Reviewers should upload sample documents only.

## Demo / production deployment

See `phases/Phase_10_Security_Monitoring_and_Production_Deployment/DEPLOYMENT.md`.

Required separation:

- Distinct JWT and audit-hash secrets from development
- A separate Supabase project from the development database
- Private `vendor-docs` bucket
- Frontend `VITE_API_BASE_URL` pointing at the Render API
- Backend `CORS_ORIGINS` set to the Vercel HTTPS origin
- Documents stored only in Supabase Storage, never on Render local disk

Do not commit `.env` files or place backend secrets in the frontend bundle.
