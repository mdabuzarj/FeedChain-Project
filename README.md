# FeedChain – Food Rescue & Distribution System

**Personal portfolio copy** — maintained by Mohammed Abuzar J.

FeedChain began as a collaborative project. This repository highlights my work on the current implementation while preserving the project's history and attribution.

**Live demo:** _add your Vercel URL_ · **API docs:** _add your Render URL_/docs

## What I implemented in this version

- Email/password authentication with bcrypt password hashing, JWT sessions, role checks, NGO approval, and an admin creation script.
- Food rescue lifecycle APIs for posts, exclusive claims, ownership checks, pickup OTP verification, and distribution impact tracking.
- Supabase/PostgreSQL schema and constraints, plus 32 backend tests covering authentication, security, and lifecycle flows.
- Frontend integration with the real API, including donor, NGO, admin, and impact views.
- CI, Docker, Render, and Vercel configuration for build and deployment.

## Problem

Large amounts of edible food are wasted daily while NGOs struggle to source food reliably.
Most platforms stop at *listing* food. FeedChain enforces the **whole lifecycle** — post, claim,
verified pickup, distribution, impact — so every rescue is accountable and measurable.

## How it works

```
Donor posts food ──► Verified NGO claims it ──► NGO starts pickup (one-time code is generated)
        ▲                  (DB-level lock)                      │
        │                                          Donor reads the code to the NGO in person
        │                                                       ▼
   Impact stats ◄── NGO records people served ◄── NGO enters the code ► pickup verified
```

Post status: `POSTED → CLAIMED → PICKED → CLOSED` (a cancelled claim returns the post to `POSTED`).

## Features

- **Role-based access** – Donor / NGO / Admin, enforced on every endpoint.
- **Email + password auth** – bcrypt-hashed passwords, JWT bearer tokens. Admins can't self-register.
- **NGO verification** – new NGOs must be approved by an admin before they can claim food.
- **Race-condition-safe claiming** – a partial unique index on `claims(food_post_id)` guarantees at most one active claim per post, even if two NGOs click at the same moment.
- **OTP pickup verification** – random 6-digit code, 30-minute expiry, locked after 5 wrong attempts. The donor sees the code; the NGO must collect it in person.
- **Ownership checks** – an NGO can only pickup / verify / cancel / distribute its own claims.
- **Nearby discovery** – haversine distance filtering (default 25 km) sorted nearest-first, using the browser's location.
- **Impact tracking** – people served and distributions, shown on a public impact page.
- **Admin dashboard** – NGO approvals plus an overview of all posts and claims.

## Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic |
| Database | PostgreSQL (Supabase) – schema in [`backend/schema.sql`](backend/schema.sql) |
| Auth | bcrypt + JWT (PyJWT) |
| Frontend | React 18, TypeScript, Vite, React Router |
| Testing | pytest (32 tests, in-memory DB fake), GitHub Actions CI |
| Deployment | Render (API, Docker) · Vercel (frontend) · Supabase (DB) |

## Project structure

```
backend/
  app/core        config, JWT/bcrypt, lazy Supabase client
  app/routers     auth, food_posts, claims, distribution, impact, admin
  app/schemas     request/response models
  schema.sql      database schema + constraints
  scripts/        create_admin.py
  tests/          unit + API tests
frontend/src      pages (Donor, Ngo, Admin, Impact, Login, Register), api client, auth context
```

## API summary

| Method & path | Who | Purpose |
| --- | --- | --- |
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | public / any | Account + session |
| `POST /food-posts`, `GET /food-posts/my` | donor | Create / list own posts |
| `GET /food-posts/nearby?lat&lng&radius_km` | NGO | Discover open food, nearest first |
| `POST /food-posts/{id}/claim` | verified NGO | Claim (exclusive) |
| `GET /claims/my`, `GET /claims/for-donor` | NGO / donor | Claims (donor view includes the pending pickup code) |
| `POST /claims/{id}/pickup` · `/verify` · `/cancel` · `/distribute` | owning NGO | Lifecycle steps |
| `GET /impact/summary` | public | Aggregate impact |
| `GET /admin/overview`, `GET /admin/ngos`, `POST /admin/ngos/{id}/verify` | admin | Oversight + NGO approval |

Interactive docs are served at `/docs`.

## Run locally

**1. Database** – create a free Supabase project, open the SQL editor and run `backend/schema.sql`.

**2. Backend**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env        # fill in SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, JWT_SECRET_KEY
python scripts/create_admin.py admin@example.com 'ChangeMe123'
uvicorn app.main:app --reload
```

**3. Frontend**

```bash
cd frontend
cp .env.example .env        # VITE_API_URL=http://localhost:8000
npm install
npm run dev                 # http://localhost:5173
```

**Tests:** `cd backend && pytest -q` (no database or network needed).

## Deploy

1. **Supabase** – run `backend/schema.sql`; copy the project URL and the *service_role* key (server-side only — never expose it in the frontend).
2. **API on Render** – New → Blueprint → select this repo (uses `render.yaml`). Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` and `CORS_ORIGINS` (your Vercel URL). Then, in the Render shell, run `python scripts/create_admin.py <email> <password>`.
3. **Frontend on Vercel** – import the repo, set *Root Directory* to `frontend`, add `VITE_API_URL=https://<your-render-service>.onrender.com`. `vercel.json` handles SPA routing.
4. Update `CORS_ORIGINS` on Render if your Vercel URL changes, then redeploy.

> Render's free tier sleeps after inactivity, so the first request can take ~30–60 s.

## Security notes

- Secrets live in environment variables only; `.env` is git-ignored.
- `JWT_SECRET_KEY` is mandatory when `ENV=production`.
- Role-only demo login is **off** unless `ALLOW_DEMO_LOGIN=true` (local demos only).
- Tables have Row Level Security enabled; the API accesses them via the server-side service key.

## Possible next steps

Login rate-limiting, password reset by email, SMS delivery of the pickup code, photo proof of distribution, map view of nearby posts.

## License

MIT (hackathon / educational use)
