"""
AI Chatbot — lets users ask questions about the command center data.
Uses GPT-4o-mini with context from all four modules.
"""

from fastapi import APIRouter, Body
from typing import List, Dict, Optional
import json
import logging
import os

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["AI Chat"])

# ─── helpers ────────────────────────────────────────────────────────

async def _gather_context() -> str:
    """Pull a compact snapshot from every module for the LLM context window."""
    from modules.counterfeit_detector import CounterfeitDetector
    from modules.domain_monitor import DomainMonitor
    from modules import ambush_detector as ambush_mod
    from modules import sentiment_monitor as sentiment

    parts: list[str] = []

    # Counterfeit
    try:
        c = CounterfeitDetector()
        cs = await c.get_summary_stats()
        parts.append(
            f"COUNTERFEIT DETECTION:\n"
            f"  Total flagged listings: {cs['total_flagged']}\n"
            f"  High-risk: {cs['high_risk']}\n"
            f"  Removed: {cs['removed']}\n"
            f"  Takedowns sent: {cs['takedowns_sent']}\n"
            f"  Avg risk score: {cs['avg_risk_score']}"
        )
        # Grab a few sample listings
        listings = (await c.get_all_flagged())[:5]
        if listings:
            samples = []
            for l in listings[:5]:
                samples.append(
                    f"    • {l.get('title', '?')[:80]} — risk {l.get('risk_score', '?')} "
                    f"({l.get('marketplace', '?')}, ${l.get('price', '?')})"
                )
            parts.append("  Sample listings:\n" + "\n".join(samples))
    except Exception as e:
        logger.debug(f"Counterfeit context error: {e}")

    # Domains
    try:
        d = DomainMonitor()
        ds = d.get_summary_stats()
        parts.append(
            f"\nDOMAIN / PHISHING MONITORING:\n"
            f"  Total flagged: {ds['total_flagged']}\n"
            f"  High-risk: {ds['high_risk']}\n"
            f"  Takedowns initiated: {ds['takedowns_initiated']}\n"
            f"  New this week: {ds['new_this_week']}"
        )
        flagged = d.get_all_flagged()[:5]
        if flagged:
            samples = []
            for dm in flagged[:5]:
                samples.append(
                    f"    • {dm.get('domain', '?')} — risk {dm.get('risk_score', '?')} "
                    f"({'live' if dm.get('is_live') else 'down'})"
                )
            parts.append("  Sample domains:\n" + "\n".join(samples))
    except Exception as e:
        logger.debug(f"Domain context error: {e}")

    # Ambush marketing
    try:
        a_stats = ambush_mod.get_summary_stats()
        parts.append(
            f"\nAMBUSH MARKETING:\n"
            f"  Total incidents: {a_stats['total_incidents']}\n"
            f"  Critical: {a_stats['critical']}\n"
            f"  High: {a_stats['high']}\n"
            f"  Legal actions: {a_stats['legal_actions']}\n"
            f"  Total reach: {a_stats['total_reach']}\n"
            f"  By brand: {json.dumps(a_stats.get('by_brand', {}))}"
        )
        incidents = ambush_mod.get_all_incidents()[:5]
        if incidents:
            samples = []
            for inc in incidents[:5]:
                samples.append(
                    f"    • [{inc.get('severity', '?')}] {inc.get('brand', '?')}: "
                    f"{inc.get('title', '?')[:80]}"
                )
            parts.append("  Sample incidents:\n" + "\n".join(samples))
    except Exception as e:
        logger.debug(f"Ambush context error: {e}")

    # Sentiment
    try:
        ss = await sentiment.get_summary_stats()
        parts.append(
            f"\nSENTIMENT MONITORING:\n"
            f"  Total posts analysed: {ss.get('total_posts_analyzed', 0)}\n"
            f"  Positive: {ss.get('current_positive_pct', 0)}%\n"
            f"  Negative: {ss.get('current_negative_pct', 0)}%\n"
            f"  Neutral: {ss.get('current_neutral_pct', 0)}%\n"
            f"  Posts/hour: {ss.get('posts_per_hour', 0)}\n"
            f"  Fraud alerts: {ss.get('fraud_alerts', 0)}\n"
            f"  Security threats: {ss.get('security_threats', 0)}\n"
            f"  AI enabled: {ss.get('ai_enabled', False)}\n"
            f"  Top topics: {ss.get('top_topics', [])}"
        )
        crisis = await sentiment.check_crisis()
        parts.append(
            f"  Crisis active: {crisis.get('is_crisis', False)}"
            f"{' — severity: ' + crisis.get('severity', '') if crisis.get('is_crisis') else ''}"
        )
        # AI summary if available
        ai_sum = await sentiment.get_ai_summary()
        if ai_sum.get("executive_summary"):
            parts.append(f"  AI executive summary: {ai_sum['executive_summary']}")
        if ai_sum.get("threat_assessment"):
            parts.append(f"  Threat assessment: {ai_sum['threat_assessment']}")
    except Exception as e:
        logger.debug(f"Sentiment context error: {e}")

    return "\n".join(parts) if parts else "No module data available yet — scans may still be running."


_SYSTEM_PROMPT = """\
You are the AI assistant for the Coca-Cola World Cup 2026 AI Command Center — \
a brand-protection platform that monitors counterfeits, phishing domains, \
ambush marketing, and social-media sentiment in real time.

You will be given a DATA SNAPSHOT containing current stats from all four \
protection modules.  Use it to answer the user's question accurately and \
concisely.  If the data doesn't contain the answer, say so honestly.

Guidelines:
• Be concise — 2-4 sentences for simple questions, more for analysis requests.
• Reference specific numbers from the data when relevant.
• If asked about features or pages, describe what the Command Center offers.
• You may provide risk-based recommendations if appropriate.
• Never make up data — only use what's in the snapshot.\
"""


@router.post("/message")
async def chat_message(
    body: dict = Body(...),
):
    """Send a message to the AI chatbot and get a response."""
    user_message: str = body.get("message", "").strip()
    history: List[Dict] = body.get("history", [])

    if not user_message:
        return {"reply": "Please enter a message."}

    # Check OpenAI availability
    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        return {
            "reply": (
                "AI chat is unavailable — no OpenAI API key configured. "
                "Set OPENAI_API_KEY in backend/.env to enable this feature."
            )
        }

    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=api_key)
    except ImportError:
        return {"reply": "AI chat is unavailable — openai package not installed."}

    # Build context
    context = await _gather_context()

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "system",
            "content": f"DATA SNAPSHOT (current):\n{context}",
        },
    ]

    # Append conversation history (limit to last 10 exchanges)
    for msg in history[-20:]:
        role = msg.get("role", "user")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": msg.get("content", "")})

    messages.append({"role": "user", "content": user_message})

    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.3,
            max_tokens=1000,
        )
        reply = resp.choices[0].message.content.strip()
        return {"reply": reply}
    except Exception as e:
        logger.error(f"Chat API error: {e}")
        return {"reply": f"Sorry, I encountered an error: {str(e)[:120]}"}
