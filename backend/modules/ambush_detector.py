"""
Module 3: Ambush Marketing Detection

Scrapes Reddit and Google News for competing beverage brands that are
trying to associate themselves with the FIFA World Cup 2026 - Coca-Cola's
exclusive beverage-category sponsorship.

Data sources (no API keys required):
  - Reddit JSON API  (append .json to any reddit URL)
  - Google News RSS  (news.google.com/rss/search)
"""

import httpx
import asyncio
import xml.etree.ElementTree as ET
import re
import html as html_mod
import hashlib
import logging
import time as _time
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from collections import defaultdict
from urllib.parse import quote_plus

from config import settings

logger = logging.getLogger(__name__)

# -- Cache --
_cache: Dict = {}
_cache_ts: Optional[datetime] = None
CACHE_TTL = timedelta(minutes=15)

# -- Background scan state --
_scan_in_progress: bool = False
_scan_lock: asyncio.Lock = asyncio.Lock()
_last_scan_duration: float = 0.0
_periodic_task: Optional[asyncio.Task] = None
AUTO_REFRESH_INTERVAL = 600  # 10 minutes

# -- HTTP headers --
HEADERS = {
    "User-Agent": (
        "CocaColaCommandCenter/1.0 "
        "(Brand Protection & Ambush Marketing Monitor; academic project)"
    ),
    "Accept": "text/html,application/json,application/xml;q=0.9",
    "Accept-Language": "en-US,en;q=0.9",
}

# ====================================================================
#  COMPETITOR BRANDS & AMBUSH INDICATORS
# ====================================================================

# NOTE: BodyArmor is owned by Coca-Cola — NOT a competitor.
# "Prime" is kept specific ("prime hydration"/"prime energy") to avoid
# matching the generic word "prime".
# PepsiCo food brands (Lay's, Doritos, Frito-Lay) are handled separately
# below so that a Lay's sponsorship story is not mis-attributed to Pepsi
# beverage ambush marketing.
COMPETITOR_BRANDS: Dict[str, List[str]] = {
    "Pepsi":          ["pepsi", "pepsi-cola", "pepsi cola"],
    "Red Bull":       ["red bull", "redbull"],
    "Monster Energy": ["monster energy", "monster beverage"],
    "Dr Pepper":      ["dr pepper", "dr. pepper", "drpepper"],
    "Mountain Dew":   ["mountain dew", "mtn dew", "mt dew"],
    "Gatorade":       ["gatorade"],
    "7UP":            ["7up", "7-up", "seven up"],
    "Celsius":        ["celsius energy", "celsius drink", "celsius fitness"],
    "Prime":          ["prime hydration", "prime energy", "prime drink"],
}

BRAND_REGEX: Dict[str, re.Pattern] = {
    brand: re.compile(
        r"(?:" + "|".join(re.escape(alias) for alias in aliases) + r")",
        re.IGNORECASE,
    )
    for brand, aliases in COMPETITOR_BRANDS.items()
}

# ---- PepsiCo food brands: if the text is actually about Lay's / Doritos /
# Frito-Lay etc we should NOT classify it as "Pepsi" beverage ambush. ----
PEPSICO_FOOD_BRANDS_RE = re.compile(
    r"\b(?:lay'?s|lays|doritos|frito[- ]?lay|cheetos|tostitos|ruffles|"
    r"quaker|sun\s?chips|smartfood|cracker\s?jack|miss\s?vickie)\b",
    re.I,
)

# ---- Red Bull sports-team names (legitimate sponsorship, NOT ambush) ----
RED_BULL_TEAM_RE = re.compile(
    r"\b(?:red\s?bulls|rb\s?leipzig|rb\s?salzburg|red\s?bull\s?salzburg|"
    r"red\s?bull\s?racing|red\s?bull\s?f1|new\s?york\s?red\s?bulls|"
    r"ny\s?red\s?bulls|nyrb|red\s?bull\s?arena|red\s?bull\s?bragantino|"
    r"red\s?bull\s?brasil)\b",
    re.I,
)

# ---- General false-positive patterns: sports results, transfer rumors,
# product reviews, financial news, etc. ----
FALSE_POSITIVE_RE = re.compile(
    r"(?:"
    r"\b(?:scored|assists?|clean\s?sheet|man\s?of\s?the\s?match)\b|"   # match results
    r"\b(?:transfer|signing|loan|contract\s+extension|free\s+agent)\b|"  # transfers
    r"\b(?:stock|shares|NYSE|NASDAQ|earnings|revenue|dividend|IPO)\b|"   # financial
    r"\b(?:taste\s?test|review|ranking|tier\s?list|vs\.?\s)\b|"         # reviews
    r"\b(?:recipe|calories|nutrition|ingredients|sugar\s?content)\b"     # product info
    r")",
    re.I,
)

# ==============================
# AMBUSH MARKETING INDICATORS
# ==============================
# Split into tiers so we can weight them differently.

# Tier 1 – STRONG ambush signals: explicit marketing/commercial intent
AMBUSH_STRONG = [
    "ambush marketing", "guerrilla marketing", "guerilla marketing",
    "unofficial sponsor", "not a sponsor but", "not the official",
    "official drink", "official beverage", "official flavor",
    "official taste", "official soda", "official partner",
    "official soft drink", "who needs a sponsor",
    "the real choice", "people's choice", "fans' choice",
    "choose pepsi", "choose gatorade", "choose red bull",
    "nothing official about it",
]

# Tier 2 – MODERATE ambush signals: commercial activity near the event
AMBUSH_MODERATE = [
    "ad campaign", "commercial", "advertisement", "marketing campaign",
    "promotion", "promotional", "billboard", "activation",
    "pop-up", "popup", "sampling", "free samples", "giveaway",
    "handed out", "handing out", "brand activation", "stunt",
    "world cup", "worldcup", "fifa 2026", "summer 2026",
    "fan zone", "fanzone", "fan fest", "fanfest",
    "watch party", "viewing party",
    "sponsor", "sponsorship",
]

# Tier 3 – WEAK contextual signals: sports/event terms — alone these
# mean almost nothing; they just add a little extra weight.
AMBUSH_WEAK = [
    "game day", "match day", "matchday",
    "the beautiful game", "world stage", "biggest stage",
    "host city", "host cities",
    "opening ceremony", "group stage", "knockout round",
    "quarterfinal", "quarter final", "semifinal", "semi final",
    "final match", "kickoff", "kick off",
    "soccer fans", "football fans",
]

GEO_KEYWORDS = []
for _sc in settings.STADIUM_CITIES:
    GEO_KEYWORDS.append(_sc["city"].lower())
    GEO_KEYWORDS.append(_sc["stadium"].lower())

# -- Reddit search queries --
# Focus on marketing / advertising / sponsorship language, not generic sports.
REDDIT_QUERIES: List[str] = []
for _brand, _aliases in COMPETITOR_BRANDS.items():
    _short = _aliases[0]
    REDDIT_QUERIES.extend([
        f"{_short} world cup ad",
        f"{_short} world cup commercial",
        f"{_short} world cup sponsor",
        f"{_short} FIFA marketing",
        f"{_short} world cup 2026",
        f"{_short} ambush marketing",
    ])
REDDIT_QUERIES.extend([
    "ambush marketing world cup 2026",
    "ambush marketing FIFA",
    "pepsi vs coca-cola world cup",
    "beverage sponsor FIFA 2026",
    "pepsi world cup commercial",
    "energy drink world cup ad",
    "unofficial sponsor FIFA",
    "guerrilla marketing world cup",
    "soda brand world cup campaign",
])

# -- Google News search queries --
NEWS_QUERIES: List[str] = [
    "Pepsi World Cup 2026 ad OR commercial OR campaign",
    "Red Bull FIFA World Cup marketing",
    "beverage ambush marketing World Cup 2026",
    "Pepsi vs Coca-Cola FIFA sponsor",
    "ambush marketing FIFA 2026",
    "energy drink World Cup 2026 sponsorship",
    "Gatorade FIFA World Cup campaign",
    "Monster Energy World Cup marketing",
    "unauthorized FIFA marketing 2026",
    "Dr Pepper World Cup ad",
    "Mountain Dew World Cup commercial",
    "Prime Hydration FIFA marketing",
    "guerrilla marketing World Cup 2026",
]


# ====================================================================
#  AMBUSH SCORING ENGINE
# ====================================================================

def _detect_brand(text: str) -> Optional[str]:
    """Return the first matching competitor *beverage* brand, or None.

    Returns None when the mention is actually about:
    • A PepsiCo *food* brand (Lay's, Doritos …) — not beverage ambush
    • A Red Bull *sports team* — legitimate sponsorship, not ambush
    """
    text_lower = text.lower()

    # If the text is really about a PepsiCo food brand, skip it entirely.
    # This covers cases like "Lay's named Official Sponsor" where the body
    # mentions "PepsiCo" — this is NOT Pepsi-beverage ambush marketing.
    if PEPSICO_FOOD_BRANDS_RE.search(text):
        return None

    # If the only Pepsi-related word is "PepsiCo" (corporate parent) with no
    # mention of "Pepsi" the drink, skip — likely a corporate/food story.
    if re.search(r"\bpepsi\s?co\b", text_lower) and not re.search(r"\bpepsi(?![\s-]?co)\b", text_lower):
        return None

    for brand, regex in BRAND_REGEX.items():
        if not regex.search(text):
            continue

        # ---- Red Bull: skip if the text is about a sports team ----
        if brand == "Red Bull" and RED_BULL_TEAM_RE.search(text):
            # Only keep it if there is ALSO an explicit marketing signal.
            marketing_words = re.compile(
                r"\b(?:ad|ads|campaign|commercial|promotion|billboard|"
                r"sponsor(?:ship)?|marketing|brand|ambush|guerrilla|activation|"
                r"advertisement|promotional)\b", re.I
            )
            if not marketing_words.search(text):
                continue  # it's a team mention, not ambush

        return brand

    return None


def _is_false_positive(text: str, brand: str) -> bool:
    """Return True if the content is almost certainly NOT ambush marketing."""
    text_lower = text.lower()

    # Pure match-result / transfer / financial / review content
    fp_matches = FALSE_POSITIVE_RE.findall(text)
    if len(fp_matches) >= 2:
        return True  # multiple false-positive signals → very likely noise

    # Short content with no commercial language
    if len(text) < 60:
        return True

    # Content that is just a sports score line
    if re.search(r"\d+\s*[-–]\s*\d+", text) and "campaign" not in text_lower:
        score_context = re.search(r"(?:win|loss|draw|defeat|beat|vs\.?)\b", text_lower)
        if score_context:
            return True

    return False


def _score_ambush(text: str, brand: str) -> Dict:
    """Score content for ambush-marketing signals.

    The scoring is intentionally strict.  Just mentioning a competitor
    brand near the word "soccer" is NOT ambush marketing.  We look for
    evidence of **commercial / advertising intent** tied to the World Cup.
    """
    score = 0
    flags: List[str] = []
    text_lower = text.lower()

    # -- 1. Brand presence (base, small) --
    if brand:
        score += 10
        flags.append(f"Competitor brand detected: {brand}")

    # -- 2. STRONG ambush signals (+25 each, up to 50) --
    strong_hits: List[str] = []
    for indicator in AMBUSH_STRONG:
        if indicator in text_lower:
            strong_hits.append(indicator)
    if strong_hits:
        pts = min(len(strong_hits) * 25, 50)
        score += pts
        flags.append(f"Strong ambush signal: {', '.join(strong_hits[:3])}")

    # -- 3. MODERATE ambush signals (+10 each, up to 30) --
    moderate_hits: List[str] = []
    for indicator in AMBUSH_MODERATE:
        if indicator in text_lower:
            moderate_hits.append(indicator)
    if moderate_hits:
        pts = min(len(moderate_hits) * 10, 30)
        score += pts
        top3 = moderate_hits[:3]
        extra = f" (+{len(moderate_hits)-3} more)" if len(moderate_hits) > 3 else ""
        flags.append(f"Marketing/event indicators: {', '.join(top3)}{extra}")

    # -- 4. WEAK contextual signals (+3 each, up to 9) --
    weak_hits: List[str] = []
    for indicator in AMBUSH_WEAK:
        if indicator in text_lower:
            weak_hits.append(indicator)
    if weak_hits:
        pts = min(len(weak_hits) * 3, 9)
        score += pts
        # Only flag if noteworthy
        if len(weak_hits) >= 2:
            flags.append(f"Event context: {', '.join(weak_hits[:3])}")

    # -- 5. Geo-targeting World Cup host cities (+10) --
    matched_geo: List[str] = []
    for geo in GEO_KEYWORDS:
        if geo in text_lower:
            matched_geo.append(geo)
    if matched_geo:
        score += 10
        flags.append(f"References host location: {matched_geo[0].title()}")

    # -- 6. 'Official' language implying sponsorship (+25) --
    official_re = re.compile(
        r"official\s+(?:drink|beverage|flavor|taste|partner|sponsor|soda|soft\s?drink)",
        re.I,
    )
    if official_re.search(text):
        score += 25
        flags.append("Uses 'official' language implying sponsorship")

    # -- 7. Direct rivalry / counter-positioning (+20) --
    rivalry_re = re.compile(
        r"who\s+needs\s+(?:a\s+)?(?:sponsor|official)|"
        r"fans\s+(?:have\s+)?(?:already\s+)?chosen|"
        r"(?:real|true|people'?s)\s+choice|"
        r"not\s+(?:a\s+)?sponsor\s+but|"
        r"don'?t\s+need\s+(?:a\s+)?sponsor|"
        r"nothing\s+official\s+about\s+it|"
        r"beat\s+(?:coke|coca[- ]cola)\s+at",
        re.I,
    )
    if rivalry_re.search(text):
        score += 20
        flags.append("Direct sponsor-rivalry language detected")

    # -- 8. Negative adjustments --
    # If content is mostly about a sports team's on-field results:
    if re.search(r"\b(?:scored|assists?|clean\s?sheet|man\s?of\s?the\s?match|lineup|formation)\b", text_lower):
        score -= 15
        if score < 0:
            score = 0

    score = min(score, 100)

    # -- Risk level (higher bar) --
    if score >= 70:
        risk_level = "critical"
    elif score >= 50:
        risk_level = "high"
    elif score >= 40:
        risk_level = "medium"
    else:
        risk_level = "low"

    # -- Association type --
    if score >= 70:
        association_type = "Direct ambush — explicit World Cup/FIFA association with commercial intent"
    elif score >= 50:
        association_type = "Likely ambush — advertising/promotion activity near the event"
    elif score >= 40:
        association_type = "Possible ambush — competitor marketing with event-adjacent context"
    else:
        association_type = "Low risk — unlikely to be ambush marketing"

    return {
        "risk_score": score,
        "risk_level": risk_level,
        "flags": flags,
        "association_type": association_type,
    }


# ====================================================================
#  REDDIT SCRAPING
# ====================================================================

async def _scrape_reddit(client: httpx.AsyncClient) -> List[Dict]:
    """Search Reddit for competitor brand posts mentioning soccer/World Cup."""
    all_incidents: List[Dict] = []
    seen_ids: set = set()

    for query in REDDIT_QUERIES:
        try:
            resp = await client.get(
                "https://www.reddit.com/search.json",
                params={"q": query, "sort": "relevance", "limit": 25, "t": "year"},
                timeout=15,
            )
            if resp.status_code == 429:
                logger.warning("Reddit rate-limited - pausing 5s")
                await asyncio.sleep(5)
                continue
            if resp.status_code != 200:
                logger.debug(f"Reddit {resp.status_code} for '{query}'")
                continue

            data = resp.json()
            children = data.get("data", {}).get("children", [])
            for child in children:
                post = child.get("data", {})
                pid = post.get("id", "")
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)

                title = post.get("title", "")
                selftext = (post.get("selftext") or "")[:500]
                full_text = f"{title} {selftext}".strip()
                if len(full_text) < 15:
                    continue

                brand = _detect_brand(full_text)
                if not brand:
                    continue

                # Skip obvious false positives
                if _is_false_positive(full_text, brand):
                    continue

                scoring = _score_ambush(full_text, brand)
                if scoring["risk_score"] < 40:
                    continue

                created_utc = post.get("created_utc", 0)
                try:
                    created_at = datetime.utcfromtimestamp(created_utc).isoformat()
                except Exception:
                    created_at = datetime.now().isoformat()

                upvotes = post.get("score", 0) or 0
                comments = post.get("num_comments", 0) or 0
                reach = max((upvotes + comments) * 50, 1000)

                permalink = post.get("permalink", "")
                url = f"https://reddit.com{permalink}" if permalink else ""

                location_city = None
                location_stadium = None
                lat, lng = None, None
                tl = full_text.lower()
                for sc in settings.STADIUM_CITIES:
                    if sc["city"].lower() in tl or sc["stadium"].lower() in tl:
                        location_city = sc["city"]
                        location_stadium = sc["stadium"]
                        lat = sc["lat"]
                        lng = sc["lng"]
                        break

                all_incidents.append({
                    "id": f"r_{pid}",
                    "brand": brand,
                    "platform": "Reddit",
                    "content_type": "post",
                    "content_text": title,
                    "body": selftext[:300] if selftext else "",
                    "content_url": url,
                    "image_url": None,
                    "location_city": location_city,
                    "location_stadium": location_stadium,
                    "lat": lat,
                    "lng": lng,
                    "risk_level": scoring["risk_level"],
                    "risk_score": scoring["risk_score"],
                    "association_type": scoring["association_type"],
                    "flags": scoring["flags"],
                    "reach_estimate": reach,
                    "evidence_urls": [url] if url else [],
                    "status": "detected",
                    "analysis_notes": "; ".join(scoring["flags"]),
                    "detected_at": created_at,
                    "subreddit": f"r/{post.get('subreddit', '?')}",
                    "author": f"u/{post.get('author', '[deleted]')}",
                    "upvotes": upvotes,
                    "comments": comments,
                    "engagement": upvotes + comments,
                    "source": "reddit",
                })

            await asyncio.sleep(1.5)

        except Exception as e:
            logger.warning(f"Reddit ambush scrape error for '{query}': {e}")
            continue

    logger.info(f"Reddit ambush: scraped {len(all_incidents)} incidents")
    return all_incidents


# ====================================================================
#  GOOGLE NEWS SCRAPING
# ====================================================================

async def _scrape_google_news(client: httpx.AsyncClient) -> List[Dict]:
    """Fetch Google News RSS for competitor brand + World Cup articles."""
    all_incidents: List[Dict] = []
    seen_titles: set = set()

    for query in NEWS_QUERIES:
        try:
            url = (
                f"https://news.google.com/rss/search?"
                f"q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
            )
            resp = await client.get(url, timeout=15)
            if resp.status_code != 200:
                continue

            root = ET.fromstring(resp.content)
            items = root.findall(".//item")

            for item in items[:20]:
                title_raw = item.findtext("title", "")
                title = re.sub(r"\s*-\s*[^-]{3,50}$", "", title_raw).strip()
                if title in seen_titles:
                    continue
                seen_titles.add(title)

                desc_raw = item.findtext("description", "")
                desc = html_mod.unescape(re.sub(r"<[^>]+>", "", desc_raw))[:300]
                link = item.findtext("link", "")
                source = item.findtext("source", "News")
                pub_date_str = item.findtext("pubDate", "")

                full_text = f"{title} {desc}".strip()

                brand = _detect_brand(full_text)
                if not brand:
                    continue

                # Skip obvious false positives
                if _is_false_positive(full_text, brand):
                    continue

                scoring = _score_ambush(full_text, brand)
                if scoring["risk_score"] < 40:
                    continue

                try:
                    created_at = datetime.strptime(
                        pub_date_str, "%a, %d %b %Y %H:%M:%S %Z"
                    ).isoformat()
                except Exception:
                    created_at = datetime.now().isoformat()

                aid = hashlib.md5(title.encode()).hexdigest()[:12]

                location_city = None
                location_stadium = None
                lat, lng = None, None
                tl = full_text.lower()
                for sc in settings.STADIUM_CITIES:
                    if sc["city"].lower() in tl or sc["stadium"].lower() in tl:
                        location_city = sc["city"]
                        location_stadium = sc["stadium"]
                        lat = sc["lat"]
                        lng = sc["lng"]
                        break

                all_incidents.append({
                    "id": f"n_{aid}",
                    "brand": brand,
                    "platform": "News",
                    "content_type": "article",
                    "content_text": title,
                    "body": desc,
                    "content_url": link,
                    "image_url": None,
                    "location_city": location_city,
                    "location_stadium": location_stadium,
                    "lat": lat,
                    "lng": lng,
                    "risk_level": scoring["risk_level"],
                    "risk_score": scoring["risk_score"],
                    "association_type": scoring["association_type"],
                    "flags": scoring["flags"],
                    "reach_estimate": 50000,
                    "evidence_urls": [link] if link else [],
                    "status": "detected",
                    "analysis_notes": "; ".join(scoring["flags"]),
                    "detected_at": created_at,
                    "subreddit": None,
                    "author": source,
                    "upvotes": 0,
                    "comments": 0,
                    "engagement": 0,
                    "source": "google_news",
                })

            await asyncio.sleep(0.5)

        except Exception as e:
            logger.warning(f"Google News ambush scrape error for '{query}': {e}")
            continue

    logger.info(f"Google News ambush: scraped {len(all_incidents)} incidents")
    return all_incidents


# ====================================================================
#  MAIN SCAN PIPELINE
# ====================================================================

async def _do_scan() -> Dict:
    """Internal: full scrape + scoring pipeline. Updates module-level cache."""
    global _cache, _cache_ts, _scan_in_progress, _last_scan_duration
    _t0 = _time.monotonic()
    _scan_in_progress = True
    logger.info("Starting ambush marketing scan ...")

    async with httpx.AsyncClient(
        headers=HEADERS, follow_redirects=True, timeout=20
    ) as client:
        reddit_incidents, news_incidents = await asyncio.gather(
            _scrape_reddit(client),
            _scrape_google_news(client),
        )

    all_incidents = reddit_incidents + news_incidents

    deduped: List[Dict] = []
    seen_hashes: set = set()
    for inc in all_incidents:
        h = hashlib.md5(
            f"{inc['brand']}:{inc['content_text'][:80]}".lower().encode()
        ).hexdigest()
        if h not in seen_hashes:
            seen_hashes.add(h)
            deduped.append(inc)
    all_incidents = deduped

    all_incidents.sort(key=lambda x: x.get("risk_score", 0), reverse=True)

    for idx, inc in enumerate(all_incidents, 1):
        inc["display_id"] = idx

    logger.info(
        f"Ambush scan complete: {len(reddit_incidents)} Reddit, "
        f"{len(news_incidents)} news - {len(all_incidents)} total after dedup"
    )

    total = len(all_incidents)
    by_brand: Dict[str, int] = defaultdict(int)
    by_platform: Dict[str, int] = defaultdict(int)
    by_city: Dict[str, int] = defaultdict(int)
    by_risk: Dict[str, int] = defaultdict(int)

    for inc in all_incidents:
        by_brand[inc["brand"]] += 1
        by_platform[inc["platform"]] += 1
        city = inc.get("location_city") or "Global"
        by_city[city] += 1
        by_risk[inc["risk_level"]] += 1

    stats = {
        "total_incidents": total,
        "critical": by_risk.get("critical", 0),
        "high": by_risk.get("high", 0),
        "medium": by_risk.get("medium", 0),
        "low": by_risk.get("low", 0),
        "legal_actions": sum(1 for i in all_incidents if i["status"] == "legal_action"),
        "by_brand": dict(by_brand),
        "by_platform": dict(by_platform),
        "total_reach": sum(i.get("reach_estimate", 0) for i in all_incidents),
        "by_city": dict(by_city),
        "reddit_count": len(reddit_incidents),
        "news_count": len(news_incidents),
    }

    timeline = []
    for inc in all_incidents:
        timeline.append({
            "brand": inc["brand"],
            "platform": inc["platform"],
            "risk_level": inc["risk_level"],
            "city": inc.get("location_city") or "Global",
            "reach": inc.get("reach_estimate", 0),
            "detected_at": inc["detected_at"],
            "summary": (
                inc["content_text"][:100] + "..."
                if len(inc["content_text"]) > 100
                else inc["content_text"]
            ),
        })
    timeline.sort(key=lambda x: x["detected_at"], reverse=True)

    result = {
        "incidents": all_incidents,
        "stats": stats,
        "timeline": timeline,
        "scanned_at": datetime.now().isoformat(),
    }

    _cache = result
    _cache_ts = datetime.now()
    _scan_in_progress = False
    _last_scan_duration = round(_time.monotonic() - _t0, 1)
    logger.info(
        f"Ambush pipeline finished in {_last_scan_duration}s - "
        f"{total} incidents cached"
    )

    # Persist to disk so data survives server restarts
    from modules.disk_cache import save as _disk_save
    _disk_save("ambush", result)

    return result


def clear_cache():
    global _cache, _cache_ts
    _cache = {}
    _cache_ts = None


# ====================================================================
#  BACKGROUND SCAN HELPERS
# ====================================================================

def get_scan_status() -> Dict:
    """Return scan metadata without triggering any work."""
    return {
        "has_data": bool(_cache),
        "scanning": _scan_in_progress,
        "scanned_at": _cache.get("scanned_at") if _cache else None,
        "incident_count": _cache["stats"]["total_incidents"] if _cache else 0,
        "last_scan_seconds": _last_scan_duration,
    }


async def background_scan():
    """Run a full scan in the background, safe to call concurrently."""
    global _scan_in_progress
    if _scan_in_progress:
        logger.info("Ambush background scan skipped - already in progress")
        return
    async with _scan_lock:
        try:
            await _do_scan()
        except Exception as e:
            _scan_in_progress = False
            logger.error(f"Ambush background scan failed: {e}")


async def _periodic_refresh_loop():
    """Infinite loop: wait AUTO_REFRESH_INTERVAL then re-scan."""
    global _cache, _cache_ts
    await asyncio.sleep(2)

    # Load last saved scan from disk so the page is never blank
    if not _cache:
        from modules.disk_cache import load as _disk_load
        saved = _disk_load("ambush")
        if saved and isinstance(saved, dict) and saved.get("stats"):
            _cache = saved
            _cache_ts = datetime.now()
            logger.info("Loaded ambush data from disk (%d incidents)", saved["stats"].get("total_incidents", 0))

    logger.info(f"Periodic ambush refresh enabled (every {AUTO_REFRESH_INTERVAL}s)")
    await background_scan()
    while True:
        await asyncio.sleep(AUTO_REFRESH_INTERVAL)
        logger.info("Periodic ambush auto-refresh triggered")
        await background_scan()


def start_periodic_refresh():
    """Call once (from app startup) to kick off the background loop."""
    global _periodic_task
    if _periodic_task is None or _periodic_task.done():
        loop = asyncio.get_event_loop()
        _periodic_task = loop.create_task(_periodic_refresh_loop())
        logger.info("Scheduled periodic ambush refresh task")


# ====================================================================
#  PUBLIC API FUNCTIONS (called by the router)
#  All are non-blocking - they return whatever is cached right now.
# ====================================================================

_EMPTY_STATS: Dict = {
    "total_incidents": 0, "critical": 0, "high": 0, "medium": 0, "low": 0,
    "legal_actions": 0, "by_brand": {}, "by_platform": {},
    "total_reach": 0, "by_city": {}, "reddit_count": 0, "news_count": 0,
}


def _data() -> Dict:
    """Return cached data or an empty shell. Lazy-loads from disk on first call."""
    global _cache, _cache_ts
    if _cache:
        return _cache
    # Lazy-load from bundled disk cache (covers Vercel cold starts)
    from modules.disk_cache import load as _disk_load
    saved = _disk_load("ambush")
    if saved and isinstance(saved, dict) and saved.get("stats"):
        _cache = saved
        _cache_ts = datetime.now()
        return _cache
    return {
        "incidents": [],
        "stats": dict(_EMPTY_STATS),
        "timeline": [],
        "scanned_at": None,
    }


def get_all_incidents(
    status: Optional[str] = None,
    brand: Optional[str] = None,
) -> List[Dict]:
    """Return all ambush marketing incidents (from cache)."""
    incidents = list(_data()["incidents"])
    if status:
        incidents = [i for i in incidents if i["status"] == status]
    if brand:
        incidents = [i for i in incidents if i["brand"].lower() == brand.lower()]
    return incidents


def get_summary_stats() -> Dict:
    """Dashboard summary (from cache)."""
    return _data()["stats"]


def get_competitor_activity_timeline() -> List[Dict]:
    """Get a timeline of competitor activity (from cache)."""
    return _data()["timeline"]


def analyze_content(text: str, brand: str, context: Dict = None) -> Dict:
    """Analyze whether content constitutes ambush marketing.
    This is the live analysis endpoint (used for ad-hoc checks)."""
    if not brand:
        brand = _detect_brand(text) or "Unknown"
    scoring = _score_ambush(text, brand)
    return scoring
