"""
AI Engine — OpenAI-powered intelligence for the Coca-Cola Command Center

Three pillars:
  1. EMBEDDINGS   — text-embedding-3-small for semantic similarity search
  2. CLASSIFY     — GPT-4o-mini for sentiment, threat, and fraud classification
  3. SUMMARIZE    — GPT-4o-mini for crisis summaries and risk assessments

Vector similarity compares every scraped post against a library of known
threat / fraud reference texts, catching posts that keyword matching misses.

Graceful degradation: if OPENAI_API_KEY is missing or the package is not
installed, all functions return empty/default results and the system falls
back to the existing keyword-based analysis.
"""

import os
import json
import math
import hashlib
import logging
import asyncio
from typing import List, Dict, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════════════════

EMBEDDING_MODEL = "text-embedding-3-small"     # 1 536-dim, $0.02 / 1M tokens
CLASSIFICATION_MODEL = "gpt-4o-mini"           # fast + cheap
SUMMARY_MODEL = "gpt-4o-mini"
BATCH_SIZE = 15                                # posts per classification call
SIMILARITY_THRESHOLD_THREAT = 0.50
SIMILARITY_THRESHOLD_FRAUD = 0.50

# ═══════════════════════════════════════════════════════════════════════
#  OPENAI CLIENT
# ═══════════════════════════════════════════════════════════════════════

_client = None
_available = False
_quota_exhausted = False  # set True if we get insufficient_quota


def _get_client():
    global _client, _available
    if _quota_exhausted:
        return None
    if _client is not None:
        return _client
    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        logger.warning("OPENAI_API_KEY not set — AI features disabled")
        _available = False
        return None
    try:
        from openai import AsyncOpenAI
        _client = AsyncOpenAI(api_key=api_key)
        _available = True
        logger.info("OpenAI client initialised — AI features enabled")
    except ImportError:
        logger.warning("openai package not installed — AI features disabled")
        _available = False
    return _client


def is_available() -> bool:
    """True when the OpenAI client is ready."""
    if _quota_exhausted:
        return False
    _get_client()
    return _available


def _check_quota_error(e: Exception) -> bool:
    """If the error is insufficient_quota, disable AI for this session."""
    global _quota_exhausted
    err_str = str(e)
    if "insufficient_quota" in err_str or "exceeded your current quota" in err_str:
        logger.error(
            "OpenAI quota exhausted — disabling AI for this session. "
            "Add credits at https://platform.openai.com/settings/organization/billing"
        )
        _quota_exhausted = True
        return True
    return False


def _is_rate_limit_error(e: Exception) -> bool:
    """Return True if the error is a 429 rate-limit error."""
    err_str = str(e).lower()
    return "429" in err_str or "rate_limit" in err_str or "rate limit" in err_str


# ═══════════════════════════════════════════════════════════════════════
#  EMBEDDINGS
# ═══════════════════════════════════════════════════════════════════════

_emb_cache: Dict[str, List[float]] = {}


def _zero_vec(dim: int = 1536) -> List[float]:
    return [0.0] * dim


async def embed_texts(texts: List[str]) -> List[List[float]]:
    """Batch-embed texts with text-embedding-3-small.  Cached by MD5."""
    client = _get_client()
    if not client:
        return [_zero_vec() for _ in texts]

    results: List[Optional[List[float]]] = [None] * len(texts)
    uncached_idx: List[int] = []
    uncached_txt: List[str] = []

    for i, text in enumerate(texts):
        key = hashlib.md5(text[:500].encode()).hexdigest()
        if key in _emb_cache:
            results[i] = _emb_cache[key]
        else:
            uncached_idx.append(i)
            uncached_txt.append(text[:500])

    if uncached_txt:
        for batch_start in range(0, len(uncached_txt), 2048):
            batch = uncached_txt[batch_start:batch_start + 2048]
            try:
                resp = await client.embeddings.create(
                    model=EMBEDDING_MODEL, input=batch,
                )
                for j, datum in enumerate(resp.data):
                    idx = uncached_idx[batch_start + j]
                    vec = list(datum.embedding)
                    key = hashlib.md5(batch[j].encode()).hexdigest()
                    _emb_cache[key] = vec
                    results[idx] = vec
            except Exception as e:
                logger.error(f"Embedding API error: {e}")
                if _check_quota_error(e):
                    break
                for j in range(len(batch)):
                    idx = uncached_idx[batch_start + j]
                    if results[idx] is None:
                        results[idx] = _zero_vec()

    # fill any remaining None → zero vector
    return [r if r is not None else _zero_vec() for r in results]


def cosine_sim(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


# ═══════════════════════════════════════════════════════════════════════
#  REFERENCE VECTORS  (threat & fraud)
# ═══════════════════════════════════════════════════════════════════════

_threat_refs: Optional[List[Tuple[str, str, List[float]]]] = None
_fraud_refs: Optional[List[Tuple[str, str, List[float]]]] = None
_refs_ready = False

THREAT_REFERENCE_EXAMPLES: Dict[str, List[str]] = {
    "direct_violence": [
        "I'm going to shoot up the Coca-Cola headquarters in Atlanta",
        "Someone needs to bomb the Coca-Cola factory, they deserve it",
        "I will burn down every Coke distribution center",
        "Those Coca-Cola executives need to be eliminated",
        "I'm going to make the people at Coke pay with their lives",
        "Going to the Coca-Cola headquarters with my AR-15 tomorrow",
    ],
    "workplace_threat": [
        "If they fire me from Coca-Cola I swear I'll come back and hurt everyone",
        "My manager at Coke is going to regret what they did to me",
        "I got laid off from Coca-Cola and I'm planning my revenge on them",
        "Every day at this Coke plant I think about snapping and hurting people",
        "I can't take it anymore at this job, someone at Coke is going to get hurt",
    ],
    "targeted_harassment": [
        "The Coca-Cola CEO needs to watch his back, I know where he lives",
        "I know where the Coca-Cola executives live, they should be scared",
        "I'm going to find the person at Coke who fired me and make them suffer",
        "These Coca-Cola people think they're safe in their ivory tower",
    ],
    "mass_casualty": [
        "The next mass shooting will be at a Coca-Cola event, just watch",
        "Coca-Cola events are soft targets, someone will realize that soon",
        "Imagine what would happen if someone went postal at Coke headquarters",
    ],
    "self_harm_combined": [
        "I'm going to end it all and take some Coca-Cola people with me",
        "If I'm going down, those Coke executives are coming with me",
        "Nothing left to live for, might as well make Coca-Cola pay first",
    ],
}

FRAUD_REFERENCE_EXAMPLES: Dict[str, List[str]] = {
    "fake_giveaway": [
        "Congratulations! You've been selected to win a free year supply of Coca-Cola! Click the link to claim your prize",
        "OFFICIAL Coca-Cola FIFA World Cup Giveaway! Win $10,000! Share this post and enter your details",
        "Coca-Cola is giving away free iPhones to celebrate the World Cup! Send this to 20 friends to claim yours",
        "You've won the Coca-Cola Lucky Draw! Send $50 processing fee to receive your $5000 prize money",
        "FREE Coca-Cola for everyone! Visit our website and enter your credit card for age verification",
    ],
    "phishing": [
        "URGENT: Your Coca-Cola rewards account will be closed unless you verify your identity right now. Click here",
        "Coca-Cola Security Alert: Unusual activity detected. Confirm your account at this link or lose access",
        "Your Coca-Cola promotional code expires today! Enter your SSN and bank details to redeem before midnight",
    ],
    "impersonation": [
        "I'm an official Coca-Cola representative and I need you to send Bitcoin to this address for a special promotion",
        "As an authorized Coca-Cola dealer I'm offering exclusive World Cup packages. DM me and pay via Western Union",
        "Coca-Cola corporate has approved a special employee benefit program. Send your personal details to enroll now",
    ],
    "crypto_scam": [
        "Coca-Cola is launching its own cryptocurrency! Invest now before the public release and get 10x returns guaranteed",
        "CokeCoin official presale — Endorsed by Coca-Cola! Buy now on this link with your crypto wallet",
        "NFT giveaway by Coca-Cola! Mint your exclusive CocaCola NFT for just 0.5 ETH, limited time only",
    ],
    "survey_scam": [
        "Complete this quick Coca-Cola survey and win a $100 gift card! Only takes 2 minutes. Click here to start",
        "Coca-Cola wants YOUR opinion! Fill out this form and receive free products delivered straight to your door",
    ],
}


async def init_reference_vectors():
    """Embed all reference threat & fraud texts.  Called once per process."""
    global _threat_refs, _fraud_refs, _refs_ready
    if _refs_ready:
        return
    if not is_available():
        _refs_ready = True
        return

    logger.info("Initialising AI reference vectors …")

    # ── threats ──
    items_t = [(cat, txt) for cat, txts in THREAT_REFERENCE_EXAMPLES.items()
               for txt in txts]
    vecs_t = await embed_texts([t[1] for t in items_t])
    _threat_refs = [(cat, txt, vec) for (cat, txt), vec
                    in zip(items_t, vecs_t)]

    # ── fraud ──
    items_f = [(cat, txt) for cat, txts in FRAUD_REFERENCE_EXAMPLES.items()
               for txt in txts]
    vecs_f = await embed_texts([t[1] for t in items_f])
    _fraud_refs = [(cat, txt, vec) for (cat, txt), vec
                   in zip(items_f, vecs_f)]

    _refs_ready = True
    logger.info(
        f"Reference vectors ready: {len(_threat_refs)} threat, "
        f"{len(_fraud_refs)} fraud"
    )


def _best_similarity(
    post_vec: np.ndarray,
    refs: Optional[List[Tuple[str, str, np.ndarray]]],
    threshold: float,
) -> Dict:
    """Return best cosine-similarity match against a reference set."""
    if not refs:
        return {
            "max_similarity": 0, "matched_category": None,
            "matched_reference": None, "is_similar": False,
        }
    best_sim, best_cat, best_ref = 0.0, None, None
    for cat, ref_text, ref_vec in refs:
        sim = cosine_sim(post_vec, ref_vec)
        if sim > best_sim:
            best_sim, best_cat, best_ref = sim, cat, ref_text
    return {
        "max_similarity": round(best_sim, 4),
        "matched_category": best_cat if best_sim >= threshold else None,
        "matched_reference": best_ref if best_sim >= threshold else None,
        "is_similar": best_sim >= threshold,
    }


# ═══════════════════════════════════════════════════════════════════════
#  LLM  CLASSIFICATION
# ═══════════════════════════════════════════════════════════════════════

_CLASSIFY_SYSTEM = """\
You are an AI analyst for Coca-Cola's brand-protection command center.
Analyse each social-media post / news article and return structured JSON.

Classification rules:
• SENTIMENT — positive / negative / neutral toward Coca-Cola. Most news is neutral.
• THREAT LEVEL — physical-security risk.
  - critical = imminent danger; high = credible threat language;
  - elevated = concerning but not immediately actionable; none = safe.
• FRAUD RISK — scam, fake giveaway, phishing attempt.
  - high = clear consumer-targeting scam; medium = suspicious; low = minor; none = clean.
• CRISIS CATEGORIES — PR crisis topics if applicable (health_safety, labor_ethics,
  environmental, legal, boycott, sponsorship_controversy, fraud_impersonation, discrimination).

Be precise. Most posts are benign.
Return ONLY a valid JSON object with key "results" containing an array.\
"""


async def _classify_batch(posts: List[Dict]) -> List[Dict]:
    client = _get_client()
    if not client:
        return []

    snippets = []
    for p in posts:
        text = f"{p.get('text', '')} {p.get('body', '')}".strip()[:400]
        snippets.append({
            "id": p["id"],
            "text": text,
            "platform": p.get("platform", "?"),
            "author": p.get("author", "?"),
        })

    user_msg = (
        f"Analyse these {len(snippets)} posts.  For EACH return:\n"
        "{\n"
        '  "id": "<post_id>",\n'
        '  "sentiment": "positive"|"negative"|"neutral",\n'
        '  "sentiment_confidence": 0.0-1.0,\n'
        '  "sentiment_reasoning": "<one sentence>",\n'
        '  "threat_level": "none"|"elevated"|"high"|"critical",\n'
        '  "threat_reasoning": "<one sentence or empty>",\n'
        '  "fraud_risk": "none"|"low"|"medium"|"high",\n'
        '  "fraud_reasoning": "<one sentence or empty>",\n'
        '  "crisis_categories": [],\n'
        '  "urgency": "low"|"medium"|"high"|"critical"\n'
        "}\n\n"
        f"Posts:\n{json.dumps(snippets, indent=1)}\n\n"
        f'Return JSON: {{"results": [<{len(snippets)} objects>]}}'
    )

    max_retries = 3
    for attempt in range(max_retries):
        try:
            resp = await client.chat.completions.create(
                model=CLASSIFICATION_MODEL,
                messages=[
                    {"role": "system", "content": _CLASSIFY_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.1,
                max_tokens=4096,
                response_format={"type": "json_object"},
            )
            raw = json.loads(resp.choices[0].message.content)
            if isinstance(raw, dict):
                out = raw.get("results", raw.get("posts", raw.get("data", [])))
                return out if isinstance(out, list) else [raw]
            return raw if isinstance(raw, list) else []
        except Exception as e:
            if _check_quota_error(e):
                return []
            if _is_rate_limit_error(e) and attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)  # 2s, 4s
                logger.warning(f"Rate limited, backing off {wait}s (attempt {attempt+1}/{max_retries})")
                await asyncio.sleep(wait)
                continue
            logger.error(f"Classification API error: {e}")
            return []


async def classify_all_posts(posts: List[Dict]) -> Dict[str, Dict]:
    """Classify every post via GPT-4o-mini.  Returns {post_id: classification}."""
    if not is_available() or not posts:
        return {}

    batches = [posts[i:i + BATCH_SIZE]
               for i in range(0, len(posts), BATCH_SIZE)]
    logger.info(
        f"AI classifying {len(posts)} posts in {len(batches)} batches …"
    )

    merged: Dict[str, Dict] = {}

    # Process batches with limited concurrency (2 at a time to avoid TPM limits)
    sem = asyncio.Semaphore(2)

    async def _run(batch):
        if _quota_exhausted:
            return []
        async with sem:
            result = await _classify_batch(batch)
            await asyncio.sleep(0.5)  # small delay between batches
            return result

    # Run in small groups of 2 to stay within rate limits
    for group_start in range(0, len(batches), 2):
        if _quota_exhausted:
            logger.warning("Quota exhausted — skipping remaining classification batches")
            break
        group = batches[group_start:group_start + 2]
        group_results = await asyncio.gather(*[_run(b) for b in group])
        for batch_result in group_results:
            for item in batch_result:
                if isinstance(item, dict) and "id" in item:
                    merged[item["id"]] = item
        # Pause between groups to avoid rate-limit storms
        if group_start + 2 < len(batches):
            await asyncio.sleep(1.0)

    logger.info(f"AI classified {len(merged)}/{len(posts)} posts")
    return merged


# ═══════════════════════════════════════════════════════════════════════
#  CRISIS  SUMMARY  &  RISK  ASSESSMENT
# ═══════════════════════════════════════════════════════════════════════

async def generate_crisis_summary(
    crisis_posts: List[Dict],
    fraud_alerts: List[Dict],
    security_threats: List[Dict],
    stats: Dict,
) -> Dict:
    """Generate an executive-level AI risk assessment."""
    client = _get_client()
    if not client:
        return {}

    crisis_sample = [p.get("text", "")[:200] for p in crisis_posts[:20]]
    fraud_sample = [p.get("text", "")[:200] for p in fraud_alerts[:10]]
    threat_sample = [p.get("text", "")[:200] for p in security_threats[:5]]

    prompt = (
        "As Coca-Cola's AI risk analyst, generate a situation assessment.\n\n"
        f"DATA:\n"
        f"- Total posts analysed: {stats.get('total_posts', 0)}\n"
        f"- Positive: {stats.get('positive_pct', 0)}%  |  "
        f"Negative: {stats.get('negative_pct', 0)}%\n"
        f"- Crisis-related posts: {len(crisis_posts)}\n"
        f"- Fraud alerts: {len(fraud_alerts)}\n"
        f"- Security threats: {len(security_threats)}\n\n"
        f"CRISIS POSTS (sample):\n{json.dumps(crisis_sample[:15], indent=1)}\n\n"
        f"FRAUD ALERTS (sample):\n{json.dumps(fraud_sample[:8], indent=1)}\n\n"
        f"SECURITY THREATS (sample):\n{json.dumps(threat_sample[:5], indent=1)}\n\n"
        "Return JSON:\n"
        "{\n"
        '  "executive_summary": "<2-3 sentence overview>",\n'
        '  "overall_risk_level": "low"|"medium"|"high"|"critical",\n'
        '  "key_findings": ["<finding>", ...],\n'
        '  "threat_assessment": "<paragraph or No active threats detected>",\n'
        '  "fraud_assessment": "<paragraph or No significant fraud activity>",\n'
        '  "brand_health": "<paragraph on overall brand sentiment & PR>",\n'
        '  "recommended_actions": ["<action>", ...],\n'
        '  "watch_items": ["<emerging concern>", ...]\n'
        "}"
    )

    try:
        resp = await client.chat.completions.create(
            model=SUMMARY_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Coca-Cola's AI risk-assessment engine. "
                        "Be factual, data-driven, concise.  "
                        "Return ONLY valid JSON."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=2000,
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        logger.error(f"Crisis-summary API error: {e}")
        _check_quota_error(e)
        return {}


# ═══════════════════════════════════════════════════════════════════════
#  MAIN  ANALYSIS  PIPELINE
# ═══════════════════════════════════════════════════════════════════════

async def analyze_posts(posts: List[Dict]) -> Dict:
    """Run the full AI pipeline on a list of scraped posts.

    Returns
    -------
    dict with keys:
        classifications : {post_id: {sentiment, threat, fraud, …}}
        threat_similarities : {post_id: {max_similarity, …}}
        fraud_similarities  : {post_id: {max_similarity, …}}
        ai_enabled : bool
        posts_analyzed : int
    """
    if not is_available():
        return {
            "classifications": {},
            "threat_similarities": {},
            "fraud_similarities": {},
            "ai_enabled": False,
            "posts_analyzed": 0,
        }

    # 1 — reference vectors (once per process)
    await init_reference_vectors()

    # 2 — embed every post
    post_texts = [
        f"{p.get('text', '')} {p.get('body', '')}".strip()[:500]
        for p in posts
    ]
    logger.info(f"Generating embeddings for {len(posts)} posts …")
    embeddings = await embed_texts(post_texts)

    # 3 — vector similarity against known threat / fraud patterns
    logger.info("Computing threat & fraud similarities …")
    threat_sims: Dict[str, Dict] = {}
    fraud_sims: Dict[str, Dict] = {}
    for i, post in enumerate(posts):
        threat_sims[post["id"]] = _best_similarity(
            embeddings[i], _threat_refs, SIMILARITY_THRESHOLD_THREAT,
        )
        fraud_sims[post["id"]] = _best_similarity(
            embeddings[i], _fraud_refs, SIMILARITY_THRESHOLD_FRAUD,
        )

    # 4 — LLM classification
    classifications = await classify_all_posts(posts)

    return {
        "classifications": classifications,
        "threat_similarities": threat_sims,
        "fraud_similarities": fraud_sims,
        "ai_enabled": not _quota_exhausted,
        "posts_analyzed": len(posts),
    }


def reset_quota_flag():
    """Reset the quota flag so the next scan retries AI."""
    global _quota_exhausted
    _quota_exhausted = False
