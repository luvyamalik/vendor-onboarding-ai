# VeriCorp frontend

Vendor and admin portals implemented with Vite, React, TypeScript, React Router, and Tailwind CSS.

## Vendor routes

- `/` creates or restores a guest reviewer session and opens `/vendor/submit`
- `/login`
- `/vendor/submit`
- `/vendor/status`
- `/vendor/resubmit`
- `/vendor/history`

## Admin routes

- `/admin/dashboard`
- `/admin/queue`
- `/admin/submissions/:id`
- `/admin/submissions/:id/reveal`
- `/admin/audit`
- `/admin/vendors`
- `/admin/profile`

Admin login uses the same `/login` page. Admin accounts are routed to `/admin/dashboard`. Seeded vendor accounts cannot open admin pages. Guest reviewer sessions can switch between the vendor portal and a scoped admin portal. Admin actions for those sessions are limited to submissions created in the same guest session.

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
npm test
```

JWT is stored in `sessionStorage` for the MVP. Any script on this origin can read that token.

## Demo / production

Deploy this directory to Vercel. Set only `VITE_API_BASE_URL` to the Render API URL. See `frontend/.env.production.example` and `frontend/vercel.json`. Do not add backend secrets to the frontend environment.
