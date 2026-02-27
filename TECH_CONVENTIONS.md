# Technical Conventions & Standards

## 1. Frontend (Next.js)
* **Framework:** Strictly use Next.js 14 with the `app/` router. Do NOT use the `pages/` directory.
* **Styling:** Use Tailwind CSS. Utilize `shadcn/ui` for standardized components.
* **State:** Use Zustand for global state if needed, React Query for server state.
* **Auth:** Clerk is the sole authentication provider for the frontend.

## 2. Backend (FastAPI)
* **Framework:** Python 3.12+ with FastAPI.
* **Concurrency:** ALL endpoints and I/O bound functions (database calls, external API requests) MUST be `async`. Use `await` properly.
* **Type Hinting:** Strict Python type hinting is mandatory using Pydantic models for all request/response validation.
* **Structure:** Decouple routes from business logic. Keep the LangGraph agent logic in a separate `/agents` directory, away from the API `/routes`.

## 3. Database (Supabase)
* **Access:** Use the official Supabase Python client.
* **Security:** Use Row Level Security (RLS) policies where applicable, but backend FastAPI service-role keys bypass this for automated background tasks.

## 4. Agent Architecture (LangGraph)
* State must be explicitly defined using Python `TypedDict`.
* Nodes must be pure functions that take a state and return a state update.
* Always include a fallback/error-handling node for API timeouts.