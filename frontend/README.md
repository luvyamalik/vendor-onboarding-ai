# Vendor portal frontend

Phase 8 vendor portal implemented with Vite, React, TypeScript, React Router, and Tailwind CSS.

Routes:

- `/login`
- `/vendor/submit`
- `/vendor/status`
- `/vendor/resubmit`
- `/vendor/history`

## Setup

1. Set backend `CORS_ORIGINS=http://localhost:5173`.
2. Start FastAPI on port 8000. Do not start an unrestricted worker against the shared queue.
3. From `frontend/`:

```text
copy .env.example .env
npm install
npm run dev
```

The app expects the FastAPI backend at `VITE_API_BASE_URL`. The example value is `http://localhost:8000`.

Production build:

```text
npm run build
```

JWT is stored in `sessionStorage` for the MVP. Any script on this origin can read that token.
