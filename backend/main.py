"""
Coca-Cola World Cup 2026 AI Command Center — Backend API
"""

import os
import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(name)s - %(message)s")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from config import settings
from routers import counterfeit, domains, ambush, sentiment, dashboard, chat


# ── Edge-cache middleware (Vercel CDN) ────────────────────────────────
# Serves GET responses from Vercel's edge for `_CACHE_TTL` seconds,
# eliminating Python cold-starts for repeat visitors.

_CACHE_TTL = 120          # seconds — data refreshes every 2 min
_SHORT_TTL = 10           # for fast-changing endpoints (scan-status)
_NO_CACHE_PATHS = {"/api/v1/domains/analyze"}  # live probing, don't cache

_SHORT_CACHE_SUFFIXES = ("/scan-status",)


class EdgeCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        path = request.url.path.rstrip("/")

        # Only cache GET requests that succeed
        if request.method != "GET" or response.status_code >= 400:
            return response

        # Skip paths that should never be cached
        if path in _NO_CACHE_PATHS:
            return response

        # Determine TTL
        ttl = _SHORT_TTL if path.endswith(_SHORT_CACHE_SUFFIXES) else _CACHE_TTL

        # CDN-Cache-Control tells Vercel's edge to cache; browser sees stale-while-revalidate
        response.headers["Cache-Control"] = f"public, s-maxage={ttl}, stale-while-revalidate={ttl * 2}"
        response.headers["CDN-Cache-Control"] = f"public, s-maxage={ttl}"
        return response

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

# Edge caching (must be added AFTER CORS so headers aren't stripped)
app.add_middleware(EdgeCacheMiddleware)

# Register routers
app.include_router(dashboard.router, prefix=settings.API_PREFIX)
app.include_router(counterfeit.router, prefix=settings.API_PREFIX)
app.include_router(domains.router, prefix=settings.API_PREFIX)
app.include_router(ambush.router, prefix=settings.API_PREFIX)
app.include_router(sentiment.router, prefix=settings.API_PREFIX)
app.include_router(chat.router, prefix=settings.API_PREFIX)


@app.on_event("startup")
def on_startup():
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
