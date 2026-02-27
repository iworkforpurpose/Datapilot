# Project Context: DataPilot

## 1. Product Vision
DataPilot is an Automated Domain Analyst Agent for Commerce and Ad-tech. 
**Core Loop:** A user connects their data sources -> defines a schedule -> receives a boardroom-quality PPTX/PDF report via email. 
**Strict Constraint:** There are NO dashboards. Do not build UI for data visualization. The product is the emailed report. 

## 2. Phase 1 Scope (Current Focus)
We are strictly building Phase 1 ("Connect & Receive"). 
* **Domain Mode:** Commerce (Shopify, Meta Ads, GA4).
* **User Flow:** Onboard in < 10 mins, connect integrations via OAuth, set weekly/monthly schedule.
* **Output:** 8-slide PPTX and PDF emailed to the user containing real metrics and LLM-generated commentary.

## 3. Technology Stack
* **Frontend:** Next.js 14 (App Router), Tailwind CSS, shadcn/ui. (Only for onboarding and settings, NOT dashboards).
* **Backend:** FastAPI (Python 3.12, async).
* **Agent Framework:** LangGraph (Stateful multi-step graph for data fetching, metric calculation, insight generation, and report building).
* **LLM:** Claude (claude-sonnet-4-6) via Anthropic API.
* **Database:** Supabase (PostgreSQL) for users, connections, schedules, and report logs.
* **Authentication:** Clerk (User auth) + Custom OAuth flows stored in Doppler (Integration auth).
* **Background Tasks:** Celery + Redis for scheduling reports.
* **Report Generation:** `python-pptx` (PPTX generation) + LibreOffice headless (PDF conversion).
* **Email:** Resend API.

## 4. Key Architectural Directives for AI Agents
1. **Separation of Concerns:** The LLM does NOT calculate metrics. Python calculates the metrics and passes the structured data to the LLM solely for writing commentary. This prevents hallucination.
2. **Security:** Never store integration OAuth tokens in plain text in the database. Use Doppler.
3. **Resilience:** Use LangGraph to build retry logic into the API data fetching nodes.