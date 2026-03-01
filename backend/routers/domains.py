from fastapi import APIRouter, Query
from typing import Optional
from modules.domain_monitor import (
    DomainMonitor, clear_cache, get_scan_status, background_scan,
)
import asyncio
import os

router = APIRouter(prefix="/domains", tags=["Domain Monitoring"])
monitor = DomainMonitor()


@router.get("/flagged")
async def get_flagged_domains(status: Optional[str] = Query(None)):
    """Get all flagged suspicious domains (returns cached data instantly)."""
    return monitor.get_all_flagged(status=status)


@router.get("/summary")
async def get_summary():
    """Get domain monitoring summary statistics (cached, instant)."""
    return monitor.get_summary_stats()


@router.get("/scan-status")
async def scan_status():
    """Lightweight poll endpoint — returns scan state without blocking."""
    return get_scan_status()


@router.post("/rescan")
async def rescan_domains():
    """Trigger a background rescan, return immediately."""
    if os.environ.get("VERCEL"):
        return {
            "status": "unavailable",
            "message": "Live rescans are not available in serverless mode. Data shown is from the last cached scan.",
        }
    clear_cache()
    asyncio.ensure_future(background_scan())
    return {
        "status": "accepted",
        "message": "Domain rescan started in background. Poll /scan-status for progress.",
    }


@router.get("/scan")
async def scan_domains():
    """Return current scan status (no longer triggers a blocking scan)."""
    return get_scan_status()


@router.get("/analyze")
async def analyze_domain(domain: str = Query(..., description="Domain to analyze")):
    """Deep analysis of a specific domain (RDAP + HTTP + risk scoring)."""
    return await monitor.analyze_domain_full(domain)


@router.get("/report/{domain_id}")
def get_report(domain_id: int):
    """Generate investigation report for a flagged domain."""
    return monitor.generate_report(domain_id)
