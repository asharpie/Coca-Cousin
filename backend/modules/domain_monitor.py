"""
Module 2: Fake Domain & Phishing Detection

Discovers suspicious domains from Certificate Transparency logs (crt.sh),
enriches them with RDAP (modern WHOIS) data and HTTP probing,
then scores each for brand-infringement / phishing risk.
"""

import asyncio
import logging
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────
# Cache
# ──────────────────────────────────────────────────────────────────────
_domain_cache: Dict[str, Dict] = {}
_cache_ts: float = 0
CACHE_TTL = 900  # 15 minutes
_executor = ThreadPoolExecutor(max_workers=6)

# ── Background scan state ──
_scan_in_progress: bool = False
_scan_lock: Optional[asyncio.Lock] = None
_last_scan_duration: float = 0.0
_periodic_task: Optional[asyncio.Task] = None
AUTO_REFRESH_INTERVAL = 900  # 15 minutes


def _get_lock() -> asyncio.Lock:
    global _scan_lock
    if _scan_lock is None:
        _scan_lock = asyncio.Lock()
    return _scan_lock


def clear_cache():
    global _domain_cache, _cache_ts
    _domain_cache = {}
    _cache_ts = 0


# ──────────────────────────────────────────────────────────────────────
# Official / whitelisted domains (never flag these)
# ──────────────────────────────────────────────────────────────────────
OFFICIAL_DOMAIN_ROOTS = {
    "coca-cola.com", "cocacola.com", "coca-colacompany.com",
    "thecocacolacompany.com", "coke.com", "coca-colastore.com",
    "cokestore.com", "fifa.com", "fifa2026.com",
    "cocacolaunited.com", "cocacolaep.com",
    "coca-colahellenic.com", "coca-colafemsa.com",
    "cokesolutions.com", "cokeonena.com",
    "cocacolascholarsfoundation.org", "worldofcoca-cola.com",
    "coca-colafreestyle.com", "coca-colaproductfacts.com",
    "cokecce.com", "coca-colajourney.com",
    "ilovecokerewards.com", "cokeurl.com",
    "mycokerewards.com", "coca-cola.co.uk",
    "coca-cola.de", "coca-cola.fr", "coca-cola.es",
    "coca-cola.co.jp", "coca-cola.com.cn",
    "coca-cola.com.au", "coca-cola.ca",
    "coca-cola.com.mx", "coca-cola.com.br",
}


def _is_official_domain(domain: str) -> bool:
    """Check whether domain is or is a subdomain of an official domain."""
    domain = domain.lower().strip()
    for root in OFFICIAL_DOMAIN_ROOTS:
        if domain == root or domain.endswith("." + root):
            return True
    return False


# ──────────────────────────────────────────────────────────────────────
# Search configuration
# ──────────────────────────────────────────────────────────────────────
CRT_KEYWORDS = [
    # Core brand (these are the high-value queries that actually find certs)
    "cocacola",
    "coca-cola",
    "c0ca-c0la",
    "c0cacola",
    "cocac0la",
    # Combo keywords (crt.sh wildcard matches, so these find sub-strings)
    "cokepromo",
    "cokefifa",
    "cocacolafifa",
    "cocacolapromo",
    "cocacolaworldcup",
    "coke2026",
    "cocacola2026",
]

SUSPICIOUS_KEYWORDS = [
    # Brand names
    "cocacola", "coca-cola", "coca_cola", "coke",
    "c0ca", "c0la", "cocacol", "cocacolla",
    # FIFA / World Cup
    "fifa", "worldcup", "world-cup", "2026", "fifa2026",
    # Scam / phishing signals
    "promo", "prize", "ticket", "winner", "free",
    "verify", "login", "official", "claim", "reward",
    "giveaway", "survey", "redeem", "register",
    "sweepstake", "lottery", "voucher", "coupon",
    "discount", "offer", "deal",
]

SUSPICIOUS_TLDS = {
    ".shop", ".store", ".online", ".icu", ".top", ".xyz",
    ".click", ".buzz", ".site", ".fun", ".club", ".live",
    ".info", ".space", ".link", ".work", ".rest",
    ".app", ".dev", ".page", ".win", ".bid", ".loan",
}


# ──────────────────────────────────────────────────────────────────────
# crt.sh  —  Certificate Transparency log search
# ──────────────────────────────────────────────────────────────────────
async def search_crt_sh(keyword: str, limit: int = 250, retries: int = 1) -> List[Dict]:
    """Query crt.sh for certificates matching *keyword* with retry."""
    url = "https://crt.sh/"
    params = {"q": f"%{keyword}%", "output": "json"}
    for attempt in range(retries + 1):
        try:
            async with httpx.AsyncClient(timeout=15) as cl:
                r = await cl.get(url, params=params)
                if r.status_code == 200:
                    data = r.json()
                    return data[:limit]
                if r.status_code == 503 and attempt < retries:
                    logger.info("crt.sh 503 for '%s', retrying in %ds", keyword, 3 * (attempt + 1))
                    await asyncio.sleep(3 * (attempt + 1))
                    continue
                logger.warning("crt.sh %s for '%s'", r.status_code, keyword)
                return []
        except Exception as e:
            if attempt < retries:
                logger.info("crt.sh error for '%s': %s — retrying", keyword, e)
                await asyncio.sleep(3 * (attempt + 1))
                continue
            logger.warning("crt.sh error for '%s': %s", keyword, e)
            return []
    return []


def _extract_domains(crt_entries: List[Dict]) -> Dict[str, Dict]:
    """Pull unique, non-official domains from crt.sh JSON."""
    out: Dict[str, Dict] = {}
    for entry in crt_entries:
        for raw in entry.get("name_value", "").split("\n"):
            d = raw.strip().lower().lstrip("*.")
            if not d or "." not in d or "*" in d:
                continue
            # Skip org names that slip in (contain spaces)
            if " " in d:
                continue
            if _is_official_domain(d):
                continue
            if d not in out:
                out[d] = {
                    "domain": d,
                    "cert_issued": entry.get("not_before"),
                    "cert_issuer": entry.get("issuer_name", ""),
                }
    return out


# ──────────────────────────────────────────────────────────────────────
# Typosquat generator  —  probes known-pattern permutations via DNS
# ──────────────────────────────────────────────────────────────────────
TYPOSQUAT_CANDIDATES = [
    # ── Homoglyphs / char-swaps ──
    "c0ca-c0la.com", "c0cacola.com", "c0ca-cola.com",
    "coca-c0la.com", "cocac0la.com",
    "ccoa-cola.com", "coa-cola.com", "coca-col.com",
    "cocaacola.com", "coca--cola.com", "cocacolla.com",
    "cooca-cola.com", "cocaa-cola.com", "coca-colaa.com",
    "coca-colla.com", "cocca-cola.com", "coca-ccola.com",
    "coca-cola1.com", "coca-colax.com", "coca-colas.com",
    "xcocacola.com", "mycocacola.com", "thecocacola.com",
    "real-cocacola.com", "official-cocacola.com",
    "cocacola-official.com", "cocacola-real.com",
    "c0ke.com", "c0ke-promo.com",
    # ── Suspicious TLDs: cocacola ──
    "cocacola.shop", "cocacola.store", "cocacola.online",
    "cocacola.site", "cocacola.xyz", "cocacola.top",
    "cocacola.click", "cocacola.info", "cocacola.club",
    "cocacola.live", "cocacola.fun", "cocacola.space",
    "cocacola.win", "cocacola.bid", "cocacola.buzz",
    "cocacola.link", "cocacola.work", "cocacola.rest",
    "cocacola.page", "cocacola.app", "cocacola.dev",
    # ── Suspicious TLDs: coca-cola ──
    "coca-cola.shop", "coca-cola.store", "coca-cola.online",
    "coca-cola.site", "coca-cola.xyz", "coca-cola.top",
    "coca-cola.click", "coca-cola.info", "coca-cola.club",
    "coca-cola.live", "coca-cola.fun", "coca-cola.space",
    "coca-cola.win", "coca-cola.bid", "coca-cola.buzz",
    "coca-cola.link", "coca-cola.page", "coca-cola.app",
    # ── Suspicious TLDs: coke ──
    "coke.shop", "coke.store", "coke.online", "coke.site",
    "coke.xyz", "coke.top", "coke.click", "coke.info",
    "coke.club", "coke.live", "coke.buzz", "coke.fun",
    # ── Brand + promo combos (.com) ──
    "cocacola-promo.com", "cocacola-prize.com", "cocacola-free.com",
    "cocacola-winner.com", "cocacola-tickets.com",
    "cocacola-reward.com", "cocacola-giveaway.com",
    "cocacola-survey.com", "cocacola-redeem.com",
    "cocacola-voucher.com", "cocacola-coupon.com",
    "cocacola-login.com", "cocacola-verify.com",
    "cocacola-claim.com", "cocacola-register.com",
    "cocacola-offer.com", "cocacola-deal.com",
    # ── Brand + promo combos (.shop / .store) ──
    "cocacola-promo.shop", "cocacola-prize.store",
    "cocacola-free.shop", "cocacola-winner.store",
    "cocacola-reward.shop", "cocacola-giveaway.store",
    "coca-cola-promo.shop", "coca-cola-prize.store",
    "coca-cola-free.shop", "coca-cola-winner.store",
    "coca-cola-reward.shop", "coca-cola-giveaway.store",
    # ── Coke + promo combos ──
    "coke-promo.com", "coke-prize.com", "coke-free.com",
    "coke-winner.com", "coke-reward.com",
    "coke-giveaway.com", "coke-tickets.com",
    "coke-promo.shop", "coke-prize.store",
    "coke-free.shop", "coke-reward.store",
    # ── FIFA / World Cup combos ──
    "cocacola-worldcup.com", "cocacola-fifa.com",
    "coca-cola-worldcup.com", "coca-cola-fifa.com",
    "cocacola2026.com", "coca-cola2026.com",
    "coke-worldcup.com", "coke-fifa.com",
    "coke2026.com", "cokefifa.com",
    "cocacola-worldcup.shop", "cocacola-fifa.store",
    "coca-cola-worldcup.shop", "coca-cola-fifa.store",
    "cocacolafifa.com", "cocacolaworldcup.com",
    "cocacola-worldcup2026.com", "coca-cola-worldcup2026.com",
    "coke-worldcup2026.com", "fifa-cocacola.com",
    "fifa-coke.com", "worldcup-cocacola.com",
    "worldcup-coke.com", "fifacocacola.com",
    "worldcupcocacola.com", "fifacoke.com", "worldcupcoke.com",
    "cocacola-fifatickets.com", "cocacola-worldcuptickets.com",
    "coke-fifatickets.com", "coke-worldcuptickets.com",
    "cocacola-fifa2026.com", "coca-cola-fifa2026.com",
    "coke-fifa2026.com", "fifa2026-cocacola.com",
    "fifa2026-coke.com", "worldcup2026-cocacola.com",
    "worldcup2026-coke.com",
    # ── .org / .net alternatives ──
    "cocacola-worldcup.org", "cocacola-fifa.org",
    "cocacola-promo.org", "coca-cola-promo.net",
    "coke-worldcup.org", "coke-fifa.org",
    "cocacola.net", "coca-colafifa.net",
]


async def probe_typosquat_candidates() -> Dict[str, Dict]:
    """DNS-probe a list of generated typosquat domain names."""
    results: Dict[str, Dict] = {}
    loop = asyncio.get_event_loop()

    async def check(domain: str):
        if _is_official_domain(domain):
            return
        try:
            ip = await loop.run_in_executor(_executor, socket.gethostbyname, domain)
            # Domain resolves — it exists!
            results[domain] = {
                "domain": domain,
                "cert_issued": None,
                "cert_issuer": "",
                "hosting_ip": ip,
                "source": "typosquat_probe",
            }
        except socket.gaierror:
            pass  # doesn't resolve — not registered

    # Probe in batches of 20
    for i in range(0, len(TYPOSQUAT_CANDIDATES), 20):
        batch = TYPOSQUAT_CANDIDATES[i : i + 20]
        await asyncio.gather(*[check(d) for d in batch])

    return results


# ──────────────────────────────────────────────────────────────────────
# RDAP  —  modern WHOIS (async, JSON, no extra library)
# ──────────────────────────────────────────────────────────────────────
async def rdap_lookup(domain: str) -> Dict:
    """Fetch registration data via RDAP."""
    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=True) as cl:
            r = await cl.get(f"https://rdap.org/domain/{domain}")
            if r.status_code != 200:
                return {"registrar": "Unknown", "creation_date": None}
            data = r.json()
            # Registrar
            registrar = "Unknown"
            for ent in data.get("entities", []):
                if "registrar" in ent.get("roles", []):
                    vc = ent.get("vcardArray", [None, []])
                    if len(vc) > 1:
                        for item in vc[1]:
                            if item[0] == "fn":
                                registrar = item[3]
                                break
                    break
            # Creation date
            creation = None
            for ev in data.get("events", []):
                if ev.get("eventAction") == "registration":
                    creation = ev.get("eventDate")
                    break
            return {"registrar": registrar, "creation_date": creation}
    except Exception:
        return {"registrar": "Unknown", "creation_date": None}


# ──────────────────────────────────────────────────────────────────────
# HTTP probe  —  SSL check, page title, liveness
# ──────────────────────────────────────────────────────────────────────
async def probe_http(domain: str) -> Dict:
    """Probe domain over HTTP/HTTPS for liveness, SSL, page title."""
    result = {
        "is_live": False, "has_ssl": False, "page_title": None,
        "hosting_ip": None, "status_code": None, "final_url": None,
    }
    # DNS
    loop = asyncio.get_event_loop()
    try:
        ip = await loop.run_in_executor(_executor, socket.gethostbyname, domain)
        result["hosting_ip"] = ip
    except Exception:
        return result

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    for scheme in ("https", "http"):
        try:
            async with httpx.AsyncClient(
                timeout=6, follow_redirects=True, max_redirects=4, verify=False
            ) as cl:
                r = await cl.get(f"{scheme}://{domain}", headers=headers)
                result["is_live"] = True
                result["status_code"] = r.status_code
                result["final_url"] = str(r.url)
                result["has_ssl"] = str(r.url).startswith("https")
                m = re.search(
                    r"<title[^>]*>(.*?)</title>",
                    r.text[:8000],
                    re.IGNORECASE | re.DOTALL,
                )
                if m:
                    result["page_title"] = m.group(1).strip()[:200]
                break
        except Exception:
            continue
    return result


# ──────────────────────────────────────────────────────────────────────
# Risk scoring engine
# ──────────────────────────────────────────────────────────────────────
def _levenshtein(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if not s2:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for c1 in s1:
        curr = [prev[0] + 1]
        for j, c2 in enumerate(s2):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
        prev = curr
    return prev[-1]


def _check_typosquat(domain: str) -> Tuple[bool, Optional[str], Optional[int]]:
    """Check if domain base is a typosquat of official brand names."""
    TARGETS = ["coca-cola", "cocacola", "coke", "fifa"]
    base = domain.split(".")[0].lower()
    for t in TARGETS:
        d = _levenshtein(base, t)
        if 0 < d <= 3:
            return True, f"{t}.com", d
    return False, None, None


def score_domain(info: Dict) -> Dict:
    """Calculate risk score + flags for a candidate domain."""
    domain = info["domain"]
    dl = domain.lower()
    score = 0
    flags: List[str] = []

    # ── Keywords ──
    hits = [k for k in SUSPICIOUS_KEYWORDS if k in dl]
    if hits:
        brand_hits = [h for h in hits if h in ("cocacola", "coca-cola", "coke", "fifa")]
        other_hits = [h for h in hits if h not in brand_hits]
        # Brand name in domain = strong signal; extra suspicious words add more
        score += min(len(brand_hits) * 12 + len(other_hits) * 7, 35)
        flags.append(f"Contains brand keywords: {hits}")

    # ── TLD ──
    tld = "." + domain.rsplit(".", 1)[-1]
    if tld in SUSPICIOUS_TLDS:
        score += 15
        flags.append(f"Uses suspicious TLD ({tld})")

    # ── Typosquat ──
    is_typo, target, dist = _check_typosquat(domain)
    info["is_typosquat"] = is_typo
    info["typosquat_target"] = target
    if is_typo:
        score += 25
        flags.append(f"Possible typosquat of {target} (edit distance: {dist})")

    # ── Homoglyph ──
    normalized = dl.replace("0", "o").replace("1", "l")
    for brand in ("coca-cola", "cocacola"):
        if brand in normalized and brand not in dl:
            score += 20
            flags.append(f"Homoglyph attack: normalizes to contain '{brand}'")
            break

    # ── Recency ──
    reg = info.get("registration_date") or info.get("cert_issued")
    if reg:
        try:
            dt = datetime.fromisoformat(
                str(reg).replace("Z", "+00:00")
            ).replace(tzinfo=None)
            days = (datetime.now() - dt).days
            if days <= 7:
                score += 20
                flags.append(f"Registered {days} day(s) ago — very new")
            elif days <= 30:
                score += 12
                flags.append(f"Registered {days} days ago")
            elif days <= 90:
                score += 5
                flags.append(f"Registered {days} days ago")
        except Exception:
            pass

    # ── HTTP probe signals ──
    if info.get("probed"):
        if info.get("is_live"):
            if not info.get("has_ssl"):
                score += 10
                flags.append("No SSL certificate")
            title = (info.get("page_title") or "").lower()
            bad = [w for w in (
                "prize", "winner", "congratulations", "free", "claim",
                "verify", "survey", "download now", "login", "sign in",
            ) if w in title]
            if bad:
                score += 15
                flags.append(f"Suspicious page title keywords: {bad}")
        else:
            if info.get("hosting_ip"):
                flags.append("DNS resolves but no web server responding")

    score = min(score, 100)
    info["risk_score"] = score
    info["risk_flags"] = flags
    info["status"] = "flagged" if score >= 50 else "reviewed"
    return info


# ──────────────────────────────────────────────────────────────────────
# DomainMonitor class
# ──────────────────────────────────────────────────────────────────────
class DomainMonitor:
    """Discovers and analyses suspicious domains via CT logs, RDAP, and HTTP probing."""

    _lock: Optional[asyncio.Lock] = None

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    # ── Main scan ─────────────────────────────────────────────────────
    async def scan_new_domains(self, force: bool = False) -> List[Dict]:
        """Full pipeline: crt.sh → filter → RDAP + HTTP → score."""
        global _domain_cache, _cache_ts

        if not force and _cache_ts and time.time() - _cache_ts < CACHE_TTL and _domain_cache:
            return sorted(
                _domain_cache.values(),
                key=lambda x: x.get("risk_score", 0),
                reverse=True,
            )

        async with self.lock:
            # Re-check after acquiring lock (another request may have filled cache)
            if not force and _cache_ts and time.time() - _cache_ts < CACHE_TTL and _domain_cache:
                return sorted(
                    _domain_cache.values(),
                    key=lambda x: x.get("risk_score", 0),
                    reverse=True,
                )

            logger.info("Starting CT-log scan via crt.sh …")

            # 1a) Query crt.sh — all at once (only 13 keywords now)
            tasks = [search_crt_sh(kw) for kw in CRT_KEYWORDS]
            raw = await asyncio.gather(*tasks, return_exceptions=True)

            all_domains: Dict[str, Dict] = {}
            for r in raw:
                if isinstance(r, list):
                    all_domains.update(_extract_domains(r))

            logger.info("CT logs returned %d unique candidate domains", len(all_domains))

            # 1b) Also probe generated typosquat candidates via DNS
            logger.info("Probing %d typosquat candidates via DNS …", len(TYPOSQUAT_CANDIDATES))
            typo_domains = await probe_typosquat_candidates()
            # Merge (typosquat probes take priority — they already resolved)
            for name, info in typo_domains.items():
                if name not in all_domains:
                    all_domains[name] = info
            logger.info("Total candidates after typosquat probe: %d", len(all_domains))

            # 2) Prefer recent certs (last 180 days)
            cutoff = (datetime.now() - timedelta(days=180)).isoformat()
            recent = {
                k: v for k, v in all_domains.items()
                if (v.get("cert_issued") or "") >= cutoff
            }
            if len(recent) < 3:
                recent = all_domains

            # Cap to avoid excessive probing
            candidates = dict(list(recent.items())[:100])
            logger.info("Enriching %d domains (RDAP + HTTP) …", len(candidates))

            # 3) Enrich in batches of 10
            enriched: List[Dict] = []
            items = list(candidates.values())
            for i in range(0, len(items), 10):
                batch = items[i : i + 10]
                results = await asyncio.gather(
                    *[self._enrich(d) for d in batch],
                    return_exceptions=True,
                )
                for r in results:
                    if isinstance(r, dict):
                        enriched.append(r)

            # 4) Score & filter (threshold 12 = at least one brand keyword)
            scored: List[Dict] = []
            for info in enriched:
                s = score_domain(info)
                if s["risk_score"] >= 12:
                    scored.append(s)

            scored.sort(key=lambda x: x["risk_score"], reverse=True)
            for i, d in enumerate(scored, 1):
                d["id"] = i

            _domain_cache = {d["domain"]: d for d in scored}
            _cache_ts = time.time()

            # Persist to disk so data survives server restarts
            from modules.disk_cache import save as _disk_save
            _disk_save("domains", scored)

            logger.info("Scan complete: %d suspicious domains found", len(scored))
            return scored

    # ── Enrich a single domain ────────────────────────────────────────
    async def _enrich(self, info: Dict) -> Dict:
        domain = info["domain"]
        rdap_task = rdap_lookup(domain)
        probe_task = probe_http(domain)
        rdap_data, probe_data = await asyncio.gather(
            rdap_task, probe_task, return_exceptions=True
        )

        if isinstance(rdap_data, dict):
            info["registrar"] = rdap_data.get("registrar", "Unknown")
            info["registration_date"] = rdap_data.get("creation_date")
        else:
            info["registrar"] = "Unknown"
            info["registration_date"] = None

        if isinstance(probe_data, dict):
            for k in ("is_live", "has_ssl", "page_title", "hosting_ip",
                       "status_code", "final_url"):
                info[k] = probe_data.get(k)
            info["probed"] = True
        else:
            info.update(is_live=False, has_ssl=False, page_title="", probed=False)

        info["content_analysis"] = self._analysis_text(info)
        info["hosting_provider"] = self._guess_host(info.get("hosting_ip"))
        return info

    # ── Helpers ───────────────────────────────────────────────────────
    @staticmethod
    def _analysis_text(info: Dict) -> str:
        parts = []
        d = info["domain"]
        if info.get("is_live"):
            parts.append(f"Domain '{d}' is live and serving content.")
            if info.get("page_title"):
                parts.append(f'Page title: "{info["page_title"]}".')
            parts.append(
                "SSL: Yes." if info.get("has_ssl") else "No SSL — connection is insecure."
            )
        else:
            parts.append(f"Domain '{d}' is not currently serving web content.")
            if info.get("hosting_ip"):
                parts.append(
                    f"DNS resolves to {info['hosting_ip']} but no web server detected."
                )
            else:
                parts.append("Does not resolve in DNS.")
        if info.get("registration_date"):
            parts.append(f"Registered: {info['registration_date']}.")
        if info.get("registrar") and info["registrar"] != "Unknown":
            parts.append(f"Registrar: {info['registrar']}.")
        return " ".join(parts)

    @staticmethod
    def _guess_host(ip: Optional[str]) -> str:
        if not ip:
            return "Unknown"
        try:
            h = socket.getfqdn(ip)
            for name, label in [
                ("amazon", "AWS"), ("google", "Google Cloud"),
                ("cloudflare", "Cloudflare"), ("digitalocean", "DigitalOcean"),
                ("hostinger", "Hostinger"), ("ovh", "OVH"),
                ("hetzner", "Hetzner"), ("linode", "Linode"),
                ("azure", "Microsoft Azure"), ("github", "GitHub Pages"),
            ]:
                if name in h.lower():
                    return label
            return h if h != ip else ip
        except Exception:
            return ip

    # ── Public API ────────────────────────────────────────────────────
    def get_all_flagged(self, status: Optional[str] = None) -> List[Dict]:
        """Return cached flagged domains. Lazy-loads from disk on first call."""
        global _domain_cache, _cache_ts
        if not _domain_cache:
            from modules.disk_cache import load as _disk_load
            saved = _disk_load("domains")
            if saved and isinstance(saved, list) and len(saved) > 0:
                _domain_cache = {d["domain"]: d for d in saved}
                _cache_ts = time.time()
        domains = sorted(
            _domain_cache.values(),
            key=lambda x: x.get("risk_score", 0),
            reverse=True,
        )
        if status:
            domains = [d for d in domains if d.get("status") == status]
        for i, d in enumerate(domains, 1):
            d["id"] = i
        return domains

    def get_summary_stats(self) -> Dict:
        global _domain_cache, _cache_ts
        if not _domain_cache:
            from modules.disk_cache import load as _disk_load
            saved = _disk_load("domains")
            if saved and isinstance(saved, list) and len(saved) > 0:
                _domain_cache = {d["domain"]: d for d in saved}
                _cache_ts = time.time()
        ds = list(_domain_cache.values())
        if not ds:
            return {
                "total_flagged": 0, "high_risk": 0, "medium_risk": 0,
                "low_risk": 0, "typosquats": 0, "takedowns_initiated": 0,
                "new_today": 0, "new_this_week": 0, "avg_risk_score": 0,
            }
        return {
            "total_flagged": len(ds),
            "high_risk": sum(1 for d in ds if d.get("risk_score", 0) >= 80),
            "medium_risk": sum(1 for d in ds if 50 <= d.get("risk_score", 0) < 80),
            "low_risk": sum(1 for d in ds if d.get("risk_score", 0) < 50),
            "typosquats": sum(1 for d in ds if d.get("is_typosquat")),
            "takedowns_initiated": sum(
                1 for d in ds if d.get("status") in ("takedown_sent", "taken_down")
            ),
            "new_today": sum(1 for d in ds if _within_days(d, 1)),
            "new_this_week": sum(1 for d in ds if _within_days(d, 7)),
            "avg_risk_score": round(
                sum(d.get("risk_score", 0) for d in ds) / len(ds), 1
            ),
        }

    async def analyze_domain_full(self, domain: str) -> Dict:
        """Deep analysis of a single user-supplied domain."""
        info = {"domain": domain.lower().strip()}
        enriched = await self._enrich(info)
        return score_domain(enriched)

    def generate_report(self, domain_id: int) -> Dict:
        """Generate investigation report for a cached domain by ID."""
        ds = self.get_all_flagged()
        domain = next((d for d in ds if d.get("id") == domain_id), None)
        if not domain:
            return {"error": "Domain not found"}
        return {
            "domain_id": domain_id,
            "domain": domain["domain"],
            "risk_score": domain.get("risk_score", 0),
            "investigation_report": {
                "summary": domain.get("content_analysis", "No analysis available."),
                "risk_flags": domain.get("risk_flags", []),
                "registration_info": {
                    "registrar": domain.get("registrar", "Unknown"),
                    "registration_date": domain.get("registration_date"),
                    "hosting_provider": domain.get("hosting_provider", "Unknown"),
                    "has_ssl": domain.get("has_ssl", False),
                    "hosting_ip": domain.get("hosting_ip"),
                },
                "recommendation": (
                    "Immediate takedown recommended"
                    if domain.get("risk_score", 0) >= 80
                    else "Monitor closely"
                    if domain.get("risk_score", 0) >= 60
                    else "Low priority — continue monitoring"
                ),
            },
            "generated_at": datetime.now().isoformat(),
        }


# ──────────────────────────────────────────────────────────────────────
# Background scan helpers
# ──────────────────────────────────────────────────────────────────────
_monitor_instance: Optional["DomainMonitor"] = None


def _get_monitor() -> "DomainMonitor":
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = DomainMonitor()
    return _monitor_instance


def get_scan_status() -> Dict:
    """Return scan metadata without triggering any work."""
    return {
        "has_data": bool(_domain_cache),
        "scanning": _scan_in_progress,
        "scanned_at": datetime.fromtimestamp(_cache_ts).isoformat() if _cache_ts else None,
        "domain_count": len(_domain_cache),
        "last_scan_seconds": _last_scan_duration,
    }


async def background_scan():
    """Run a full domain scan in the background, safe to call concurrently."""
    global _scan_in_progress, _last_scan_duration
    if _scan_in_progress:
        logger.info("Domain background scan skipped — already in progress")
        return
    lock = _get_lock()
    async with lock:
        try:
            _scan_in_progress = True
            t0 = time.time()
            monitor = _get_monitor()
            await monitor.scan_new_domains(force=True)
            _last_scan_duration = round(time.time() - t0, 1)
            logger.info("Domain background scan finished in %.1fs — %d domains",
                        _last_scan_duration, len(_domain_cache))
        except Exception as e:
            logger.error("Domain background scan failed: %s", e)
        finally:
            _scan_in_progress = False


async def _periodic_refresh_loop():
    """Infinite loop: scan on startup then every AUTO_REFRESH_INTERVAL seconds."""
    global _domain_cache, _cache_ts
    await asyncio.sleep(3)  # let server finish starting

    # Load last saved scan from disk so the page is never blank
    if not _domain_cache:
        from modules.disk_cache import load as _disk_load
        saved = _disk_load("domains")
        if saved and isinstance(saved, list) and len(saved) > 0:
            _domain_cache = {d["domain"]: d for d in saved}
            _cache_ts = time.time()
            logger.info("Loaded domain data from disk (%d domains)", len(saved))

    logger.info("Periodic domain refresh enabled (every %ds)", AUTO_REFRESH_INTERVAL)
    await background_scan()
    while True:
        await asyncio.sleep(AUTO_REFRESH_INTERVAL)
        logger.info("Periodic domain auto-refresh triggered")
        await background_scan()


def start_periodic_refresh():
    """Call once from app startup to kick off the background loop."""
    global _periodic_task
    if _periodic_task is None or _periodic_task.done():
        loop = asyncio.get_event_loop()
        _periodic_task = loop.create_task(_periodic_refresh_loop())
        logger.info("Scheduled periodic domain refresh task")


# ──────────────────────────────────────────────────────────────────────
# Utility
# ──────────────────────────────────────────────────────────────────────
def _within_days(info: Dict, days: int) -> bool:
    reg = info.get("registration_date") or info.get("cert_issued")
    if not reg:
        return False
    try:
        dt = datetime.fromisoformat(
            str(reg).replace("Z", "+00:00")
        ).replace(tzinfo=None)
        return (datetime.now() - dt).days <= days
    except Exception:
        return False
