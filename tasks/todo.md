# DataPilot Execution Tracker

## Phase 1: Connect & Receive

### Day 1-3: Foundation & DB (Current)
> 📋 Plan file: `foundation-db.md` | Schema: `supabase_schema.sql`

#### 1. Project Initialization
- [x] `npx create-next-app@latest ./frontend` — App Router, TypeScript, Tailwind, ESLint, `src/` disabled
- [x] Install frontend deps: `@clerk/nextjs`, `@supabase/supabase-js`, `zustand`, `@tanstack/react-query`, `svix`
- [x] Init shadcn/ui: `npx shadcn-ui@latest init` + add button, card, input, label components
- [x] Create `frontend/.env.local` with Clerk + Supabase + API URL placeholders
- [x] Create FastAPI backend: `mkdir -p backend/app/{routes,services,models,db,auth,agents}` + `pyproject.toml`
- [x] Install backend deps: `fastapi`, `uvicorn`, `supabase`, `pydantic-settings`, `httpx`, `python-jose[cryptography]`
- [x] Create `backend/.env` with Supabase + Clerk + Doppler placeholders
- [ ] Verify: `npm run dev` boots at :3000, `uvicorn app.main:app` boots at :8000

#### 2. Database Schema Deployment
- [ ] Create Supabase project (via dashboard or CLI)
- [ ] Run `supabase_schema.sql` in Supabase SQL Editor
- [ ] Verify: All 6 tables exist (users, workspaces, workspace_members, integrations, schedules, report_logs)
- [ ] Verify: All ENUM types created (integration_provider, integration_status, schedule_frequency, etc.)
- [ ] Verify: RLS policies active on all tables
- [ ] Verify: `updated_at` trigger fires on UPDATE (manual test with a dummy row)

#### 3. Clerk Auth Integration (Frontend)
- [ ] Create Clerk application (dev mode) at clerk.com
- [ ] Set `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` and `CLERK_SECRET_KEY` in `.env.local`
- [ ] Set `NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in` and `NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up`
- [x] Set `NEXT_PUBLIC_CLERK_AFTER_SIGN_UP_URL=/onboarding`
- [x] Wrap root `layout.tsx` with `<ClerkProvider>`
- [x] Create `proxy.ts` — protect `/onboarding/*` and `/dashboard/*`, allow `/`, `/sign-in`, `/sign-up`, `/api/webhooks/*`
- [x] Create `/sign-in/[[...sign-in]]/page.tsx` with Clerk `<SignIn />` component
- [x] Create `/sign-up/[[...sign-up]]/page.tsx` with Clerk `<SignUp />` component
- [ ] Verify: Sign up works, sign in works, protected routes redirect to sign-in

#### 4. Clerk Webhook → Supabase User Sync
- [x] Enable `user.created` and `user.updated` webhooks in Clerk dashboard
- [x] Set webhook endpoint to `<ngrok_url>/api/webhooks/clerk` (use ngrok for local dev)
- [x] Create `app/api/webhooks/clerk/route.ts` — verify Svix signature, upsert user in Supabase
- [x] Create `lib/supabase/server.ts` — server-side Supabase client with service-role key
- [x] Verify: Sign up a test user → webhook fires → row appears in `users` table

#### 5. FastAPI Backend Foundation
- [ ] Create `app/main.py` — FastAPI app with CORS (allow frontend origin), `/health` endpoint
- [ ] Create `app/config.py` — Pydantic Settings loading from `.env`
- [ ] Create `app/db/supabase.py` — Supabase client singleton (service-role key)
- [ ] Create `app/auth/clerk.py` — Clerk JWT verification dependency (fetch JWKS, verify token)
- [ ] Verify: `GET /health` returns `{"status": "ok"}`, auth dependency rejects invalid tokens

#### 6. Workspace Creation Flow
- [ ] Create `app/models/workspace.py` — Pydantic: `WorkspaceCreate(name, slug)`, `WorkspaceResponse`
- [ ] Create `app/services/workspace_service.py` — `create_workspace()`: insert workspace + member row
- [ ] Create `app/routes/workspaces.py` — `POST /api/v1/workspaces` (auth required)
- [x] Create frontend `components/onboarding-form.tsx` — Company/Brand Name input + submit
- [x] Create frontend `app/onboarding/page.tsx` — workspace form page
- [x] Implement `app/onboarding/actions.ts` Server Action — insert `workspaces` then `workspace_members` (`role='owner'`) and redirect to `/dashboard`
- [ ] Create `stores/workspace-store.ts` — Zustand store for active workspace ID
- [ ] Create `lib/api.ts` — fetch wrapper with Clerk token in Authorization header
- [x] Wire onboarding form submit → Server Action → `/dashboard` redirect
- [ ] Verify: Full flow works end-to-end (sign up → webhook → workspace form → DB rows created)

#### 7. Route Guard Logic
- [ ] On authenticated pages, check if user has a workspace (query Supabase or FastAPI)
- [ ] No workspace → redirect to `/onboarding/workspace`
- [ ] Workspace exists, no integrations → redirect to `/onboarding/integrations`
- [ ] Everything set up → show `/dashboard`
- [ ] Verify: New user always lands on workspace creation, returning user goes to dashboard

---

### Day 4-7: Integrations
> 📋 Plan file: `integrations-plan.md`

#### 1. Integration Foundation (Base Class + Exceptions + Config)
- [x] Create `backend/app/integrations/__init__.py`
- [x] Create `backend/app/integrations/base.py` — `BaseIntegration` ABC with `load_credentials()`, `refresh_token()`, `test_connection()`, `fetch()` abstract methods
- [x] Create `backend/app/integrations/exceptions.py` — `IntegrationError`, `TokenRefreshError`, `IntegrationConnectionError`, `DataFetchError`, `RateLimitError`
- [x] Add new env vars to `backend/app/config.py` — `SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET`, `META_APP_ID`, `META_APP_SECRET`, `DOPPLER_PROJECT`, `DOPPLER_CONFIG`, `OAUTH_STATE_SECRET`, `FRONTEND_URL`
- [x] Add `pandas>=2.1.0`, `google-analytics-data>=0.18.0`, `cryptography>=41.0.0` to `requirements.txt`
- [x] Verify: `BaseIntegration` cannot be instantiated directly (ABC enforcement)

#### 2. Doppler Client
- [x] Create `backend/app/integrations/doppler.py` — `DopplerClient` with `get_secret()`, `set_secret()`, `delete_secret()` methods
- [x] Implement secret naming convention: `{PROVIDER}_{WORKSPACE_SHORT_ID}` (e.g., `SHOPIFY_ws_a1b2c3`)
- [ ] Verify: Can set and retrieve a test secret from Doppler API

#### 3. Shopify OAuth + Data Fetcher
- [x] Create `backend/app/integrations/shopify/__init__.py`
- [x] Create `backend/app/integrations/shopify/oauth.py` — `build_auth_url()`, `exchange_code_for_token()` using Shopify OAuth 2.0
- [x] Create `backend/app/integrations/shopify/fetcher.py` — `ShopifyIntegration(BaseIntegration)` implementing all 4 abstract methods
- [x] Create `backend/app/integrations/shopify/normalizer.py` — `normalize_orders()` → `shopify_orders` DataFrame, `normalize_products()` → `shopify_products` DataFrame
- [x] Implement cursor-based pagination for orders endpoint (handle stores with 100k+ orders)
- [x] Implement rate limit tracking via `X-Shopify-Shop-Api-Call-Limit` header
- [ ] Verify: `test_connection()` succeeds with valid Shopify credentials
- [ ] Verify: `fetch()` returns a dict with `"orders"` and `"products"` DataFrames matching the schema in `integrations-plan.md`

#### 4. Meta Ads OAuth + Data Fetcher
- [x] Create `backend/app/integrations/meta/__init__.py`
- [x] Create `backend/app/integrations/meta/oauth.py` — `build_auth_url()`, `exchange_code_for_token()`, `exchange_for_long_lived_token()` using Facebook Login OAuth
- [x] Create `backend/app/integrations/meta/fetcher.py` — `MetaAdsIntegration(BaseIntegration)` implementing all 4 abstract methods
- [x] Create `backend/app/integrations/meta/normalizer.py` — `normalize_campaigns()` → `meta_campaigns` DataFrame
- [x] Implement long-lived token exchange (short-lived 1hr → long-lived 60-day)
- [x] Implement `refresh_token()` — exchange expiring long-lived token for a new one
- [x] Handle `actions[]` array parsing for conversions (purchases, add_to_cart, etc.)
- [ ] Verify: `test_connection()` succeeds with valid Meta credentials
- [ ] Verify: `fetch()` returns `"campaigns"` DataFrame with ROAS correctly calculated

#### 5. GA4 Service Account Connector
- [x] Create `backend/app/integrations/ga4/__init__.py`
- [x] Create `backend/app/integrations/ga4/connector.py` — `GA4Integration(BaseIntegration)` using service account auth (not OAuth redirect)
- [x] Create `backend/app/integrations/ga4/normalizer.py` — `normalize_analytics()` → `ga4_analytics` DataFrame
- [x] Implement service account JSON upload + validation endpoint (validate `project_id`, `private_key`, `client_email` fields)
- [x] Implement `test_connection()` — run a 1-row test report via Analytics Data API
- [ ] Verify: `fetch()` returns `"analytics"` DataFrame with correct dimension breakdowns (source/medium, device, country)

#### 6. FastAPI Integration Routes + Frontend Cards
- [x] Create `backend/app/routes/integrations.py` — routes: `POST /{provider}/connect`, `GET /{provider}/callback`, `POST /{provider}/test`, `DELETE /{provider}/disconnect`, `GET /`
- [x] Implement OAuth `state` parameter encryption/decryption (workspace_id + nonce + timestamp, CSRF protection)
- [x] Register integration router in `app/main.py` under `/api/v1/integrations` prefix
- [x] Create `backend/app/models/integration.py` — Pydantic models: `IntegrationConnectRequest`, `IntegrationResponse`, `OAuthCallbackParams`
- [x] Create `backend/app/services/integration_service.py` — scaffold OAuth flow orchestration, Doppler hooks, and callback handling
- [x] Create frontend `components/integration-card.tsx` — card per provider with Connect/Disconnect/Status display
- [x] Create frontend `app/dashboard/integrations/page.tsx` — shows 3 integration cards (Shopify, Meta Ads, GA4)
- [x] Wire frontend Connect button → backend `/connect` → OAuth redirect → callback → status update
- [ ] Verify: Full OAuth round-trip works for Shopify (connect → callback → token in Doppler → status=connected in Supabase)

### Day 8-10: Agent Brain (LangGraph Engine)
> 📋 Plan file: `agent-plan.md`

#### 1. State Definition & Project Scaffolding
- [ ] Install new deps: `langgraph>=0.2.0`, `langchain-anthropic>=0.3.0`, `anthropic>=0.40.0`
- [x] Add `ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `CLAUDE_MAX_TOKENS`, `CLAUDE_TEMPERATURE` to `backend/app/config.py`
- [x] Create `backend/app/agents/state.py` — `DataPilotState(TypedDict)` with all fields: workspace_id, date range, raw DataFrames, computed_metrics, llm_commentary, report_payload, errors
- [x] Create `backend/app/agents/state.py` — `ProviderStatus` enum (CONNECTED, SKIPPED, FETCH_FAILED, TOKEN_EXPIRED) and `ProviderResult(TypedDict)`
- [x] Create directory structure: `backend/app/agents/{nodes,metrics,prompts}/` with `__init__.py` files
- [ ] Verify: `from app.agents.state import DataPilotState` imports cleanly

#### 2. Data Ingestion Node
- [x] Create `backend/app/agents/nodes/ingestion.py` — `async def data_ingestion_node(state: DataPilotState) -> dict`
- [x] Implement per-provider fetch loop: for each provider in `connected_providers`, instantiate the correct fetcher (ShopifyIntegration / MetaAdsIntegration / GA4Integration)
- [x] Implement per-provider error isolation: wrap each `.fetch()` call in try/except, map exceptions to ProviderStatus (IntegrationConnectionError → TOKEN_EXPIRED, DataFetchError → FETCH_FAILED, etc.)
- [x] Implement parallel fetching: use `asyncio.gather(*tasks, return_exceptions=True)` for all 3 providers
- [x] Write empty DataFrames for disconnected/failed providers using existing `_empty_*_df()` factories
- [ ] Verify: Node returns correct state update shape with provider_results and all 4 DataFrame keys

#### 3. Metric Calculation Node (Pure Pandas — NO LLM)
- [x] Create `backend/app/agents/metrics/commerce.py` — `compute_commerce_metrics(orders_df, products_df) -> dict`
- [x] Implement commerce metrics: total_revenue, total_orders, AOV, refund_rate, repeat_customer_rate, revenue_by_day, top_products (top 10), fulfillment_breakdown, channel_breakdown, avg_items_per_order, discount_rate, cancellation_rate
- [x] Create `backend/app/agents/metrics/advertising.py` — `compute_advertising_metrics(campaigns_df) -> dict`
- [x] Implement advertising metrics: total_spend, total_impressions, total_clicks, overall_ctr, overall_cpc, total_purchases, total_purchase_value, blended_roas, cost_per_acquisition, top_campaigns (top 5 by ROAS), worst_campaigns (bottom 5 with spend > $50), spend_by_day, spend_by_objective
- [x] Create `backend/app/agents/metrics/web_analytics.py` — `compute_web_analytics_metrics(analytics_df) -> dict`
- [x] Implement web analytics metrics: total_sessions, total_users, new_user_rate, avg_bounce_rate (weighted), avg_session_duration (weighted), avg_pages_per_session (weighted), total_conversions, avg_conversion_rate, total_transactions, total_revenue, top_sources (top 10), device_breakdown (% shares), top_countries (top 10), sessions_by_day
- [x] Create `backend/app/agents/metrics/cross_channel.py` — `compute_cross_channel_metrics(commerce, advertising, web_analytics) -> dict | None`
- [x] Implement cross-channel metrics: ad_revenue_vs_total_revenue, cac_to_aov_ratio, meta_roas_vs_blended_roas (only if ≥2 providers connected)
- [x] Add zero-division guards to every metric formula
- [x] Ensure all return values are JSON-serializable (no DataFrames, no Timestamps — convert dates to ISO strings, round floats to 2 decimals)
- [x] Create `backend/app/agents/nodes/calculation.py` — `def metric_calculation_node(state) -> dict` that routes to the correct compute_* functions based on non-empty DataFrames
- [x] Verify: Metric node is SYNCHRONOUS (no async, no network calls)

#### 4. Insight Generation Node (Claude LLM Commentary)
- [x] Create `backend/app/agents/prompts/system_prompt.py` — DataPilot domain analyst persona with strict "no calculation" instruction
- [x] Create `backend/app/agents/prompts/commerce_prompt.py` — Commerce analysis template (revenue, order health, channels)
- [x] Create `backend/app/agents/prompts/advertising_prompt.py` — Advertising analysis template (ROAS, spend efficiency, campaign highlights)
- [x] Create `backend/app/agents/prompts/analytics_prompt.py` — Web analytics template (traffic, conversions, sources)
- [x] Create `backend/app/agents/prompts/executive_prompt.py` — Executive summary template (cross-cutting, high-level)
- [x] Create `backend/app/agents/nodes/insights.py` — `async def insight_generation_node(state) -> dict`
- [x] Implement Claude API calls: serialize `computed_metrics` sections as JSON → inject into prompt templates → call `claude-3-5-sonnet-latest` with temperature=0.3
- [x] Implement per-section commentary: executive_summary, commerce_analysis, advertising_performance, web_traffic_analysis, cross_channel_insights, recommendations, risks_and_flags
- [x] Add 60s timeout per Claude call + 1 retry with exponential backoff
- [x] If a commentary section fails, set it to "AI commentary unavailable for this section." (graceful degradation)
- [x] Verify: LLM receives ONLY pre-computed numbers (no raw DataFrames in prompt)

#### 5. Report Compilation Node
- [x] Create `backend/app/agents/nodes/compilation.py` — `def report_compilation_node(state) -> dict`
- [x] Implement slide mapping: determine which slides to include based on provider_results (max 8 slides, min 2)
- [x] Build each slide dict: slide_number, title, type, commentary (from llm_commentary), key_metrics (formatted label + value + delta), charts (type, title, data)
- [x] Add report metadata: workspace_id, period, generated_at timestamp, providers_used, providers_skipped, data_freshness
- [ ] Verify: `report_payload` is fully JSON-serializable and self-contained for PPTX builder

#### 6. Graph Wiring & Conditional Routing
- [x] Create `backend/app/agents/errors.py` — `def error_handler_node(state) -> dict` with partial-failure recovery logic
- [x] Create `backend/app/agents/graph.py` — `build_datapilot_graph() -> CompiledGraph`
- [x] Register all 5 nodes: data_ingestion, metric_calculation, insight_generation, report_compilation, error_handler
- [x] Set entry point: `data_ingestion`
- [x] Add conditional edge after data_ingestion: `route_after_ingestion()` → metric_calculation (≥1 provider ok) OR error_handler (all failed)
- [x] Add conditional edge after error_handler: `route_after_error()` → metric_calculation (partial data viable) OR END (total failure)
- [x] Add linear edges: metric_calculation → insight_generation → report_compilation → END
- [x] Create `run_report()` async function that invokes the compiled graph with initial state
- [ ] Verify: Graph compiles without errors

#### 7. Integration Testing
- [ ] Test graph with all 3 providers connected (mock fetcher responses)
- [ ] Test graph with only Shopify connected (Meta/GA4 skipped)
- [ ] Test graph with 1 provider failing (verify partial report generation)
- [ ] Test graph with all providers failing (verify clean error termination)
- [ ] Test metric calculations against known sample DataFrames (spot-check AOV, ROAS, etc.)
- [ ] Verify: Full graph execution completes in <30s with mock data

### Day 11-14: Output Pipeline
- [x] Setup python-pptx template population.
- [ ] Configure LibreOffice headless PDF export.
- [x] Set up Resend email delivery.
- [x] Create `POST /api/v1/reports/generate` endpoint (202 Accepted + BackgroundTask).
- [x] Wire reports router into `main.py`.
- [x] Build background task: LangGraph pipeline → read PPTX → Resend email with attachment.
- [x] Build premium HTML email template for report delivery.
- [x] Build failure notification email for when pipeline fails.
- [ ] Set up Celery/Redis scheduled tasks for automated recurring reports.

#### Frontend — Report Generation UI
- [x] Create `app/dashboard/reports/page.tsx` (server component — auth + workspace lookup).
- [x] Create `app/dashboard/reports/report-form.tsx` (client component — form + API call).
- [x] Install `sonner` and add `<Toaster />` to root layout.
- [x] Build provider toggle selector (Shopify / Meta Ads / GA4).
- [x] Build email input with `Mail` icon prefix.
- [x] Implement `isLoading` spinner + `isSuccess` confirmation banner.
- [x] Call `/api/v1/reports/generate` with Clerk Bearer token.
- [x] Toast notifications: success + error (destructive).
