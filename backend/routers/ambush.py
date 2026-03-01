from fastapi import APIRouter, Query
from typing import Optional
from modules import ambush_detector as ambush
import asyncio
import os

router = APIRouter(prefix="/ambush", tags=["Ambush Marketing"])


@router.get("/incidents")
async def get_incidents(
    status: Optional[str] = Query(None),
    brand: Optional[str] = Query(None),
):
    """Get detected ambush marketing incidents."""
    return ambush.get_all_incidents(status=status, brand=brand)


@router.get("/summary")
async def get_summary():
    """Get ambush marketing summary stats."""
    return ambush.get_summary_stats()


@router.get("/timeline")
async def get_timeline():
    """Get competitor activity timeline."""
    return ambush.get_competitor_activity_timeline()


@router.post("/analyze")
async def analyze_content(payload: dict):
    """Analyze content for ambush marketing."""
    text = payload.get("text", "")
    brand = payload.get("brand", "")
    context = payload.get("context", {})
    return ambush.analyze_content(text, brand, context)


@router.get("/scan-status")
async def scan_status():
    """Lightweight poll endpoint - returns scan state without blocking."""
    return ambush.get_scan_status()


@router.post("/rescan")
async def rescan():
    """Trigger a background rescan and return immediately."""
    if os.environ.get("VERCEL"):
        return {
            "status": "unavailable",
            "message": "Live rescans are not available in serverless mode. Data shown is from the last cached scan.",
        }
    ambush.clear_cache()
    asyncio.ensure_future(ambush.background_scan())
    return {
        "status": "accepted",
        "message": "Rescan started in background. Poll /scan-status for progress.",
    }
