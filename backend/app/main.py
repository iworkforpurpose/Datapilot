from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import health, integrations, reports

app = FastAPI(
    title="DataPilot API",
    description="Automated Domain Analyst Agent for Commerce and Ad-tech.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "https://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(integrations.router)
app.include_router(reports.router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "datapilot-backend"}
