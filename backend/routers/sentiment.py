from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from modules import sentiment_monitor as sentiment
import asyncio
import os

router = APIRouter(prefix="/sentiment", tags=["Sentiment Monitoring"])


@router.get("/posts")
async def get_posts(
    sentiment_filter: Optional[str] = Query(None, alias="sentiment"),
    limit: int = Query(50, ge=1, le=200),
):
    """Get recent social media posts with sentiment analysis."""
    return await sentiment.get_posts(sentiment=sentiment_filter, limit=limit)


@router.get("/summary")
async def get_summary():
    """Get sentiment monitoring summary."""
    return await sentiment.get_summary_stats()


@router.get("/timeseries")
async def get_timeseries(hours: int = Query(72, ge=1, le=168)):
    """Get sentiment trend time series data."""
    return await sentiment.get_timeseries(hours=hours)


@router.get("/crisis")
async def crisis_check():
    """Check for sentiment crisis."""
    return await sentiment.check_crisis()


@router.get("/live-match")
async def get_live_match(match: str = Query("USA vs Mexico")):
    """Get live match sentiment feed."""
    return await sentiment.get_live_match_feed(match=match)


@router.get("/trending")
async def get_trending():
    """Get trending topics related to Coca-Cola."""
    return await sentiment.get_trending()


@router.get("/fraud-alerts")
async def get_fraud_alerts():
    """Get posts flagged as potential fraud campaigns."""
    return await sentiment.get_fraud_alerts()


@router.get("/security-threats")
async def get_security_threats():
    """Get posts flagged as physical security threats."""
    return await sentiment.get_security_threats()


@router.get("/ai-summary")
async def get_ai_summary():
    """Get AI-generated risk assessment and crisis summary."""
    return await sentiment.get_ai_summary()


@router.get("/scan-status")
async def scan_status():
    """Lightweight poll endpoint — returns scan state without blocking."""
    return sentiment.get_scan_status()


@router.post("/rescan")
async def rescan():
    """Trigger a background rescan and return immediately."""
    if os.environ.get("VERCEL"):
        return {
            "status": "unavailable",
            "message": "Live rescans are not available in serverless mode. Data shown is from the last cached scan.",
        }
    try:
        from modules import ai_engine
        ai_engine.reset_quota_flag()
    except Exception:
        pass
    sentiment.clear_cache()
    # Fire the scan in the background — don't await it
    asyncio.ensure_future(sentiment.background_scan())
    return {
        "status": "accepted",
        "message": "Rescan started in background. Poll /scan-status for progress.",
    }
