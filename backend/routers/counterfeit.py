from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from typing import Optional
from modules.counterfeit_detector import (
    CounterfeitDetector, clear_cache, get_scan_status, background_scan,
)
import asyncio
import json
import os

router = APIRouter(prefix="/counterfeit", tags=["Counterfeit Detection"])
detector = CounterfeitDetector()


@router.get("/listings")
async def get_listings(
    status: Optional[str] = Query(None, description="Filter by status"),
    marketplace: Optional[str] = Query(None, description="Filter by marketplace"),
):
    """Get all flagged counterfeit listings (cached, instant)."""
    return await detector.get_all_flagged(status=status, marketplace=marketplace)


@router.get("/summary")
async def get_summary():
    """Get counterfeit detection summary statistics (cached, instant)."""
    return await detector.get_summary_stats()


@router.get("/official-products")
async def get_official_products():
    """Get the reference database of official Coca-Cola products."""
    return await detector.get_official_products()


@router.get("/scan-status")
async def scan_status():
    """Lightweight poll endpoint — returns scan state without blocking."""
    return get_scan_status()


@router.get("/scan")
async def scan_marketplace(query: str = Query("Coca-Cola World Cup 2026")):
    """Trigger a fresh marketplace scan on eBay and Amazon."""
    results = await detector.scan_marketplace(query)
    return {"query": query, "results_count": len(results), "results": results}


@router.get("/scan-stream")
async def scan_marketplace_stream(query: str = Query("Coca-Cola World Cup 2026")):
    """SSE endpoint — streams results progressively as they arrive.
    
    Events:
      event: cached   — instant results from cache (data = JSON array)
      event: live     — fresh results from one Amazon query (data = JSON array)
      event: done     — scan complete (data = {total_sent, elapsed})
    """
    async def event_generator():
        async for phase, payload in detector.scan_marketplace_stream(query):
            data = json.dumps(payload, default=str)
            yield f"event: {phase}\ndata: {data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )


@router.post("/rescan")
async def rescan():
    """Clear cache and trigger background rescan, return immediately."""
    if os.environ.get("VERCEL"):
        return {
            "status": "unavailable",
            "message": "Live rescans are not available in serverless mode. Data shown is from the last cached scan.",
        }
    clear_cache()
    asyncio.ensure_future(background_scan())
    return {
        "status": "accepted",
        "message": "Counterfeit rescan started in background. Poll /scan-status for progress.",
    }


@router.post("/takedown/{listing_id}")
def generate_takedown(listing_id: int):
    """Generate a DMCA takedown request for a flagged listing."""
    return detector.generate_takedown_request(listing_id)


@router.post("/analyze")
def analyze_product(product: dict):
    """Analyze a single product for counterfeit risk."""
    return detector.calculate_risk_score(product)
