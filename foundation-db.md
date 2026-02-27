# DataPilot: Foundation & DB Plan (Day 1-3)

## Goal
Initialize the Next.js 14 frontend and FastAPI backend projects, deploy the Supabase schema, wire up Clerk authentication, and implement the workspace creation flow — establishing the complete foundation for Phase 1.

## Project Type
**FULL-STACK** — Web frontend (Next.js 14) + Python backend (FastAPI) + Supabase PostgreSQL

## Success Criteria
- [ ] Next.js 14 dev server runs at `localhost:3000` with Clerk login/signup working
- [ ] FastAPI dev server runs at `localhost:8000` with `/health` responding 200
- [ ] Supabase schema deployed with all 6 tables, ENUMs, RLS policies, and triggers
- [ ] User signs up via Clerk → Clerk webhook fires → `users` row created in Supabase
- [ ] After signup, user is routed to workspace creation → workspace + membership row created
- [ ] Environment variables managed via `.env.local` (frontend) and `.env` (backend)

---

## Tech Stack (Rationale)

| Layer | Technology | Why |
|-------|-----------|-----|
| Frontend | Next.js 14, App Router | SSR, file-based routing, middleware for auth guards |
| Styling | Tailwind CSS + shadcn/ui | Rapid atomic styling, pre-built accessible components |
| Client State | Zustand (global) + React Query (server) | Lightweight, separation of concerns |
| Auth | Clerk | Managed auth, webhook-driven syncing, Next.js middleware |
| Backend | FastAPI (Python 3.12, async) | Async I/O, Pydantic validation, typed everywhere |
| Database | Supabase PostgreSQL | Managed Postgres, RLS, realtime, storage bucket for reports |
| Secrets | Doppler | OAuth tokens never in DB, centralized secret management |

---

## Directory Structure

### Frontend (`/frontend`)

```
frontend/
├── .env.local                          # NEXT_PUBLIC_CLERK_*, NEXT_PUBLIC_SUPABASE_*, API_URL
├── next.config.js
├── tailwind.config.ts
├── tsconfig.json
├── package.json
├── middleware.ts                        # Clerk auth middleware (protects /dashboard/*)
│
├── app/
│   ├── layout.tsx                      # Root layout: ClerkProvider, font, metadata
│   ├── page.tsx                        # Landing/marketing page (public)
│   ├── sign-in/[[...sign-in]]/
│   │   └── page.tsx                    # Clerk <SignIn /> component
│   ├── sign-up/[[...sign-up]]/
│   │   └── page.tsx                    # Clerk <SignUp /> component
│   ├── onboarding/
│   │   ├── layout.tsx                  # Onboarding shell (progress stepper)
│   │   ├── workspace/
│   │   │   └── page.tsx               # Step 1: Create workspace form
│   │   ├── integrations/
│   │   │   └── page.tsx               # Step 2: Connect data sources
│   │   └── schedule/
│   │       └── page.tsx               # Step 3: Set report schedule
│   ├── dashboard/
│   │   ├── layout.tsx                  # Authenticated shell (sidebar, nav)
│   │   ├── page.tsx                    # Overview: status of integrations + next report
│   │   └── settings/
│   │       └── page.tsx               # Manage workspace, integrations, schedule
│   └── api/
│       └── webhooks/
│           └── clerk/
│               └── route.ts           # POST handler: Clerk user.created webhook
│
├── components/
│   ├── ui/                            # shadcn/ui components (button, card, input, etc.)
│   ├── workspace-form.tsx             # Workspace creation form component
│   ├── integration-card.tsx           # Individual integration connection card
│   └── schedule-picker.tsx            # Schedule frequency/day/time picker
│
├── lib/
│   ├── supabase/
│   │   ├── client.ts                  # Supabase browser client (anon key)
│   │   └── server.ts                  # Supabase server client (service-role key)
│   ├── api.ts                         # Fetch wrapper for FastAPI backend calls
│   └── utils.ts                       # cn() helper, formatters
│
└── stores/
    └── workspace-store.ts             # Zustand store: active workspace context
```

### Backend (`/backend`)

```
backend/
├── .env                                # SUPABASE_URL, SUPABASE_SERVICE_KEY, CLERK_SECRET, DOPPLER_TOKEN
├── pyproject.toml                      # Python project config (dependencies, tools)
├── requirements.txt                    # Pinned dependencies
│
├── app/
│   ├── __init__.py
│   ├── main.py                        # FastAPI app factory, CORS, lifespan events
│   ├── config.py                      # Pydantic Settings (env var loading)
│   │
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── health.py                  # GET /health
│   │   ├── workspaces.py              # CRUD for workspaces
│   │   ├── integrations.py            # OAuth initiation, callback handling
│   │   ├── schedules.py               # CRUD for report schedules
│   │   └── reports.py                 # Manual trigger, report status/download
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── workspace_service.py       # Business logic: create workspace + member
│   │   ├── integration_service.py     # OAuth flow orchestration, Doppler storage
│   │   ├── schedule_service.py        # Schedule CRUD, next_run_at calculation
│   │   └── report_service.py          # Report generation orchestration
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── workspace.py               # Pydantic models: WorkspaceCreate, WorkspaceResponse
│   │   ├── integration.py             # Pydantic models: IntegrationCreate, IntegrationResponse
│   │   ├── schedule.py                # Pydantic models: ScheduleCreate, ScheduleResponse
│   │   └── report.py                  # Pydantic models: ReportLogResponse
│   │
│   ├── db/
│   │   ├── __init__.py
│   │   └── supabase.py                # Supabase client singleton (service-role)
│   │
│   ├── auth/
│   │   ├── __init__.py
│   │   └── clerk.py                   # Clerk JWT verification middleware/dependency
│   │
│   └── agents/                        # LangGraph agent (Phase Day 8-10, skeleton only now)
│       ├── __init__.py
│       └── README.md                  # Placeholder: "Agent logic goes here"
│
└── tests/
    ├── __init__.py
    ├── conftest.py                    # Fixtures: test Supabase client, mock Clerk
    ├── test_health.py                 # Smoke test
    └── test_workspaces.py             # Workspace creation tests
```

---

## Clerk Auth → Workspace Flow (Step-by-Step)

### Flow Overview
```
User visits /sign-up
    → Clerk handles signup (email/social)
    → Clerk fires `user.created` webhook to /api/webhooks/clerk
    → Webhook handler creates `users` row in Supabase
    → User is redirected to /onboarding/workspace
    → User fills workspace name
    → Frontend calls FastAPI POST /api/v1/workspaces
    → Backend creates `workspaces` row + `workspace_members` row (role=owner)
    → User redirected to /onboarding/integrations
```

### Step 1: Clerk Webhook Handler (`/api/webhooks/clerk/route.ts`)
1. Receive POST from Clerk (event type: `user.created`)
2. Verify webhook signature using `svix` library (Clerk uses Svix for webhook delivery)
3. Extract `id`, `email_addresses[0].email_address`, `first_name`, `last_name`, `image_url` from payload
4. Upsert into Supabase `users` table: `clerk_user_id = event.data.id`
5. Return 200 OK

### Step 2: Clerk Middleware (`middleware.ts`)
1. Use `@clerk/nextjs` middleware to protect all `/onboarding/*` and `/dashboard/*` routes
2. Public routes: `/`, `/sign-in`, `/sign-up`, `/api/webhooks/*`
3. After sign-up, Clerk redirects to `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL=/onboarding/workspace`

### Step 3: Workspace Creation Page (`/onboarding/workspace/page.tsx`)
1. User sees a form: "Name your workspace" (input field + submit button)
2. Auto-generate slug from name (lowercase, hyphenated, sanitized)
3. On submit: POST to FastAPI `POST /api/v1/workspaces` with `{ name, slug }` and Clerk JWT in Authorization header
4. On success: store workspace ID in Zustand store, redirect to `/onboarding/integrations`

### Step 4: FastAPI Workspace Endpoint (`POST /api/v1/workspaces`)
1. Extract Clerk JWT from Authorization header
2. Verify JWT using Clerk's JWKS endpoint (cache the public key)
3. Look up `users` row by `clerk_user_id` from JWT `sub` claim
4. Validate workspace name/slug (Pydantic model)
5. Insert into `workspaces` table
6. Insert into `workspace_members` table with `role='owner'`
7. Return `WorkspaceResponse` (id, name, slug, created_at)

### Step 5: Auth Guard Logic
1. On every authenticated page load, check if user has a workspace
2. If no workspace exists → redirect to `/onboarding/workspace`
3. If workspace exists but no integrations → redirect to `/onboarding/integrations`
4. If everything set up → show `/dashboard`

---

## Risk Register

| Risk | Mitigation |
|------|-----------|
| Clerk webhook delivery delay | Implement retry logic; frontend polls for user existence before workspace creation |
| Slug collision on workspace names | DB UNIQUE constraint + frontend validation with availability check |
| Supabase RLS blocking backend | Backend always uses service-role key (bypasses RLS) |
| OAuth token leakage | Tokens never touch Supabase; Doppler is the single source of truth |

---

## Done When
- [ ] Both dev servers boot cleanly (`next dev` + `uvicorn`)
- [ ] Clerk sign-up → webhook → user row appears in Supabase
- [ ] Workspace creation form → API call → workspace + member rows in DB
- [ ] Route protection works (unauthenticated users bounced to `/sign-in`)
- [ ] Schema matches `supabase_schema.sql` exactly when deployed
