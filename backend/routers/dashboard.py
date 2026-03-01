from fastapi import APIRouter
from modules.counterfeit_detector import CounterfeitDetector
from modules.domain_monitor import DomainMonitor
from modules import ambush_detector as ambush_mod
from modules import sentiment_monitor as sentiment

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

counterfeit = CounterfeitDetector()
domains = DomainMonitor()


@router.get("/overview")
async def get_overview():
    """Get unified dashboard overview combining all four modules."""
    c_stats = await counterfeit.get_summary_stats()
    d_stats = domains.get_summary_stats()
    a_stats = ambush_mod.get_summary_stats()
    s_stats = await sentiment.get_summary_stats()
    crisis = await sentiment.check_crisis()
    live = await sentiment.get_live_match_feed()

    # Determine overall threat level
    threat_score = 0
    if c_stats["high_risk"] > 5:
        threat_score += 2
    if d_stats["high_risk"] > 3:
        threat_score += 2
    if a_stats["critical"] > 0:
        threat_score += 3
    if crisis.get("is_crisis"):
        threat_score += 3

    if threat_score >= 6:
        threat_level = "high"
    elif threat_score >= 3:
        threat_level = "medium"
    else:
        threat_level = "low"

    return {
        "threat_level": threat_level,
        "threat_score": threat_score,
        "counterfeit": {
            "total_flagged": c_stats["total_flagged"],
            "high_risk": c_stats["high_risk"],
            "removed": c_stats["removed"],
            "takedowns_sent": c_stats["takedowns_sent"],
            "avg_risk_score": c_stats["avg_risk_score"],
        },
        "domains": {
            "total_flagged": d_stats["total_flagged"],
            "high_risk": d_stats["high_risk"],
            "takedowns_initiated": d_stats["takedowns_initiated"],
            "new_this_week": d_stats["new_this_week"],
        },
        "ambush": {
            "total_incidents": a_stats["total_incidents"],
            "critical": a_stats["critical"],
            "high": a_stats["high"],
            "legal_actions": a_stats["legal_actions"],
            "total_reach": a_stats["total_reach"],
            "top_brand": max(a_stats["by_brand"], key=a_stats["by_brand"].get) if a_stats["by_brand"] else None,
        },
        "sentiment": {
            "positive_pct": s_stats["current_positive_pct"],
            "trend": s_stats["sentiment_trend"],
            "trend_change_pct": s_stats["trend_change_pct"],
            "posts_per_hour": s_stats["posts_per_hour"],
            "top_topics": s_stats["top_topics"][:3],
        },
        "crisis": {
            "is_active": crisis.get("is_crisis", False),
            "severity": crisis.get("severity"),
        },
        "live_match": live,
        "last_updated": __import__("datetime").datetime.now().isoformat(),
    }
