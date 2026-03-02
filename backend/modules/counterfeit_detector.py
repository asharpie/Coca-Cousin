"""
Module 1: Counterfeit Merchandise Detection

Scrapes official Coca-Cola Store products as a reference database, then
searches eBay (Finding API) and Amazon (web scraping) for potential
counterfeits.  Each marketplace listing is scored for counterfeit risk
based on price anomalies, seller reputation, and trademark usage.
"""

import re
import json
import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from config import settings

logger = logging.getLogger(__name__)

# ── Cache ──────────────────────────────────────────────────────────────────
_cache: Dict[str, Any] = {}
CACHE_TTL = timedelta(minutes=15)

# ── Background scan state ──
_scan_in_progress: bool = False
_scan_lock: Optional[asyncio.Lock] = None
_last_scan_duration: float = 0.0
_periodic_task: Optional[asyncio.Task] = None
AUTO_REFRESH_INTERVAL = 900  # 15 minutes

# Semaphore to limit concurrent Amazon requests (avoid rate-limiting)
_amazon_semaphore: Optional[asyncio.Semaphore] = None
AMAZON_MAX_CONCURRENT = 5  # max simultaneous Amazon requests


def _get_amazon_semaphore() -> asyncio.Semaphore:
    global _amazon_semaphore
    if _amazon_semaphore is None:
        _amazon_semaphore = asyncio.Semaphore(AMAZON_MAX_CONCURRENT)
    return _amazon_semaphore


def _get_lock() -> asyncio.Lock:
    global _scan_lock
    if _scan_lock is None:
        _scan_lock = asyncio.Lock()
    return _scan_lock


def _get_cached(key: str):
    entry = _cache.get(key)
    if entry and datetime.now() - entry["ts"] < CACHE_TTL:
        return entry["data"]
    return None


def _set_cached(key: str, data):
    _cache[key] = {"data": data, "ts": datetime.now()}


def clear_cache():
    """Clear all cached data (useful for forcing a rescan)."""
    _cache.clear()


# ── Background scan helpers ────────────────────────────────────────────────

def get_scan_status() -> Dict:
    """Return scan metadata without triggering any work."""
    cached = _get_cached("flagged_listings")
    entry = _cache.get("flagged_listings")
    scanned_at = entry["ts"].isoformat() if entry and "ts" in entry else None
    return {
        "has_data": cached is not None and len(cached) > 0,
        "scanning": _scan_in_progress,
        "scanned_at": scanned_at,
        "listing_count": len(cached) if cached else 0,
        "last_scan_seconds": _last_scan_duration,
    }


async def background_scan():
    """Run a full counterfeit scan in the background."""
    global _scan_in_progress, _last_scan_duration
    if _scan_in_progress:
        logger.info("Counterfeit background scan skipped — already in progress")
        return
    lock = _get_lock()
    async with lock:
        try:
            _scan_in_progress = True
            import time as _time
            t0 = _time.time()
            detector = CounterfeitDetector()
            await detector.get_all_flagged()
            _last_scan_duration = round(_time.time() - t0, 1)
            logger.info("Counterfeit background scan finished in %.1fs", _last_scan_duration)
        except Exception as e:
            logger.error("Counterfeit background scan failed: %s", e)
        finally:
            _scan_in_progress = False


async def _periodic_refresh_loop():
    """Infinite loop: scan on startup then every AUTO_REFRESH_INTERVAL seconds."""
    await asyncio.sleep(4)  # let server finish starting

    # Load last saved scan from disk so the page is never blank
    if not _get_cached("flagged_listings"):
        from modules.disk_cache import load as _disk_load
        saved = _disk_load("counterfeit")
        if saved and isinstance(saved, list) and len(saved) > 0:
            _set_cached("flagged_listings", saved)
            logger.info("Loaded counterfeit data from disk (%d listings)", len(saved))

    logger.info("Periodic counterfeit refresh enabled (every %ds)", AUTO_REFRESH_INTERVAL)
    await background_scan()
    while True:
        await asyncio.sleep(AUTO_REFRESH_INTERVAL)
        logger.info("Periodic counterfeit auto-refresh triggered")
        clear_cache()
        await background_scan()


def start_periodic_refresh():
    """Call once from app startup to kick off the background loop."""
    global _periodic_task
    if _periodic_task is None or _periodic_task.done():
        loop = asyncio.get_event_loop()
        _periodic_task = loop.create_task(_periodic_refresh_loop())
        logger.info("Scheduled periodic counterfeit refresh task")


# ── HTTP helpers ───────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


# ── 1. Official Coca-Cola products (reference database) ─────────────────
OFFICIAL_PRODUCTS_FALLBACK: List[Dict[str, Any]] = [
    {"name": "Coca-Cola Classic Logo Tee", "msrp": 28.00, "category": "apparel",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Logo+Tee",
     "product_url": "https://www.coca-colastore.com/apparel"},
    {"name": "Coca-Cola Vintage Red Hoodie", "msrp": 55.00, "category": "apparel",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Hoodie",
     "product_url": "https://www.coca-colastore.com/apparel"},
    {"name": "Coca-Cola Retro Baseball Cap", "msrp": 24.00, "category": "apparel",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Cap",
     "product_url": "https://www.coca-colastore.com/apparel"},
    {"name": "Coca-Cola Heritage Glass Bottle 8oz 6-Pack", "msrp": 29.94, "category": "glassware",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Glass+Bottles",
     "product_url": "https://www.coca-colastore.com/goods/glassware"},
    {"name": "Coca-Cola Collectible Tin Sign", "msrp": 18.00, "category": "collectibles",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Tin+Sign",
     "product_url": "https://www.coca-colastore.com/goods/collectibles"},
    {"name": "Coca-Cola Polar Bear Plush", "msrp": 22.00, "category": "collectibles",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Polar+Bear",
     "product_url": "https://www.coca-colastore.com/goods/collectibles"},
    {"name": "Coca-Cola Contour Glass Set (4-Pack)", "msrp": 20.00, "category": "glassware",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Glass+Set",
     "product_url": "https://www.coca-colastore.com/goods/glassware"},
    {"name": "Coca-Cola Stainless Steel Tumbler 20oz", "msrp": 32.00, "category": "glassware",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Tumbler",
     "product_url": "https://www.coca-colastore.com/goods/glassware"},
    {"name": "Coca-Cola Red Disc Enamel Pin", "msrp": 10.00, "category": "collectibles",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Pin",
     "product_url": "https://www.coca-colastore.com/goods/collectibles"},
    {"name": "Coca-Cola 1971 Hilltop Poster Print", "msrp": 15.00, "category": "collectibles",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Poster",
     "product_url": "https://www.coca-colastore.com/goods/collectibles"},
    {"name": "Coca-Cola Personalized 8oz Bottle", "msrp": 6.00, "category": "personalized",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Custom+Bottle",
     "product_url": "https://www.coca-colastore.com/personalize-bottles-and-cans"},
    {"name": "Coca-Cola Vintage Cooler Red", "msrp": 65.00, "category": "collectibles",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Cooler",
     "product_url": "https://www.coca-colastore.com/goods/collectibles"},
    {"name": "Coca-Cola Lip Balm Bottle Shaped", "msrp": 5.00, "category": "sale",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Lip+Balm",
     "product_url": "https://www.coca-colastore.com/sale/all-sale"},
    {"name": "Coca-Cola Canvas Tote Bag", "msrp": 18.00, "category": "apparel",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Tote+Bag",
     "product_url": "https://www.coca-colastore.com/apparel"},
    {"name": "Diet Coke Slim Can Koozie", "msrp": 8.00, "category": "sale",
     "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Koozie",
     "product_url": "https://www.coca-colastore.com/sale/all-sale"},
]


async def scrape_coca_cola_store() -> List[Dict[str, Any]]:
    """
    Attempt to scrape products from the official Coca-Cola Store.
    Falls back to the hardcoded reference list on any failure.
    """
    cached = _get_cached("official_products")
    if cached:
        return cached

    products: List[Dict[str, Any]] = []
    category_urls = [
        "https://www.coca-colastore.com/apparel",
        "https://www.coca-colastore.com/goods/collectibles",
        "https://www.coca-colastore.com/goods/glassware",
        "https://www.coca-colastore.com/sale/all-sale",
    ]

    try:
        async with httpx.AsyncClient(
            headers=HEADERS, timeout=20, follow_redirects=True
        ) as client:
            for url in category_urls:
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        logger.warning(
                            "Coca-Cola Store returned %s for %s",
                            resp.status_code, url
                        )
                        continue

                    soup = BeautifulSoup(resp.text, "html.parser")

                    # Strategy 1: JSON-LD structured data
                    for script in soup.find_all("script", type="application/ld+json"):
                        try:
                            data = json.loads(script.string or "")
                            items = data if isinstance(data, list) else [data]
                            for item in items:
                                if item.get("@type") == "ItemList":
                                    for el in item.get("itemListElement", []):
                                        p = el.get("item", el)
                                        _add_ld_product(products, p, url)
                                elif item.get("@type") == "Product":
                                    _add_ld_product(products, item, url)
                        except (json.JSONDecodeError, KeyError):
                            continue

                    # Strategy 2: parse product cards from HTML
                    for card in soup.select(
                        "[data-product], .product-card, .product-item, "
                        ".grid-product, .product-tile, .productCard"
                    ):
                        name_el = card.select_one(
                            ".product-card__title, .product-title, "
                            ".product-item__title, h3, h2, .title"
                        )
                        price_el = card.select_one(
                            ".product-card__price, .product-price, "
                            ".price, .product-item__price, span[class*='price']"
                        )
                        img_el = card.select_one("img")
                        link_el = card.select_one("a[href]")

                        name = name_el.get_text(strip=True) if name_el else None
                        price = (
                            _parse_price(price_el.get_text(strip=True))
                            if price_el else None
                        )
                        image = (
                            img_el.get("src") or img_el.get("data-src")
                            if img_el else None
                        )
                        href = link_el.get("href") if link_el else None
                        product_url = (
                            f"https://www.coca-colastore.com{href}"
                            if href and href.startswith("/")
                            else href or url
                        )

                        if name and price and price > 0:
                            products.append({
                                "name": name,
                                "msrp": price,
                                "category": url.split("/")[-1],
                                "image_url": image,
                                "product_url": product_url,
                            })

                except Exception as exc:
                    logger.warning("Error scraping %s: %s", url, exc)

    except Exception as exc:
        logger.error("Coca-Cola Store scraper failed: %s", exc)

    # Deduplicate by name
    seen: set = set()
    deduped: list = []
    for p in products:
        key = p["name"].lower().strip()
        if key not in seen:
            seen.add(key)
            deduped.append(p)
    products = deduped

    if not products:
        logger.info("Scraping returned 0 products — using fallback reference data")
        products = list(OFFICIAL_PRODUCTS_FALLBACK)

    _set_cached("official_products", products)
    logger.info("Official products loaded: %d items", len(products))
    return products


def _add_ld_product(products: list, item: dict, fallback_url: str):
    """Extract a product from a JSON-LD item."""
    name = item.get("name")
    offers = item.get("offers", {})
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    price = offers.get("price") or offers.get("lowPrice")
    image = item.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if name and price:
        products.append({
            "name": str(name),
            "msrp": float(price),
            "category": "scraped",
            "image_url": image,
            "product_url": item.get("url", fallback_url),
        })


def _parse_price(text: str) -> Optional[float]:
    """Extract a numeric price from text like '$28.00'."""
    m = re.search(r"\$?([\d,]+\.?\d*)", text.replace(",", ""))
    return float(m.group(1)) if m else None


# ── 2. eBay Finding API ───────────────────────────────────────────────────
EBAY_FINDING_URL = "https://svcs.ebay.com/services/search/FindingService/v1"


async def search_ebay(query: str, limit: int = 25) -> List[Dict[str, Any]]:
    """Search eBay via the Finding API for Coca-Cola merchandise."""
    app_id = settings.EBAY_APP_ID
    if not app_id:
        logger.info("EBAY_APP_ID not set — skipping eBay search")
        return []

    params = {
        "OPERATION-NAME": "findItemsByKeywords",
        "SERVICE-VERSION": "1.0.0",
        "SECURITY-APPNAME": app_id,
        "RESPONSE-DATA-FORMAT": "JSON",
        "REST-PAYLOAD": "true",
        "keywords": query,
        "paginationInput.entriesPerPage": str(limit),
        "sortOrder": "BestMatch",
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(EBAY_FINDING_URL, params=params)
            resp.raise_for_status()
            data = resp.json()

        response_list = data.get("findItemsByKeywordsResponse", [{}])
        if not response_list:
            return []

        search_result = response_list[0].get("searchResult", [{}])
        if not search_result:
            return []

        items = search_result[0].get("item", [])
        results: List[Dict[str, Any]] = []

        for item in items:
            try:
                title = _first(item.get("title", []))
                view_url = _first(item.get("viewItemURL", []))
                gallery = _first(item.get("galleryURL", []))
                selling = item.get("sellingStatus", [{}])[0]
                price_info = selling.get("currentPrice", [{}])[0]
                price = float(price_info.get("__value__", 0))
                currency = price_info.get("@currencyId", "USD")

                seller_info = item.get("sellerInfo", [{}])[0]
                seller_name = _first(
                    seller_info.get("sellerUserName", ["unknown"])
                )
                feedback_score = int(
                    _first(seller_info.get("feedbackScore", ["0"]))
                )
                positive_pct = float(
                    _first(seller_info.get("positiveFeedbackPercent", ["0"]))
                )
                # Convert positive-feedback % to a 1–5 star scale
                seller_rating = round(positive_pct / 20, 1) if positive_pct else 2.5

                results.append({
                    "marketplace": "eBay",
                    "product_title": title,
                    "product_url": view_url,
                    "image_url": gallery,
                    "price": price,
                    "currency": currency,
                    "seller_name": seller_name,
                    "seller_rating": seller_rating,
                    "seller_reviews": feedback_score,
                    "is_authorized": False,
                })
            except (IndexError, KeyError, ValueError) as exc:
                logger.debug("Skipping eBay item: %s", exc)
                continue

        logger.info("eBay search for '%s' returned %d items", query, len(results))
        return results

    except httpx.HTTPStatusError as exc:
        logger.error("eBay API HTTP error: %s", exc.response.status_code)
    except Exception as exc:
        logger.error("eBay search failed: %s", exc)
    return []


def _first(lst):
    """Safely return the first element of a list."""
    return lst[0] if lst else None


# ── 3. Amazon search via web scraping ─────────────────────────────────────
AMAZON_SEARCH_URL = "https://www.amazon.com/s"


async def search_amazon(query: str, limit: int = 25, source_query: str = "") -> List[Dict[str, Any]]:
    """Scrape Amazon search results for Coca-Cola merchandise."""
    sem = _get_amazon_semaphore()
    try:
        async with sem:
            params = {"k": query, "ref": "nb_sb_noss"}
            async with httpx.AsyncClient(
                headers={**HEADERS, "Accept-Encoding": "gzip, deflate"},
                timeout=20,
                follow_redirects=True,
            ) as client:
                resp = await client.get(AMAZON_SEARCH_URL, params=params)

        if resp.status_code != 200:
            logger.warning("Amazon returned %s for '%s'", resp.status_code, query)
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results: List[Dict[str, Any]] = []

        cards = soup.select('[data-component-type="s-search-result"]')
        for card in cards[:limit]:
            try:
                # ASIN (always present on Amazon result cards)
                asin = card.get("data-asin", "")

                # Title — Amazon uses TWO h2 elements per card:
                #   h2[0] = brand name (e.g. "Coca-Cola")
                #   h2[1] = actual product title (e.g. "Men's T-Shirt")
                # Combine them for a full descriptive title.
                all_h2s = card.select("h2")
                title = None
                if len(all_h2s) >= 2:
                    brand = all_h2s[0].get_text(strip=True)
                    product = all_h2s[1].get_text(strip=True)
                    if product and product.lower().startswith(brand.lower()):
                        title = product
                    elif product:
                        title = f"{brand} {product}"
                    else:
                        title = brand
                elif all_h2s:
                    title = all_h2s[0].get_text(strip=True)
                if not title:
                    continue

                # URL — build from ASIN (most reliable), fallback to href
                product_url = ""
                if asin:
                    product_url = f"https://www.amazon.com/dp/{asin}"
                else:
                    link_el = (
                        card.select_one('a[href*="/dp/"]')
                        or card.select_one("h2 a")
                    )
                    href = link_el.get("href", "") if link_el else ""
                    if href:
                        product_url = (
                            f"https://www.amazon.com{href}"
                            if href.startswith("/") else href
                        )

                # Image
                img_el = card.select_one("img.s-image")
                image_url = img_el.get("src") if img_el else None

                # Price
                price_whole = card.select_one(".a-price-whole")
                price_frac = card.select_one(".a-price-fraction")
                price = None
                if price_whole:
                    whole = (
                        price_whole.get_text(strip=True)
                        .replace(",", "").rstrip(".")
                    )
                    frac = (
                        price_frac.get_text(strip=True) if price_frac else "00"
                    )
                    try:
                        price = float(f"{whole}.{frac}")
                    except ValueError:
                        pass

                # Rating
                rating_el = card.select_one(".a-icon-alt")
                rating_text = rating_el.get_text(strip=True) if rating_el else ""
                seller_rating = 0.0
                rating_match = re.search(r"([\d.]+)\s*out of", rating_text)
                if rating_match:
                    seller_rating = float(rating_match.group(1))

                # Review count
                review_el = card.select_one(
                    '[aria-label*="stars"] + span, '
                    ".a-size-base.s-underline-text"
                )
                review_count = 0
                if review_el:
                    review_text = review_el.get_text(strip=True).replace(",", "")
                    review_match = re.search(r"(\d+)", review_text)
                    if review_match:
                        review_count = int(review_match.group(1))

                if title and price and price > 0:
                    results.append({
                        "marketplace": "Amazon",
                        "product_title": title,
                        "product_url": product_url,
                        "image_url": image_url,
                        "price": price,
                        "currency": "USD",
                        "seller_name": "Amazon Seller",
                        "seller_rating": seller_rating,
                        "seller_reviews": review_count,
                        "is_authorized": False,
                        "source_query": source_query or query,
                    })
            except Exception as exc:
                logger.debug("Skipping Amazon card: %s", exc)
                continue

        logger.info("Amazon search for '%s' returned %d items", query, len(results))
        return results

    except Exception as exc:
        logger.error("Amazon search failed for '%s': %s", query, exc)
        return []


# ── Demo marketplace data (fallback when APIs unavailable) ────────────────
DEMO_MARKETPLACE_LISTINGS: List[Dict[str, Any]] = [
    {
        "marketplace": "eBay",
        "product_title": "COCA COLA WORLD CUP 2026 LIMITED EDITION JERSEY - RARE!!",
        "product_url": "https://www.ebay.com/itm/fake-listing-001",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Counterfeit+Jersey",
        "price": 19.99, "currency": "USD",
        "seller_name": "cheap_sports_deals_88",
        "seller_rating": 2.3, "seller_reviews": 4,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "Official FIFA World Cup 2026 Coca Cola Collectible Bottle Set x6",
        "product_url": "https://www.ebay.com/itm/fake-listing-002",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Bottles",
        "price": 8.50, "currency": "USD",
        "seller_name": "worldcup_merch_store",
        "seller_rating": 3.1, "seller_reviews": 7,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "Coke FIFA 2026 Pin Badge Collection FULL SET - Fast Ship",
        "product_url": "https://www.ebay.com/itm/fake-listing-003",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Pins",
        "price": 6.99, "currency": "USD",
        "seller_name": "pins_n_badges_4_u",
        "seller_rating": 3.8, "seller_reviews": 12,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "World Cup 2026 Coca-Cola Scarf - NEW OFFICIAL MERCHANDISE",
        "product_url": "https://www.ebay.com/itm/fake-listing-004",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Scarf",
        "price": 5.99, "currency": "USD",
        "seller_name": "soccerfanzone",
        "seller_rating": 4.1, "seller_reviews": 23,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "Coca Cola x FIFA World Cup Trophy Keychain Replica Gold",
        "product_url": "https://www.ebay.com/itm/fake-listing-005",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Keychain",
        "price": 2.49, "currency": "USD",
        "seller_name": "luxe_keychains",
        "seller_rating": 2.9, "seller_reviews": 3,
        "is_authorized": False,
    },
    {
        "marketplace": "Amazon",
        "product_title": "FIFA 2026 Coca-Cola Limited Edition Can - Collector Item",
        "product_url": "https://www.amazon.com/dp/fake-listing-006",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Can",
        "price": 0.99, "currency": "USD",
        "seller_name": "BargainSodaCo",
        "seller_rating": 3.5, "seller_reviews": 8,
        "is_authorized": False,
    },
    {
        "marketplace": "Amazon",
        "product_title": "World Cup 2026 Coca Cola Soccer Ball Official Match Size 5",
        "product_url": "https://www.amazon.com/dp/fake-listing-007",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Ball",
        "price": 9.99, "currency": "USD",
        "seller_name": "GlobalSportsDeals",
        "seller_rating": 3.2, "seller_reviews": 15,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "RARE Coca-Cola World Cup 2026 Sticker Album COMPLETE",
        "product_url": "https://www.ebay.com/itm/fake-listing-008",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Album",
        "price": 34.99, "currency": "USD",
        "seller_name": "sticker_king_2025",
        "seller_rating": 4.5, "seller_reviews": 45,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "Coca Cola World Cup 2026 Travel Thermos Mug - Red Edition",
        "product_url": "https://www.ebay.com/itm/fake-listing-009",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Mug",
        "price": 4.99, "currency": "USD",
        "seller_name": "mugs_cups_more",
        "seller_rating": 2.7, "seller_reviews": 6,
        "is_authorized": False,
    },
    {
        "marketplace": "Amazon",
        "product_title": "Coca-Cola FIFA World Cup Poster Set 2026 - Stadium Collection",
        "product_url": "https://www.amazon.com/dp/fake-listing-010",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Posters",
        "price": 3.49, "currency": "USD",
        "seller_name": "PosterWorldShop",
        "seller_rating": 3.9, "seller_reviews": 19,
        "is_authorized": False,
    },
    {
        "marketplace": "eBay",
        "product_title": "Coke World Cup 2026 Special Edition Jersey M L XL XXL",
        "product_url": "https://www.ebay.com/itm/fake-listing-011",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Knockoff+Jersey",
        "price": 14.99, "currency": "USD",
        "seller_name": "jersey_warehouse_88",
        "seller_rating": 1.8, "seller_reviews": 2,
        "is_authorized": False,
    },
    {
        "marketplace": "Amazon",
        "product_title": "Coca-Cola Commemorative Glass Bottle FIFA World Cup 2026",
        "product_url": "https://www.amazon.com/dp/fake-listing-012",
        "image_url": "https://placehold.co/400x400/dc2626/ffffff?text=Fake+Bottle",
        "price": 1.99, "currency": "USD",
        "seller_name": "collectibles_mart_99",
        "seller_rating": 3.4, "seller_reviews": 9,
        "is_authorized": False,
    },
]


# ── Category keywords & matching ──────────────────────────────────────────
SUBCATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "shirt": ["shirt", "t-shirt", "tee", "jersey", "polo"],
    "shirts": ["shirt", "t-shirt", "tee", "jersey", "polo"],
    "hat": ["hat", "cap", "snapback", "beanie", "visor", "trucker"],
    "hats": ["hat", "cap", "snapback", "beanie", "visor", "trucker"],
    "bottle": ["bottle", "bottles"],
    "bottles": ["bottle", "bottles"],
    "mug": ["mug", "mugs", "cup", "tumbler", "drinkware"],
    "mugs": ["mug", "mugs", "cup", "tumbler", "drinkware"],
    "cup": ["cup", "cups", "mug", "tumbler"],
    "cups": ["cup", "cups", "mug", "tumbler"],
    "sign": ["sign", "signs", "neon", "tin sign", "metal sign", "wall art"],
    "signs": ["sign", "signs", "neon", "tin sign", "metal sign", "wall art"],
    "poster": ["poster", "posters", "wall art", "advertisement"],
    "posters": ["poster", "posters", "wall art", "advertisement"],
    "hoodie": ["hoodie", "hoodies", "sweatshirt", "pullover", "crewneck", "sweater"],
    "hoodies": ["hoodie", "hoodies", "sweatshirt", "pullover", "sweater"],
    "jacket": ["jacket", "jackets", "bomber", "windbreaker", "coat"],
    "bag": ["bag", "bags", "backpack", "tote", "duffle"],
    "bags": ["bag", "bags", "backpack", "tote", "duffle"],
    "sticker": ["sticker", "stickers", "decal", "patch", "emblem"],
    "stickers": ["sticker", "stickers", "decal", "patch"],
    "toy": ["toy", "toys", "model", "die cast", "figurine"],
    "toys": ["toy", "toys", "model", "die cast", "figurine"],
    "vintage": ["vintage", "retro", "antique"],
    "collectible": ["collectible", "collectibles", "memorabilia", "limited edition"],
    "collectibles": ["collectible", "collectibles", "memorabilia", "limited edition"],
    "world cup": ["world cup", "fifa", "soccer", "football"],
    "fifa": ["fifa", "world cup", "soccer", "football"],
    "cooler": ["cooler", "coolers", "mini fridge", "ice chest", "ice bucket"],
    "keychain": ["keychain", "keychains", "key ring", "lanyard"],
    "phone case": ["phone case", "iphone case", "phone cover"],
    "coaster": ["coaster", "coasters", "drink coaster", "bar mat"],
}


def _title_matches_keywords(title: str, keywords: List[str]) -> bool:
    """Check if a product title contains any of the keywords.

    Uses word-boundary matching so 'cap' won't match 'capsule' and
    'top' won't match 'stopwatch'.
    Multi-word keywords (e.g. 'tin sign') use plain substring matching.
    Also handles false-positive exclusions (e.g. 'cup' should not match 'World Cup').
    """
    title_lower = title.lower()

    # Phrases that cause false positives for short keywords
    _FALSE_POSITIVE_PHRASES = {
        "cup": ["world cup"],
    }

    for kw in keywords:
        if " " in kw:
            # Multi-word: substring is fine
            if kw in title_lower:
                return True
        else:
            # Single word: use word boundaries
            check_text = title_lower
            # Remove known false-positive phrases before checking
            for phrase in _FALSE_POSITIVE_PHRASES.get(kw, []):
                check_text = check_text.replace(phrase, "")
            if re.search(r"\b" + re.escape(kw) + r"\b", check_text):
                return True
    return False


# ── Matching helpers ──────────────────────────────────────────────────────
def _best_official_match(
    listing_title: str, official_products: List[Dict]
) -> tuple:
    """
    Find the best-matching official product for a marketplace listing.
    Uses token-overlap (Jaccard similarity) for fuzzy matching.
    Returns (matched_product | None, similarity_score).
    """
    listing_tokens = set(re.findall(r"\w+", listing_title.lower()))
    best_product = None
    best_score = 0.0

    for product in official_products:
        product_tokens = set(re.findall(r"\w+", product["name"].lower()))
        product_tokens.update({"coca", "cola", "coke"})
        intersection = listing_tokens & product_tokens
        union = listing_tokens | product_tokens
        if union:
            score = len(intersection) / len(union)
            if score > best_score:
                best_score = score
                best_product = product

    return best_product, round(best_score, 2)


# ── CounterfeitDetector class ─────────────────────────────────────────────
class CounterfeitDetector:
    """Detects counterfeit Coca-Cola merchandise on online marketplaces."""

    PROTECTED_TERMS = [
        "FIFA World Cup 2026", "FIFA Official", "Official Licensed",
        "World Cup™", "FIFA™", "FIFA 2026", "Official Merchandise",
        "Officially Licensed", "FIFA World Cup", "Coca-Cola", "Coca Cola",
        "Coke",
    ]

    SEARCH_QUERIES = [
        # Apparel
        "Coca-Cola shirt",
        "Coca Cola t-shirt",
        "Coke t-shirt tee",
        "Coca-Cola hoodie sweatshirt",
        "Coca Cola jacket",
        "Coca-Cola jersey",
        # Headwear
        "Coca-Cola hat",
        "Coca Cola cap snapback trucker",
        "Coke beanie hat",
        # Drinkware
        "Coca-Cola mug",
        "Coca Cola cup tumbler",
        "Coke glass pint glass",
        "Coca-Cola water bottle thermos",
        # Bottles & cans
        "Coca-Cola bottle vintage",
        "Coca Cola glass bottle collectible",
        "Coke can limited edition",
        "Coca-Cola bottle unopened",
        # Signs, posters & decor
        "Coca-Cola sign",
        "Coca Cola poster",
        "Coke neon sign",
        "Coca-Cola tin metal sign",
        "Coca Cola wall art decor",
        "Coca-Cola vintage advertisement",
        # Collectibles & memorabilia
        "Coca-Cola collectible",
        "Coca Cola memorabilia",
        "Coke vintage antique",
        "Coca-Cola toy model truck",
        "Coca Cola pin badge",
        "Coca-Cola coin set",
        # Accessories
        "Coca-Cola bag backpack",
        "Coca Cola keychain lanyard",
        "Coke sunglasses",
        "Coca-Cola phone case",
        "Coca Cola sticker decal",
        "Coca-Cola patch embroidered",
        # World Cup / FIFA
        "Coca-Cola World Cup 2026",
        "Coca Cola FIFA merchandise",
        "Coke World Cup collectible",
        "Coca-Cola FIFA 2026 shirt",
        "Coca Cola World Cup jersey",
        "Coca-Cola soccer football",
        # Kitchen & home
        "Coca-Cola cooler",
        "Coca Cola mini fridge",
        "Coke ice bucket",
        "Coca-Cola tray serving",
        "Coca Cola coaster set",
        # Vintage & rare
        "Coca-Cola vintage rare",
        "Coca Cola retro classic",
        "Coke 1950s 1960s 1970s",
        "Coca-Cola original old",
    ]

    # ── Public API ─────────────────────────────────────────────────────

    async def get_official_products(self) -> List[Dict]:
        """Return the reference database of official Coca-Cola products."""
        return await scrape_coca_cola_store()

    async def get_all_flagged(
        self,
        status: Optional[str] = None,
        marketplace: Optional[str] = None,
    ) -> List[Dict]:
        """
        Core detection pipeline:
        1. Load official products from Coca-Cola Store
        2. Search eBay & Amazon for marketplace listings
        3. Match & score each listing for counterfeit risk
        """
        cached = _get_cached("flagged_listings")

        # On cold start (especially Vercel serverless), load from disk cache
        # before attempting a live scrape that may fail from cloud IPs.
        if cached is None:
            from modules.disk_cache import load as _disk_load, save as _disk_save
            saved = _disk_load("counterfeit")
            if saved and isinstance(saved, list) and len(saved) > 0:
                logger.info("Loaded %d listings from disk cache (cold start)", len(saved))
                _set_cached("flagged_listings", saved)
                cached = saved

        if cached is None:
            official_products = await scrape_coca_cola_store()
            marketplace_listings = await self._search_all_marketplaces()
            cached = self._score_listings(marketplace_listings, official_products)
            _set_cached("flagged_listings", cached)

            # Persist to disk so data survives server restarts
            from modules.disk_cache import save as _disk_save
            _disk_save("counterfeit", cached)

        listings = list(cached)

        if status:
            listings = [l for l in listings if l["status"] == status]
        if marketplace:
            listings = [
                l for l in listings
                if l["marketplace"].lower() == marketplace.lower()
            ]
        return listings

    async def get_summary_stats(self) -> Dict:
        """Dashboard summary statistics."""
        listings = await self.get_all_flagged()
        if not listings:
            return {
                "total_flagged": 0,
                "high_risk": 0,
                "medium_risk": 0,
                "low_risk": 0,
                "takedowns_sent": 0,
                "removed": 0,
                "by_marketplace": {},
                "avg_risk_score": 0,
                "total_value_at_risk": 0,
            }

        by_mp: Dict[str, int] = {}
        for l in listings:
            by_mp[l["marketplace"]] = by_mp.get(l["marketplace"], 0) + 1

        return {
            "total_flagged": len(listings),
            "high_risk": sum(1 for l in listings if l["risk_score"] >= 80),
            "medium_risk": sum(1 for l in listings if 50 <= l["risk_score"] < 80),
            "low_risk": sum(1 for l in listings if l["risk_score"] < 50),
            "takedowns_sent": sum(
                1 for l in listings if l["status"] == "takedown_sent"
            ),
            "removed": sum(1 for l in listings if l["status"] == "removed"),
            "by_marketplace": by_mp,
            "avg_risk_score": round(
                sum(l["risk_score"] for l in listings) / len(listings), 1
            ),
            "total_value_at_risk": round(
                sum(l["price"] for l in listings), 2
            ),
        }

    async def scan_marketplace(self, query: str) -> List[Dict]:
        """Run a targeted marketplace scan for a Coca-Cola sub-category.
        
        Strategy:
        1. First, filter the existing cached/disk data by query keywords
           for an instant partial result.
        2. Then fire a small number of live Amazon searches (max 3 queries)
           to find additional listings.
        3. Merge, deduplicate, score, and return.
        
        NOTE: This is a one-off search — results are returned directly
        without overwriting the main flagged_listings cache or disk data.
        """
        official_products = await scrape_coca_cola_store()

        q = query.strip()
        q_lower = q.lower()

        # ── Step 1: Filter existing cached data for instant results ────
        match_keywords = SUBCATEGORY_KEYWORDS.get(q_lower, [q_lower])

        main_data = _get_cached("flagged_listings")
        if not main_data:
            from modules.disk_cache import load as _disk_load
            main_data = _disk_load("counterfeit") or []

        cached_matches = [
            item for item in main_data
            if _title_matches_keywords(item.get("product_title", ""), match_keywords)
        ]

        # ── Step 2: Small number of live searches for fresh data ───────
        queries = [f"Coca-Cola {q}", f"Coca Cola {q}", f"Coke {q}"]
        logger.info("Sub-category scan '%s': %d cached matches + %d live queries",
                     q, len(cached_matches), len(queries))

        tasks = [search_amazon(variant) for variant in queries]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        raw: List[Dict] = list(cached_matches)
        for result in results:
            if isinstance(result, list):
                # Filter live results to only include items matching the category
                for item in result:
                    if _title_matches_keywords(item.get("product_title", ""), match_keywords):
                        raw.append(item)

        # Deduplicate by URL
        deduped: List[Dict] = []
        seen: set = set()
        for item in raw:
            key = item.get("product_url", "") or re.sub(
                r"\W+", " ", item["product_title"].lower()
            ).strip()
            if key and key not in seen:
                seen.add(key)
                deduped.append(item)

        scored = self._score_listings(deduped, official_products)
        logger.info("Sub-category scan '%s': %d final results", q, len(scored))
        return scored

    async def scan_marketplace_stream(self, query: str):
        """Progressive scan: yields (phase, results) tuples.

        Phase 1 — "cached":  instant filtered results from disk/memory.
        Phase 2 — "live":    each Amazon query result as it completes.
        Phase 3 — "done":    final metadata.

        Results are deduplicated and scored incrementally.
        """
        import time as _time
        t0 = _time.monotonic()

        official_products = await scrape_coca_cola_store()

        q = query.strip()
        q_lower = q.lower()

        # Use module-level keyword map
        match_keywords = SUBCATEGORY_KEYWORDS.get(q_lower, [q_lower])

        main_data = _get_cached("flagged_listings")
        if not main_data:
            from modules.disk_cache import load as _disk_load
            main_data = _disk_load("counterfeit") or []

        cached_matches = [
            item for item in main_data
            if _title_matches_keywords(item.get("product_title", ""), match_keywords)
        ]

        # Track URLs we've already sent to avoid duplicates
        seen: set = set()
        for item in cached_matches:
            key = item.get("product_url", "") or re.sub(r"\W+", " ", item["product_title"].lower()).strip()
            seen.add(key)

        # Phase 1: yield cached results immediately
        scored_cached = self._score_listings(cached_matches, official_products)
        yield ("cached", scored_cached)

        # Phase 2: fire live Amazon queries and yield each as it finishes
        queries = [f"Coca-Cola {q}", f"Coca Cola {q}", f"Coke {q}"]
        logger.info("Streaming scan '%s': %d cached + %d live queries", q, len(scored_cached), len(queries))

        for i, variant in enumerate(queries):
            try:
                results = await search_amazon(variant)
                if not isinstance(results, list):
                    continue
                # Deduplicate and filter to only items matching the category
                new_items = []
                for item in results:
                    key = item.get("product_url", "") or re.sub(r"\W+", " ", item["product_title"].lower()).strip()
                    if key and key not in seen and _title_matches_keywords(item.get("product_title", ""), match_keywords):
                        seen.add(key)
                        new_items.append(item)
                if new_items:
                    scored_new = self._score_listings(new_items, official_products)
                    yield ("live", scored_new)
            except Exception as e:
                logger.warning("Streaming scan query '%s' failed: %s", variant, e)

        elapsed = round(_time.monotonic() - t0, 1)
        yield ("done", {"total_sent": len(seen), "elapsed": elapsed})

    def calculate_risk_score(self, product: Dict) -> Dict:
        """Calculate counterfeit risk score for a single product."""
        score = 0
        flags: List[str] = []

        # Price anomaly
        msrp = product.get("expected_msrp")
        price = product.get("price")
        if msrp and price and msrp > 0:
            price_ratio = price / msrp
            if price_ratio < 0.3:
                score += 35
                flags.append(
                    f"Price {round((1 - price_ratio) * 100)}% below MSRP"
                )
            elif price_ratio < 0.5:
                score += 25
                flags.append(
                    f"Price {round((1 - price_ratio) * 100)}% below MSRP"
                )
            elif price_ratio < 0.7:
                score += 15
                flags.append(
                    f"Price {round((1 - price_ratio) * 100)}% below MSRP"
                )
            elif price_ratio > 2.0:
                score += 10
                flags.append("Price significantly above MSRP (scalping concern)")

        # Seller reputation
        rating = product.get("seller_rating", 5)
        if rating < 2.5:
            score += 25
            flags.append(f"Very low seller rating ({rating})")
        elif rating < 3.5:
            score += 15
            flags.append(f"Low seller rating ({rating})")

        reviews = product.get("seller_reviews", 100)
        if reviews < 5:
            score += 20
            flags.append(f"Only {reviews} reviews — new/suspect seller")
        elif reviews < 15:
            score += 10
            flags.append(f"Only {reviews} reviews")

        # Trademark usage
        title = product.get("product_title", "")
        if self._contains_protected_terms(title):
            if not product.get("is_authorized", False):
                score += 15
                flags.append("Uses protected Coca-Cola/FIFA trademarks")

        # Suspicious title keywords
        sus_keywords = ["rare", "limited", "official", "authentic", "genuine"]
        title_lower = title.lower()
        found_sus = [kw for kw in sus_keywords if kw in title_lower]
        if found_sus and not product.get("is_authorized", False):
            score += 5
            flags.append(f"Suspicious keywords: {', '.join(found_sus)}")

        # Unauthorized seller
        if not product.get("is_authorized", False):
            score += 5
            flags.append("Unauthorized seller")

        return {
            "risk_score": min(score, 100),
            "risk_flags": flags,
        }

    def generate_takedown_request(self, listing_id: int) -> Dict:
        """Generate a DMCA/takedown request for a flagged listing."""
        cached = _get_cached("flagged_listings")
        if not cached:
            return {"error": "No listings available. Run a scan first."}

        listing = None
        for l in cached:
            if l.get("id") == listing_id:
                listing = l
                break
        if not listing:
            return {"error": f"Listing {listing_id} not found"}

        return {
            "listing_id": listing_id,
            "type": "DMCA Takedown Request",
            "marketplace": listing["marketplace"],
            "listing_url": listing["product_url"],
            "product_title": listing["product_title"],
            "risk_score": listing["risk_score"],
            "evidence": {
                "trademark_violations": listing["risk_flags"],
                "image_similarity": listing.get("similarity_score", 0),
                "matched_official_product": listing.get(
                    "matched_official_product", "N/A"
                ),
                "price_anomaly": (
                    f"Listed at ${listing['price']:.2f} vs "
                    f"MSRP ${listing.get('expected_msrp', 0):.2f}"
                ),
            },
            "generated_at": datetime.now().isoformat(),
            "template": (
                f"Dear {listing['marketplace']} Trust & Safety Team,\n\n"
                f"We are writing on behalf of The Coca-Cola Company to report "
                f"a listing that infringes on our registered trademarks and "
                f"intellectual property.\n\n"
                f"Listing URL: {listing['product_url']}\n"
                f"Listing Title: {listing['product_title']}\n"
                f"Seller: {listing['seller_name']}\n\n"
                f"This listing uses the registered trademarks of The Coca-Cola "
                f"Company and FIFA without authorization. Our AI analysis "
                f"indicates a {listing['risk_score']}% probability that this is "
                f"counterfeit merchandise.\n\n"
                f"Evidence:\n"
                + "\n".join(f"  - {flag}" for flag in listing["risk_flags"])
                + "\n\nWe request immediate removal of this listing.\n\n"
                f"Sincerely,\nCoca-Cola Brand Protection Team"
            ),
        }

    # ── Internal ───────────────────────────────────────────────────────

    async def _search_all_marketplaces(self) -> List[Dict[str, Any]]:
        """Search eBay and Amazon with multiple Coca-Cola queries."""
        all_results: List[Dict] = []
        has_api_results = False

        # Run all searches concurrently
        tasks = []
        for query in self.SEARCH_QUERIES:
            tasks.append(search_ebay(query))
            tasks.append(search_amazon(query, source_query=query))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, list) and result:
                all_results.extend(result)
                has_api_results = True

        # Deduplicate by title
        deduped: List[Dict] = []
        seen_titles: set = set()
        for item in all_results:
            key = re.sub(r"\W+", " ", item["product_title"].lower()).strip()
            if key not in seen_titles:
                seen_titles.add(key)
                deduped.append(item)

        if not deduped:
            logger.info(
                "No live marketplace results — using demo data. "
                "Set EBAY_APP_ID in .env for real eBay results."
            )
            deduped = list(DEMO_MARKETPLACE_LISTINGS)

        logger.info(
            "Total marketplace listings: %d (live=%s)",
            len(deduped), has_api_results,
        )
        return deduped

    def _score_listings(
        self,
        listings: List[Dict],
        official_products: List[Dict],
    ) -> List[Dict]:
        """Match each marketplace listing to official products and score."""
        scored: List[Dict] = []
        for idx, listing in enumerate(listings, 1):
            match, similarity = _best_official_match(
                listing["product_title"], official_products
            )

            expected_msrp = match["msrp"] if match else listing["price"] * 2
            enriched = {
                **listing,
                "id": idx,
                "expected_msrp": expected_msrp,
                "matched_official_product": match["name"] if match else "Unknown",
                "similarity_score": similarity,
                "created_at": datetime.now().isoformat(),
            }

            risk = self.calculate_risk_score(enriched)
            enriched["risk_score"] = risk["risk_score"]
            enriched["risk_flags"] = risk["risk_flags"]

            # Assign status based on risk score
            if enriched["risk_score"] >= 80:
                enriched["status"] = "flagged"
            elif enriched["risk_score"] >= 50:
                enriched["status"] = "reviewed"
            else:
                enriched["status"] = "low_risk"

            scored.append(enriched)

        scored.sort(key=lambda x: x["risk_score"], reverse=True)
        return scored

    def _contains_protected_terms(self, text: str) -> bool:
        text_lower = text.lower()
        return any(term.lower() in text_lower for term in self.PROTECTED_TERMS)
