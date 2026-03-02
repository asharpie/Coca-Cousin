"""
Module 4: Real-Time Sentiment & Crisis Monitoring

Scrapes Reddit and Google News for Coca-Cola mentions,
runs sentiment analysis, and detects fraudulent campaigns
and PR crises related to sponsorships.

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
import math
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from collections import Counter, defaultdict
from urllib.parse import quote_plus

logger = logging.getLogger(__name__)

# ── Cache ───────────────────────────────────────────────────────────────
_cache: Dict = {}
_cache_ts: Optional[datetime] = None
CACHE_TTL = timedelta(minutes=12)

# ── Background scan state ───────────────────────────────────────────────
_scan_in_progress: bool = False
_scan_lock: asyncio.Lock = asyncio.Lock()
_last_scan_duration: float = 0.0
_periodic_task: Optional[asyncio.Task] = None
AUTO_REFRESH_INTERVAL = 300  # 5 minutes

# ── HTTP headers ────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent": (
        "CocaColaCommandCenter/1.0 "
        "(Brand Protection & Consumer Safety Monitor; academic project)"
    ),
    "Accept": "text/html,application/json,application/xml;q=0.9",
    "Accept-Language": "en-US,en;q=0.9",
}

# ── Reddit search queries (expanded for comprehensive coverage) ────────
REDDIT_QUERIES = [
    # Core brand
    "coca-cola", "coca cola", "coca cola news", "coca cola today",
    # Fraud / scams
    "coca cola scam", "coca cola giveaway", "coca cola free",
    "coca-cola fraud", "coke scam", "coke fraud", "coca cola phishing",
    "coca cola prize", "coke promotion fake", "coca cola sweepstakes",
    "coca cola counterfeit", "fake coca cola", "coca cola fake",
    # Sponsorship / events
    "coke world cup", "coca cola world cup 2026", "coca cola fifa 2026",
    "coca-cola sponsorship", "coca cola sponsor", "coca cola super bowl",
    "coca cola FIFA", "coca cola UEFA", "coca cola Olympics",
    # Controversy / legal
    "coca cola boycott", "boycott coke", "#boycottcocacola",
    "coca cola controversy", "coca cola scandal", "coca cola problem",
    "coca-cola lawsuit", "coca cola sued", "coca cola legal",
    "coca cola recall", "coca cola contaminated", "coca cola safety",
    # Employee / workplace / threat
    "coca cola threat", "coca cola hate", "coca cola angry",
    "coca cola employees", "coca cola worker", "coca cola layoff",
    "coca cola fired", "coca cola workplace", "coca cola culture",
    "coca cola revenge", "coca cola retaliation",
    # Health / environment
    "coca cola health", "coca cola sugar", "coca cola ingredients",
    "coca cola environment", "coca cola plastic", "coca cola pollution",
    # Business / competitor
    "coca cola stock", "KO stock earnings", "coca cola marketing",
    "pepsi vs coke", "coca cola competitor", "coca cola market share",
    "coca cola ad commercial",
]

# ── Google News search queries (expanded) ──────────────────────────────
NEWS_QUERIES = [
    "Coca-Cola World Cup 2026",
    "Coca-Cola scandal OR controversy OR crisis",
    "Coca-Cola fraud OR scam OR fake",
    "Coca-Cola sponsorship",
    "Coca-Cola boycott",
    "Coca-Cola FIFA",
    "Coca-Cola consumer protection",
    "Coca-Cola brand OR marketing",
    "fake Coca-Cola promotion OR giveaway",
    "Coca-Cola recall OR contaminated OR safety",
    "Coca-Cola lawsuit OR legal OR sued",
    "Coca-Cola layoff OR employees OR workplace",
    "Coca-Cola stock OR earnings",
    "Coca-Cola environment OR plastic OR sustainability",
    "Coca-Cola health OR sugar OR ingredients",
    "Coca-Cola Pepsi competitor",
    "Coca-Cola social media viral",
    "Coca-Cola advertising campaign",
    "Coca-Cola discrimination OR racist",
    "Coca-Cola supply chain OR distribution",
    "Coca-Cola water crisis OR pollution",
    "Coke Super Bowl commercial",
    "Coca-Cola Olympics sponsor",
    "Coca-Cola CEO OR executive",
    "Coca-Cola phishing OR identity theft",
]


# ═══════════════════════════════════════════════════════════════════════
#  SENTIMENT  ANALYSIS  (keyword-scored, VADER-inspired)
# ═══════════════════════════════════════════════════════════════════════

POSITIVE_WORDS: Dict[str, float] = {
    "love": 1.5, "great": 1.2, "amazing": 1.5, "awesome": 1.5,
    "excellent": 1.5, "fantastic": 1.5, "wonderful": 1.3, "best": 1.5,
    "cool": 1.0, "good": 1.0, "happy": 1.2, "enjoy": 1.0, "perfect": 1.5,
    "incredible": 1.5, "beautiful": 1.2, "brilliant": 1.3,
    "outstanding": 1.5, "impressive": 1.3, "exciting": 1.2,
    "fun": 1.0, "delicious": 1.2, "favorite": 1.3, "recommend": 1.0,
    "thank": 0.8, "thanks": 0.8, "appreciate": 1.0, "support": 0.8,
    "epic": 1.3, "refreshing": 1.0, "classic": 0.8, "iconic": 1.0,
    "goosebumps": 1.3, "obsessed": 1.2, "legendary": 1.3,
    "celebration": 1.0, "proud": 1.2, "generous": 1.0,
    "innovative": 1.0, "inclusive": 1.0, "accessible": 0.8,
    "community": 0.8, "partnership": 0.8, "win": 0.6, "winning": 0.6,
    "sustainable": 1.0, "clean": 0.6, "safe": 0.6,
    "nostalgia": 1.0, "childhood": 0.8, "tradition": 0.8,
    "tasty": 1.0, "crisp": 0.8, "satisfying": 1.0,
    "excited": 1.2, "thrilled": 1.3, "blessed": 1.0,
    "cheers": 1.0, "bravo": 1.2, "kudos": 1.2,
}

NEGATIVE_WORDS: Dict[str, float] = {
    "hate": -1.5, "terrible": -1.5, "awful": -1.5, "worst": -1.5,
    "bad": -1.0, "horrible": -1.5, "disgusting": -1.5,
    "disappointed": -1.2, "disappointing": -1.2,
    "angry": -1.3, "furious": -1.5, "outrage": -1.5, "outraged": -1.5,
    "boycott": -1.5, "scandal": -1.5, "controversy": -1.2,
    "controversial": -1.2, "ripoff": -1.5, "overpriced": -1.2,
    "expensive": -0.8, "garbage": -1.5, "trash": -1.5, "sucks": -1.3,
    "stupid": -1.0, "pathetic": -1.5, "tone-deaf": -1.5,
    "insensitive": -1.3, "exploit": -1.5, "exploitative": -1.5,
    "problematic": -1.0, "unethical": -1.5, "immoral": -1.5,
    "greed": -1.3, "greedy": -1.3, "corrupt": -1.5, "corruption": -1.5,
    "scam": -2.0, "fraud": -2.0, "fake": -1.5, "counterfeit": -2.0,
    "misleading": -1.5, "deceptive": -1.5, "phishing": -2.0,
    "spam": -1.0, "suspicious": -1.0, "warning": -1.0, "beware": -1.3,
    "stolen": -1.5, "illegal": -1.5, "unauthorized": -1.3,
    "crisis": -1.5, "lawsuit": -1.5, "sued": -1.5, "recall": -1.5,
    "contaminated": -2.0, "poison": -2.0, "toxic": -1.5,
    "danger": -1.5, "dangerous": -1.5, "death": -2.0,
    "injury": -1.5, "hospitalized": -2.0,
    "slave": -2.0, "abuse": -2.0, "violence": -1.5,
    "pollution": -1.3, "environmental": -0.5,
}

INTENSIFIERS: Dict[str, float] = {
    "very": 1.3, "really": 1.3, "extremely": 1.5, "absolutely": 1.5,
    "totally": 1.3, "completely": 1.3, "utterly": 1.5, "so": 1.2,
    "super": 1.3, "incredibly": 1.5, "insanely": 1.5, "highly": 1.3,
    "seriously": 1.3, "genuinely": 1.2, "truly": 1.3,
}

NEGATORS = {
    "not", "no", "never", "don't", "doesn't", "didn't", "won't",
    "wouldn't", "can't", "cannot", "isn't", "aren't", "wasn't",
    "weren't", "barely", "hardly", "neither", "nor",
}


def _analyze_sentiment(text: str) -> Tuple[str, float]:
    """Keyword-scored sentiment.  Returns (label, confidence)."""
    if not text:
        return "neutral", 0.50

    words = re.findall(r"[a-z'-]+", text.lower())
    score = 0.0
    word_count = len(words)
    negate_next = False
    intensify_next = 1.0

    for word in words:
        if word in NEGATORS:
            negate_next = True
            continue
        if word in INTENSIFIERS:
            intensify_next = INTENSIFIERS[word]
            continue

        word_score = POSITIVE_WORDS.get(word, 0.0) or NEGATIVE_WORDS.get(word, 0.0)
        if word_score != 0:
            if negate_next:
                word_score *= -0.75
            word_score *= intensify_next
            score += word_score

        negate_next = False
        intensify_next = 1.0

    if word_count > 0:
        normalized = score / math.sqrt(word_count)
    else:
        normalized = 0.0

    if normalized > 0.25:
        label = "positive"
        confidence = min(0.99, 0.55 + abs(normalized) * 0.12)
    elif normalized < -0.25:
        label = "negative"
        confidence = min(0.99, 0.55 + abs(normalized) * 0.12)
    else:
        label = "neutral"
        confidence = 0.45 + (1.0 - min(abs(normalized) * 4, 1.0)) * 0.30
    return label, round(confidence, 2)


# ═══════════════════════════════════════════════════════════════════════
#  FRAUD  CAMPAIGN  DETECTION
# ═══════════════════════════════════════════════════════════════════════

FRAUD_PATTERNS_SRC = [
    # Fake giveaways / raffles
    r"(?:win|won|winner|winning)\s+(?:a\s+)?(?:free|million|cash|prize|gift|iphone|vacation|trip)",
    r"(?:free|complimentary)\s+(?:coca.?cola|coke|gift|prize|iphone|trip|vacation|cash|supply)",
    r"(?:claim|redeem|collect)\s+(?:your|the|a)\s+(?:prize|reward|gift|free|money|winnings)",
    r"(?:giveaway|raffle|sweepstake|lottery|drawing).*(?:coca.?cola|coke)",
    r"(?:coca.?cola|coke).*(?:giveaway|raffle|sweepstake|lottery|drawing)",
    r"congratulations.*(?:selected|chosen|won|winner)",
    # Phishing / social engineering
    r"(?:click|tap|visit)\s+(?:here|this|the\s+link|below)\s+to\s+(?:claim|redeem|enter|verify|register)",
    r"(?:dm|message|whatsapp|telegram)\s+(?:me|us|now|to\s+claim|for\s+details)",
    r"(?:send|pay|transfer|wire)\s+(?:money|\$|bitcoin|crypto|btc|eth|usdt)",
    r"verify\s+your\s+(?:account|identity|details|information|email|phone)",
    # Impersonation
    r"official\s+(?:coca.?cola|coke)\s+(?:promo|promotion|campaign|event|page|account)",
    r"(?:coca.?cola|coke)\s+(?:official|authorized)\s+(?:partner|dealer|representative|agent)",
    r"on\s+behalf\s+of\s+(?:coca.?cola|coke|the\s+coca.?cola\s+company)",
    # Urgency tactics
    r"(?:limited\s+time|act\s+now|hurry|last\s+chance|expires?\s+(?:today|soon|tomorrow))",
    r"only\s+\d+\s+(?:left|remaining|available|spots|slots|places)",
    r"(?:don't|do\s+not)\s+miss\s+(?:this|out|your\s+chance)",
]
FRAUD_REGEXES = [re.compile(p, re.IGNORECASE) for p in FRAUD_PATTERNS_SRC]


def _detect_fraud_signals(text: str) -> List[str]:
    """Return list of matched fraud-pattern snippets."""
    signals = []
    for regex in FRAUD_REGEXES:
        m = regex.search(text)
        if m:
            signals.append(m.group(0).strip())
    return signals


# ═══════════════════════════════════════════════════════════════════════
#  PHYSICAL  SECURITY  THREAT  DETECTION
# ═══════════════════════════════════════════════════════════════════════
#
#  Flags posts that contain language indicating potential physical
#  security risks — threats of violence against Coca-Cola offices,
#  employees, events, or facilities.  Each matched post receives a
#  threat_level (critical / high / elevated) and a list of matched
#  indicator categories.
#

# ── Indicator patterns (regex) grouped by category ──────────────────
THREAT_INDICATOR_PATTERNS: Dict[str, List[str]] = {
    "direct_violence_threat": [
        # Explicit threats of physical violence
        r"(?:i(?:'?m| am| will)?\s+(?:going|gonna|gon)\s+(?:to\s+)?(?:kill|shoot|bomb|blow\s+up|stab|attack|hurt|destroy|burn\s+down))",
        r"(?:shoot|bomb|blow\s+up|burn\s+down|attack|stab)\s+(?:the\s+)?(?:coca.?cola|coke|their|your|that|every)\s*(?:office|hq|headquarters|building|plant|factory|warehouse|employees?|workers?|people|staff|place|facility|event|stadium|fan.?zone)",
        r"(?:someone|somebody|they|people|we)\s+(?:should|need\s+to|ought\s+to|must)\s+(?:shoot|bomb|blow\s+up|burn|attack|kill|hurt|destroy)",
        r"(?:put\s+a\s+bullet|pull\s+the\s+trigger|open\s+fire|go\s+postal|make\s+them\s+pay\s+(?:with|in)\s+blood)",
        r"(?:they|you|coca.?cola|coke)\s+(?:deserve|need)\s+(?:to\s+)?(?:die|be\s+killed|be\s+shot|be\s+destroyed)",
    ],
    "weapon_mention": [
        # References to weapons in a threatening context
        r"(?:bring|got|have|carry|bought|own|loaded)\s+(?:a\s+|my\s+|the\s+)?(?:gun|rifle|ar-?15|ak-?47|pistol|shotgun|firearm|weapon|knife|machete|explosive|bomb|pipe\s+bomb|molotov)",
        r"(?:gun|rifle|ar-?15|ak-?47|pistol|shotgun|firearm|weapon|knife|explosive|bomb)\s+(?:to|at|for|ready|loaded)",
        r"(?:armed|strapped|locked\s+and\s+loaded|going\s+in\s+(?:hot|armed|strapped))",
    ],
    "target_mention": [
        # Naming specific Coca-Cola targets
        r"(?:coca.?cola|coke)\s+(?:office|hq|headquarters|building|plant|factory|warehouse|campus|facility|tower|center|centre)",
        r"(?:atlanta|one\s+coca.?cola\s+plaza|north\s+avenue)",
        r"(?:coca.?cola|coke)\s+(?:ceo|cfo|executive|president|director|manager|boss|leadership|board|vp)",
        r"(?:coca.?cola|coke)\s+(?:employees?|workers?|staff|people\s+(?:who|that)\s+work)",
    ],
    "ideation_planning": [
        # Planning / ideation language
        r"(?:planning|going)\s+to\s+(?:the\s+)?(?:coca.?cola|coke).{0,30}(?:shoot|bomb|attack|destroy|hurt|kill)",
        r"(?:watch|see)\s+(?:what|when)\s+(?:i|we)\s+(?:do|bring|show\s+up)",
        r"(?:nobody|no\s+one)\s+(?:will|can)\s+stop\s+(?:me|us)",
        r"(?:they(?:'ll|\s+will)\s+(?:regret|be\s+sorry|see|pay|remember))",
        r"(?:final\s+(?:act|warning|message|stand)|nothing\s+(?:left\s+)?to\s+lose|end\s+(?:it|this|them)\s+(?:all|once\s+and\s+for\s+all))",
        r"(?:this\s+(?:is\s+)?(?:a\s+)?warning|mark\s+my\s+words|you(?:'ve|\s+have)\s+been\s+warned)",
    ],
    "mass_casualty_reference": [
        # References to mass violence events
        r"(?:columbine|sandy\s+hook|parkland|uvalde|pulse|vegas|mass\s+shooting|school\s+shooting|workplace\s+shooting|workplace\s+violence|go(?:ing)?\s+postal|shoot(?:ing)?\s+(?:up|spree))",
        r"(?:next\s+(?:shooter|shooting|attack|bomber|bombing|incident|tragedy|victim))",
    ],
    "self_harm_intent": [
        # Suicidal ideation combined with harm to others
        r"(?:take\s+(?:them|everyone|people)\s+(?:with|down\s+with)\s+me)",
        r"(?:(?:if\s+)?i(?:'m| am)\s+going\s+(?:down|out)\s*[,.]?\s*(?:i(?:'m| am)?\s+(?:taking|bringing)|they(?:'re|\s+are)?\s+coming))",
        r"(?:suicide\s+(?:bomb|attack|mission|vest|note))",
    ],
}

# Pre-compile
_THREAT_REGEXES: Dict[str, List[re.Pattern]] = {
    cat: [re.compile(p, re.IGNORECASE) for p in pats]
    for cat, pats in THREAT_INDICATOR_PATTERNS.items()
}

# Additional standalone keyword signals (lower weight)
_THREAT_KEYWORDS = {
    "kill", "murder", "shoot", "bomb", "stab", "destroy",
    "explode", "arson", "massacre", "slaughter", "assassinate",
    "bloodbath", "execute", "elimination", "annihilate", "rampage",
}

# Brand-context keywords — post must mention Coca-Cola context
_BRAND_CONTEXT_RE = re.compile(
    r"coca.?cola|\bcoke\b|\bko\b|atlanta\s+(?:hq|office|headquarters)"
    r"|coca.?cola\s+company|the\s+company|\bTCCC\b",
    re.I,
)


def _detect_security_threats(text: str) -> Dict:
    """Analyze text for physical security threat indicators.

    Returns dict with:
        is_threat: bool
        threat_level: str  (critical / high / elevated / none)
        matched_categories: list of matched indicator category names
        matched_snippets: list of matched text fragments
        threat_score: int  (0-100)
    """
    if not text or len(text) < 10:
        return {"is_threat": False, "threat_level": "none",
                "matched_categories": [], "matched_snippets": [], "threat_score": 0}

    text_lower = text.lower()
    categories_hit: List[str] = []
    snippets: List[str] = []
    score = 0

    # ── Regex-pattern matching ──────────────────────────────────────
    CATEGORY_WEIGHTS = {
        "direct_violence_threat": 40,
        "weapon_mention": 25,
        "target_mention": 15,
        "ideation_planning": 25,
        "mass_casualty_reference": 30,
        "self_harm_intent": 35,
    }

    for category, regexes in _THREAT_REGEXES.items():
        for regex in regexes:
            m = regex.search(text)
            if m:
                if category not in categories_hit:
                    categories_hit.append(category)
                    score += CATEGORY_WEIGHTS.get(category, 10)
                snippets.append(m.group(0).strip())
                break  # one match per category is enough

    # ── Keyword boosting ────────────────────────────────────────────
    words = set(re.findall(r"[a-z]+", text_lower))
    kw_hits = words & _THREAT_KEYWORDS
    if kw_hits:
        score += min(len(kw_hits) * 5, 20)

    # ── Require genuine threat signal ──────────────────────────────
    # target_mention alone is NOT a threat — benign news articles about
    # Coca-Cola executives would otherwise be flagged.  Require at least
    # one truly *threatening* category before we consider it.
    THREAT_SIGNAL_CATEGORIES = {
        "direct_violence_threat", "weapon_mention",
        "ideation_planning", "mass_casualty_reference", "self_harm_intent",
    }
    has_threat_signal = bool(set(categories_hit) & THREAT_SIGNAL_CATEGORIES)

    if not has_threat_signal:
        # Only contextual categories hit (e.g. target_mention); not a real threat
        score = 0
        categories_hit.clear()
        snippets.clear()

    # ── Brand-context multiplier ────────────────────────────────────
    has_brand = bool(_BRAND_CONTEXT_RE.search(text))
    if has_brand and score > 0:
        score = int(score * 1.25)
    elif not has_brand:
        # Without brand context, only flag if very high signal
        score = int(score * 0.6)

    score = min(score, 100)

    # ── Determine level ─────────────────────────────────────────────
    if score >= 60:
        level = "critical"
    elif score >= 35:
        level = "high"
    elif score >= 15:
        level = "elevated"
    else:
        level = "none"

    is_threat = level in ("critical", "high", "elevated")

    return {
        "is_threat": is_threat,
        "threat_level": level,
        "matched_categories": categories_hit,
        "matched_snippets": snippets[:5],
        "threat_score": score,
    }


# ═══════════════════════════════════════════════════════════════════════
#  CRISIS  DETECTION
# ═══════════════════════════════════════════════════════════════════════

CRISIS_KEYWORD_GROUPS = {
    "health_safety": [
        "contaminated", "recall", "illness", "poison", "toxic",
        "death", "hospitalized", "fda", "health warning", "unsafe",
    ],
    "labor_ethics": [
        "slave labor", "child labor", "exploitation", "sweatshop",
        "human rights", "working conditions", "forced labor",
    ],
    "environmental": [
        "pollution", "plastic waste", "environmental damage",
        "greenwashing", "deforestation", "water crisis", "microplastic",
    ],
    "legal": [
        "lawsuit", "sued", "class action", "fine", "penalty",
        "settlement", "investigation", "federal probe", "indictment",
    ],
    "boycott": [
        "boycott", "#boycottcocacola", "#boycottcoke",
        "cancel coca", "cancelled", "canceled",
    ],
    "sponsorship_controversy": [
        "sponsor scandal", "fifa scandal", "corrupt", "bribe",
        "kickback", "sportswashing", "blood money",
    ],
    "fraud_impersonation": [
        "fake promotion", "scam", "phishing", "impersonation",
        "fake giveaway", "consumer fraud", "identity theft",
    ],
    "discrimination": [
        "racist", "racism", "discrimination", "sexist", "sexism",
        "offensive", "insensitive", "hate speech",
    ],
}


def _detect_crisis_topics(text: str) -> List[str]:
    text_lower = text.lower()
    matched = []
    for category, keywords in CRISIS_KEYWORD_GROUPS.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                matched.append(category)
                break
    return matched


# ═══════════════════════════════════════════════════════════════════════
#  TOPIC  EXTRACTION
# ═══════════════════════════════════════════════════════════════════════

_TOPIC_MAP = {
    "world cup": "World Cup", "fifa": "FIFA", "sponsorship": "Sponsorship",
    "giveaway": "Giveaway", "contest": "Contest", "scam": "Scam",
    "counterfeit": "Counterfeit", "boycott": "Boycott", "halftime": "Halftime",
    "commercial": "Commercial", "campaign": "Campaign", "stadium": "Stadium",
    "fan zone": "Fan Zone", "sustainability": "Sustainability",
    "recycling": "Recycling", "pricing": "Pricing", "health": "Health",
    "fraud": "Fraud", "crisis": "Crisis", "lawsuit": "Legal",
    "recall": "Recall", "promotion": "Promotion", "super bowl": "Super Bowl",
    "marketing": "Marketing", "advertisement": "Advertising",
    "environment": "Environment", "plastic": "Plastic",
}


def _extract_topics(text: str) -> List[str]:
    hashtags = re.findall(r"#\w+", text)
    topics: List[str] = []
    text_lower = text.lower()
    for kw, label in _TOPIC_MAP.items():
        if kw in text_lower and label not in topics:
            topics.append(label)
    return hashtags[:5] + topics[:4]


# ═══════════════════════════════════════════════════════════════════════
#  SCRAPERS
# ═══════════════════════════════════════════════════════════════════════

_COCA_RE = re.compile(
    r"coca.?cola|coke(?!s?\s+(?:oven|coal))|sprite|fanta|minute.maid",
    re.I,
)


async def _scrape_reddit(client: httpx.AsyncClient) -> List[Dict]:
    """Search Reddit JSON API for Coca-Cola posts."""
    all_posts: List[Dict] = []
    seen_ids: set = set()

    for query in REDDIT_QUERIES:
        try:
            resp = await client.get(
                "https://www.reddit.com/search.json",
                params={"q": query, "sort": "new", "limit": 50, "t": "year"},
                timeout=15,
            )
            if resp.status_code == 429:
                logger.warning("Reddit rate-limited — pausing 5 s")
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
                if not _COCA_RE.search(full_text):
                    continue

                sentiment, confidence = _analyze_sentiment(full_text)
                fraud_signals = _detect_fraud_signals(full_text)
                crisis_topics = _detect_crisis_topics(full_text)
                topics = _extract_topics(full_text)
                threat_info = _detect_security_threats(full_text)

                created_utc = post.get("created_utc", 0)
                try:
                    created_at = datetime.utcfromtimestamp(created_utc).isoformat()
                except Exception:
                    created_at = datetime.now().isoformat()

                all_posts.append({
                    "id": pid,
                    "text": title,
                    "body": selftext[:300] if selftext else "",
                    "platform": "Reddit",
                    "author": f"u/{post.get('author', '[deleted]')}",
                    "subreddit": f"r/{post.get('subreddit', '?')}",
                    "url": f"https://reddit.com{post.get('permalink', '')}",
                    "engagement": (post.get("score", 0) or 0)
                                + (post.get("num_comments", 0) or 0),
                    "upvotes": post.get("score", 0) or 0,
                    "comments": post.get("num_comments", 0) or 0,
                    "sentiment": sentiment,
                    "confidence": confidence,
                    "fraud_signals": fraud_signals,
                    "is_fraud_risk": len(fraud_signals) > 0,
                    "crisis_topics": crisis_topics,
                    "topics": topics,
                    "created_at": created_at,
                    "source": "reddit",
                    "match_context": f"r/{post.get('subreddit', '?')}",
                    "security_threat": threat_info,
                })

            # Reddit rate-limit: ~30 req/min
            await asyncio.sleep(1.5)

        except Exception as e:
            logger.warning(f"Reddit scrape error for '{query}': {e}")
            continue

    logger.info(f"Reddit: scraped {len(all_posts)} posts")
    return all_posts


async def _scrape_google_news(client: httpx.AsyncClient) -> List[Dict]:
    """Fetch Google News RSS feeds for Coca-Cola articles."""
    all_articles: List[Dict] = []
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

            for item in items[:25]:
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
                if not _COCA_RE.search(full_text):
                    continue

                sentiment, confidence = _analyze_sentiment(full_text)
                fraud_signals = _detect_fraud_signals(full_text)
                crisis_topics = _detect_crisis_topics(full_text)
                topics = _extract_topics(full_text)
                threat_info = _detect_security_threats(full_text)

                try:
                    created_at = datetime.strptime(
                        pub_date_str, "%a, %d %b %Y %H:%M:%S %Z"
                    ).isoformat()
                except Exception:
                    created_at = datetime.now().isoformat()

                aid = hashlib.md5(title.encode()).hexdigest()[:12]

                all_articles.append({
                    "id": aid,
                    "text": title,
                    "body": desc,
                    "platform": "News",
                    "author": source,
                    "subreddit": None,
                    "url": link,
                    "engagement": 0,
                    "upvotes": 0,
                    "comments": 0,
                    "sentiment": sentiment,
                    "confidence": confidence,
                    "fraud_signals": fraud_signals,
                    "is_fraud_risk": len(fraud_signals) > 0,
                    "crisis_topics": crisis_topics,
                    "topics": topics,
                    "created_at": created_at,
                    "source": "google_news",
                    "match_context": "Google News",
                    "security_threat": threat_info,
                })

            await asyncio.sleep(0.5)

        except Exception as e:
            logger.warning(f"Google News scrape error for '{query}': {e}")
            continue

    logger.info(f"Google News: scraped {len(all_articles)} articles")
    return all_articles


# ═══════════════════════════════════════════════════════════════════════
#  TIMESERIES  BUILDER
# ═══════════════════════════════════════════════════════════════════════

def _build_timeseries(posts: List[Dict], hours: int = 72) -> List[Dict]:
    """Bucket scraped posts into hourly sentiment data-points."""
    now = datetime.now()
    buckets: Dict[int, Dict] = defaultdict(
        lambda: {"positive": 0, "negative": 0, "neutral": 0, "total": 0}
    )

    for post in posts:
        try:
            raw = post.get("created_at", "")
            ts = datetime.fromisoformat(raw.replace("Z", ""))
        except Exception:
            continue
        hours_ago = (now - ts).total_seconds() / 3600
        if 0 <= hours_ago <= hours:
            b = int(hours_ago)
            buckets[b][post["sentiment"]] += 1
            buckets[b]["total"] += 1

    series = []
    for h in range(hours, -1, -1):
        ts = now - timedelta(hours=h)
        b = buckets.get(h, {"positive": 0, "negative": 0, "neutral": 0, "total": 0})
        t = b["total"] or 1
        series.append({
            "timestamp": ts.isoformat(),
            "positive_pct": round(b["positive"] / t, 3) if b["total"] else 0.0,
            "negative_pct": round(b["negative"] / t, 3) if b["total"] else 0.0,
            "neutral_pct": round(b["neutral"] / t, 3) if b["total"] else 0.0,
            "volume": b["total"],
            "trending_topics": [],
        })
    return series


# ═══════════════════════════════════════════════════════════════════════
#  MAIN  SCAN  PIPELINE
# ═══════════════════════════════════════════════════════════════════════

async def scan_social_media() -> Dict:
    """Return cached data immediately.  If cache is empty, run scan inline
    (only happens on very first call; after that background refresh keeps it fresh)."""
    global _cache, _cache_ts
    if _cache:
        return _cache
    # Try disk cache before falling through to a live scrape
    from modules.disk_cache import load as _disk_load
    saved = _disk_load("sentiment")
    if saved and isinstance(saved, dict) and saved.get("stats"):
        logger.info("Loaded sentiment data from disk cache (cold start)")
        _cache = saved
        _cache_ts = datetime.now()
        return _cache
    # First-ever call — no cached data yet; must wait
    return await _do_scan()


async def _do_scan() -> Dict:
    """Internal: full scrape + AI pipeline.  Updates the module-level cache."""
    global _cache, _cache_ts, _scan_in_progress, _last_scan_duration
    import time as _time
    _t0 = _time.monotonic()

    _scan_in_progress = True
    logger.info("Starting social-media scan ...")

    async with httpx.AsyncClient(
        headers=HEADERS, follow_redirects=True, timeout=20
    ) as client:
        reddit_posts, news_articles = await asyncio.gather(
            _scrape_reddit(client),
            _scrape_google_news(client),
        )

    all_posts = reddit_posts + news_articles
    logger.info(
        f"Scan complete: {len(reddit_posts)} Reddit, "
        f"{len(news_articles)} news articles"
    )

    # ── AI Analysis Pipeline ────────────────────────────────────────
    from modules import ai_engine

    ai_results = None
    ai_crisis_summary = {}

    if ai_engine.is_available():
        try:
            logger.info("Running AI analysis pipeline …")
            # Cap posts sent to AI to avoid rate-limit storms on large batches
            ai_posts = all_posts if len(all_posts) <= 300 else sorted(
                all_posts, key=lambda p: p.get("timestamp", ""), reverse=True
            )[:300]
            # Timeout the AI pipeline — generous to allow retries, but bounded
            ai_results = await asyncio.wait_for(
                ai_engine.analyze_posts(ai_posts),
                timeout=600,
            )

            # Merge AI classifications into each post
            for post in all_posts:
                pid = post["id"]
                cls = ai_results["classifications"].get(pid, {})
                t_sim = ai_results["threat_similarities"].get(pid, {})
                f_sim = ai_results["fraud_similarities"].get(pid, {})

                # Build ai_analysis block on each post
                post["ai_analysis"] = {
                    "sentiment": cls.get("sentiment", post["sentiment"]),
                    "sentiment_confidence": cls.get("sentiment_confidence", post["confidence"]),
                    "sentiment_reasoning": cls.get("sentiment_reasoning", ""),
                    "threat_level": cls.get("threat_level", "none"),
                    "threat_reasoning": cls.get("threat_reasoning", ""),
                    "fraud_risk": cls.get("fraud_risk", "none"),
                    "fraud_reasoning": cls.get("fraud_reasoning", ""),
                    "crisis_categories": cls.get("crisis_categories", []),
                    "urgency": cls.get("urgency", "low"),
                    "threat_similarity": t_sim.get("max_similarity", 0),
                    "threat_similar_category": t_sim.get("matched_category"),
                    "fraud_similarity": f_sim.get("max_similarity", 0),
                    "fraud_similar_category": f_sim.get("matched_category"),
                    "ai_powered": True,
                }

                # Override primary sentiment with AI result
                if cls.get("sentiment"):
                    post["sentiment"] = cls["sentiment"]
                    post["confidence"] = cls.get("sentiment_confidence", post["confidence"])

                # AI-detected fraud that keywords missed
                if cls.get("fraud_risk") in ("medium", "high"):
                    post["is_fraud_risk"] = True
                    if not post["fraud_signals"]:
                        post["fraud_signals"] = [
                            f"AI detected: {cls.get('fraud_reasoning', 'suspicious content')}"
                        ]

                # AI-detected threats that keywords missed
                if cls.get("threat_level") in ("elevated", "high", "critical"):
                    if not post.get("security_threat", {}).get("is_threat"):
                        post["security_threat"] = {
                            "is_threat": True,
                            "threat_level": cls["threat_level"],
                            "matched_categories": [f"ai_{cls['threat_level']}"],
                            "matched_snippets": [],
                            "threat_score": {"elevated": 20, "high": 50, "critical": 80}.get(
                                cls["threat_level"], 20
                            ),
                        }
                    post["security_threat"]["ai_reasoning"] = cls.get("threat_reasoning", "")

                # Boost via vector similarity
                if t_sim.get("is_similar"):
                    st = post.setdefault("security_threat", {
                        "is_threat": False, "threat_level": "none",
                        "matched_categories": [], "matched_snippets": [], "threat_score": 0,
                    })
                    if not st["is_threat"]:
                        st["is_threat"] = True
                        st["threat_level"] = "elevated"
                        st["threat_score"] = max(st["threat_score"], 25)
                    st["vector_similarity"] = t_sim["max_similarity"]
                    st["similar_category"] = t_sim["matched_category"]

                if f_sim.get("is_similar") and not post["is_fraud_risk"]:
                    post["is_fraud_risk"] = True
                    post["fraud_signals"].append(
                        f"Vector match ({f_sim['matched_category']}): "
                        f"similarity {f_sim['max_similarity']:.0%}"
                    )

            logger.info(
                f"AI analysis complete — "
                f"{ai_results['posts_analyzed']} posts analysed"
            )
        except (Exception, asyncio.TimeoutError) as e:
            logger.error(f"AI analysis failed (falling back to keywords): {e}")
            ai_results = None

    # ── Classify ────────────────────────────────────────────────────
    positive = [p for p in all_posts if p["sentiment"] == "positive"]
    negative = [p for p in all_posts if p["sentiment"] == "negative"]
    neutral  = [p for p in all_posts if p["sentiment"] == "neutral"]
    fraud_alerts = [p for p in all_posts if p["is_fraud_risk"]]
    crisis_posts = [p for p in all_posts if p["crisis_topics"]]
    security_threats = [
        p for p in all_posts
        if p.get("security_threat", {}).get("is_threat")
    ]
    # Sort by threat score descending
    security_threats.sort(
        key=lambda x: x.get("security_threat", {}).get("threat_score", 0),
        reverse=True,
    )

    # ── Trending topics ─────────────────────────────────────────────
    topic_counter: Counter = Counter()
    for post in all_posts:
        for t in post.get("topics", []):
            topic_counter[t] += 1

    trending = []
    for topic, count in topic_counter.most_common(20):
        rel = [
            p for p in all_posts
            if topic in p.get("topics", [])
            or topic.lower() in p.get("text", "").lower()
        ]
        pos = sum(1 for p in rel if p["sentiment"] == "positive")
        neg = sum(1 for p in rel if p["sentiment"] == "negative")
        t_sent = "positive" if pos > neg else "negative" if neg > pos else "neutral"
        trending.append({
            "topic": topic,
            "volume": count,
            "sentiment": t_sent,
            "trend": "up",
        })

    # ── Timeseries ──────────────────────────────────────────────────
    timeseries = _build_timeseries(all_posts)

    # ── Stats ───────────────────────────────────────────────────────
    total = len(all_posts) or 1
    positive_pct = round(len(positive) / total * 100, 1)
    negative_pct = round(len(negative) / total * 100, 1)
    neutral_pct  = round(100 - positive_pct - negative_pct, 1)

    result = {
        "posts": sorted(
            all_posts, key=lambda x: x.get("engagement", 0), reverse=True
        ),
        "fraud_alerts": sorted(
            fraud_alerts, key=lambda x: len(x["fraud_signals"]), reverse=True
        ),
        "crisis_posts": crisis_posts,
        "security_threats": security_threats,
        "stats": {
            "total_posts": total,
            "positive_count": len(positive),
            "negative_count": len(negative),
            "neutral_count": len(neutral),
            "positive_pct": positive_pct,
            "negative_pct": negative_pct,
            "neutral_pct": neutral_pct,
            "fraud_alert_count": len(fraud_alerts),
            "crisis_post_count": len(crisis_posts),
            "security_threat_count": len(security_threats),
            "security_critical_count": sum(
                1 for t in security_threats
                if t.get("security_threat", {}).get("threat_level") == "critical"
            ),
            "reddit_count": len(reddit_posts),
            "news_count": len(news_articles),
            "avg_confidence": round(
                sum(p["confidence"] for p in all_posts) / total, 2
            ),
            "total_engagement": sum(
                p.get("engagement", 0) for p in all_posts
            ),
            "ai_enabled": ai_results is not None,
        },
        "trending": trending,
        "timeseries": timeseries,
        "scanned_at": datetime.now().isoformat(),
    }

    # ── AI crisis summary (runs last, needs full stats) ─────────────
    if ai_results and ai_engine.is_available():
        try:
            ai_crisis_summary = await asyncio.wait_for(
                ai_engine.generate_crisis_summary(
                    crisis_posts, fraud_alerts, security_threats, result["stats"],
                ),
                timeout=120,
            )
            result["ai_crisis_summary"] = ai_crisis_summary
        except (Exception, asyncio.TimeoutError) as e:
            logger.error(f"AI crisis summary failed: {e}")
            result["ai_crisis_summary"] = {}
    else:
        result["ai_crisis_summary"] = {}

    _cache = result
    _cache_ts = datetime.now()
    _scan_in_progress = False
    _last_scan_duration = round(_time.monotonic() - _t0, 1)
    logger.info(f"Scan pipeline finished in {_last_scan_duration}s — {result['stats']['total_posts']} posts cached")

    # Persist to disk so data survives server restarts
    from modules.disk_cache import save as _disk_save
    _disk_save("sentiment", result)

    return result


def clear_cache():
    global _cache, _cache_ts
    _cache = {}
    _cache_ts = None


# ═══════════════════════════════════════════════════════════════════════
#  BACKGROUND  SCAN  HELPERS
# ═══════════════════════════════════════════════════════════════════════

def get_scan_status() -> Dict:
    """Return scan metadata without triggering any work."""
    return {
        "has_data": bool(_cache),
        "scanning": _scan_in_progress,
        "scanned_at": _cache.get("scanned_at") if _cache else None,
        "post_count": _cache["stats"]["total_posts"] if _cache else 0,
        "last_scan_seconds": _last_scan_duration,
    }


async def background_scan():
    """Run a full scan in the background, safe to call concurrently."""
    global _scan_in_progress
    if _scan_in_progress:
        logger.info("Background scan skipped — already in progress")
        return
    async with _scan_lock:
        try:
            await _do_scan()
        except Exception as e:
            _scan_in_progress = False
            logger.error(f"Background scan failed: {e}")


async def _periodic_refresh_loop():
    """Infinite loop: wait AUTO_REFRESH_INTERVAL then re-scan."""
    global _cache, _cache_ts
    # Small initial delay so server finishes starting up
    await asyncio.sleep(2)

    # Load last saved scan from disk so the page is never blank
    if not _cache:
        from modules.disk_cache import load as _disk_load
        saved = _disk_load("sentiment")
        if saved and isinstance(saved, dict) and saved.get("stats"):
            _cache = saved
            _cache_ts = datetime.now()
            logger.info("Loaded sentiment data from disk (%d posts)", saved["stats"].get("total_posts", 0))

    logger.info(f"Periodic sentiment refresh enabled (every {AUTO_REFRESH_INTERVAL}s)")
    # Run the first scan immediately on startup
    await background_scan()
    while True:
        await asyncio.sleep(AUTO_REFRESH_INTERVAL)
        logger.info("Periodic auto-refresh triggered")
        await background_scan()


def start_periodic_refresh():
    """Call once (from app startup) to kick off the background loop."""
    global _periodic_task
    if _periodic_task is None or _periodic_task.done():
        loop = asyncio.get_event_loop()
        _periodic_task = loop.create_task(_periodic_refresh_loop())
        logger.info("Scheduled periodic sentiment refresh task")


# ═══════════════════════════════════════════════════════════════════════
#  PUBLIC  API  FUNCTIONS  (called by the router)
#  All are non-blocking — they return whatever is cached right now.
#  If nothing is cached yet, they return an empty/placeholder response
#  and the background task will populate the cache shortly.
# ═══════════════════════════════════════════════════════════════════════

_EMPTY_STATS: Dict = {
    "total_posts": 0, "positive_count": 0, "negative_count": 0,
    "neutral_count": 0, "positive_pct": 0, "negative_pct": 0,
    "neutral_pct": 0, "fraud_alert_count": 0, "crisis_post_count": 0,
    "security_threat_count": 0, "security_critical_count": 0,
    "reddit_count": 0, "news_count": 0, "avg_confidence": 0,
    "total_engagement": 0, "ai_enabled": False,
}


def _data() -> Dict:
    """Return cached data or an empty shell. Lazy-loads from disk on first call."""
    global _cache, _cache_ts
    if _cache:
        return _cache
    # Lazy-load from bundled disk cache (covers Vercel cold starts)
    from modules.disk_cache import load as _disk_load
    saved = _disk_load("sentiment")
    if saved and isinstance(saved, dict) and saved.get("stats"):
        _cache = saved
        _cache_ts = datetime.now()
        return _cache
    return {
        "posts": [], "fraud_alerts": [], "crisis_posts": [],
        "security_threats": [], "stats": dict(_EMPTY_STATS),
        "trending": [], "timeseries": [], "scanned_at": None,
        "ai_crisis_summary": {},
    }


async def get_posts(
    sentiment: Optional[str] = None, limit: int = 50
) -> List[Dict]:
    posts = _data()["posts"]
    if sentiment:
        posts = [p for p in posts if p["sentiment"] == sentiment]
    return posts[:limit]


async def get_summary_stats() -> Dict:
    """Dashboard-facing summary."""
    d = _data()
    s = d["stats"]
    return {
        "current_positive_pct": s["positive_pct"],
        "sentiment_trend": "stable",
        "trend_change_pct": 0.0,
        "total_posts_analyzed": s["total_posts"],
        "posts_per_hour": max(1, s["total_posts"] // 72) if s["total_posts"] else 0,
        "breakdown": {
            "positive": s["positive_count"],
            "negative": s["negative_count"],
            "neutral": s["neutral_count"],
        },
        "top_topics": [t["topic"] for t in d["trending"][:5]],
        "total_engagement": s["total_engagement"],
        "avg_confidence": s["avg_confidence"],
        "platforms": {
            "Reddit": s["reddit_count"],
            "News": s["news_count"],
        },
        "fraud_alerts": s["fraud_alert_count"],
        "crisis_indicators": s["crisis_post_count"],
        "security_threats": s.get("security_threat_count", 0),
        "security_critical": s.get("security_critical_count", 0),
        "ai_enabled": s.get("ai_enabled", False),
    }


async def get_timeseries(hours: int = 72) -> List[Dict]:
    ts = _data()["timeseries"]
    if hours < 72:
        ts = ts[-(hours + 1):]
    return ts


async def get_trending() -> List[Dict]:
    return _data()["trending"]


async def get_fraud_alerts() -> List[Dict]:
    return _data()["fraud_alerts"]


async def get_security_threats() -> List[Dict]:
    """Get posts flagged as physical security threats, sorted by severity."""
    return _data().get("security_threats", [])


async def get_ai_summary() -> Dict:
    """Return the AI-generated crisis summary and risk assessment."""
    d = _data()
    ai_summary = d.get("ai_crisis_summary", {})
    s = d["stats"]
    return {
        "ai_enabled": s.get("ai_enabled", False),
        "posts_analyzed": s["total_posts"],
        **ai_summary,
    }


async def check_crisis() -> Dict:
    """Detect PR crisis from scraped data."""
    d = _data()
    crisis_posts = d["crisis_posts"]
    s = d["stats"]
    fraud_alerts = d["fraud_alerts"]

    negative_ratio = s["negative_count"] / max(s["total_posts"], 1)

    if len(crisis_posts) >= 10 and negative_ratio > 0.40:
        severity = "critical"
    elif len(crisis_posts) >= 5 and negative_ratio > 0.30:
        severity = "high"
    elif len(crisis_posts) >= 3 and negative_ratio > 0.20:
        severity = "medium"
    elif len(crisis_posts) >= 1:
        severity = "low"
    else:
        return {
            "is_crisis": False,
            "current_positive_pct": s["positive_pct"],
            "status": "normal",
            "fraud_alerts": len(fraud_alerts),
        }

    cats: Counter = Counter()
    for p in crisis_posts:
        for t in p.get("crisis_topics", []):
            cats[t] += 1

    return {
        "is_crisis": severity in ("medium", "high", "critical"),
        "severity": severity,
        "current_positive_pct": s["positive_pct"],
        "baseline_positive_pct": 67.0,
        "drop_pct": round(67.0 - s["positive_pct"], 1),
        "crisis_categories": dict(cats.most_common(5)),
        "crisis_post_count": len(crisis_posts),
        "fraud_alert_count": len(fraud_alerts),
        "alert": {
            "title": f"PR Monitoring Alert — {severity.upper()}",
            "description": (
                f"Detected {len(crisis_posts)} crisis-related posts and "
                f"{len(fraud_alerts)} fraud alerts. "
                f"Negative sentiment at {s['negative_pct']}%. "
                f"Topics: {', '.join(cats.keys()) or 'general'}."
            ),
            "sample_negative_posts": [p["text"] for p in crisis_posts[:5]],
            "recommended_actions": [
                "Review flagged crisis posts for immediate response",
                "Investigate fraud alerts — potential consumer harm",
                "Brief crisis communications team",
                "Track sentiment trend over next 24 h",
                "Prepare statement if negative trend continues",
            ],
        },
        "detected_at": datetime.now().isoformat(),
    }


async def get_live_match_feed(match: str = "USA vs Mexico") -> Dict:
    """Live-match stub — kept for dashboard compatibility."""
    return {
        "match": match,
        "stadium": "AT&T Stadium",
        "city": "Dallas, TX",
        "status": "No live match",
        "score": "---",
        "social_volume": "---",
        "sentiment_positive_pct": 0,
        "sentiment_trend": "stable",
        "trending_hashtags": [],
        "top_moment": "No live match data — check back during a match.",
        "coca_cola_mentions": 0,
        "competitor_mentions": {},
        "updated_at": datetime.now().isoformat(),
    }
