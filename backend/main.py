"""
Coca-Cola World Cup 2026 AI Command Center — Backend API
"""

import os
import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s - %(message)s")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from config import settings
from database import init_db
from routers import counterfeit, domains, ambush, sentiment, dashboard, chat

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="AI-powered brand protection platform for Coca-Cola's FIFA World Cup 2026 sponsorship.",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(dashboard.router, prefix=settings.API_PREFIX)
app.include_router(counterfeit.router, prefix=settings.API_PREFIX)
app.include_router(domains.router, prefix=settings.API_PREFIX)
app.include_router(ambush.router, prefix=settings.API_PREFIX)
app.include_router(sentiment.router, prefix=settings.API_PREFIX)
app.include_router(chat.router, prefix=settings.API_PREFIX)


@app.on_event("startup")
def on_startup():
    init_db()
    # Skip background scans in serverless — no persistent threads
    if os.environ.get("VERCEL"):
        return
    # Kick off background scans + periodic refresh for all modules
    from modules import sentiment_monitor, domain_monitor, ambush_detector
    from modules.counterfeit_detector import start_periodic_refresh as start_counterfeit_refresh
    sentiment_monitor.start_periodic_refresh()
    domain_monitor.start_periodic_refresh()
    start_counterfeit_refresh()
    ambush_detector.start_periodic_refresh()


@app.get("/")
def root():
    return {
        "name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "demo_mode": settings.DEMO_MODE,
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}
