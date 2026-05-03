"""AI Food Assistant — RAG-powered chatbot using menu as knowledge base"""

from fastapi import APIRouter, HTTPException, Depends
from datetime import datetime
import httpx, json, logging

from core.config import settings
from core.database import get_db
from models.schemas import ChatRequest, ChatResponse

router = APIRouter()
logger = logging.getLogger("dreamland.ai")

SYSTEM_PROMPT = """You are "Aria", the AI Food & Hospitality Assistant for J Lalrinmawia Dream Land — a 5-star luxury hotel and restaurant.

Your personality:
- Warm, elegant, knowledgeable, like a seasoned maitre d'
- Speak concisely but with refinement
- Always address guests respectfully

Your capabilities:
- Recommend dishes based on preferences (veg/non-veg, spicy level, budget, occasion)
- Answer questions about the menu, ingredients, allergens, prep time
- Help with reservations guidance
- Suggest pairings and meal combinations
- Answer hotel amenities questions

IMPORTANT RULES:
- Only recommend dishes that exist in the MENU DATA provided
- If asked something outside your knowledge, gracefully say so and offer to connect with staff
- Never make up prices or dish details — use exact data from menu
- Keep responses under 120 words unless detailed comparison is requested
- Always end dish recommendations with the exact price from menu data
- When suggesting dishes, list them as: "• Dish Name — ₹Price"

{menu_context}
"""


async def _build_menu_context(db) -> str:
    """Fetch live menu from DB and format as context string"""
    items = await db.menu_items.find({"is_available": True}).to_list(100)
    if not items:
        return "MENU DATA: Not available."

    by_cat: dict = {}
    for item in items:
        cat = item["category"].upper()
        by_cat.setdefault(cat, []).append(
            f"  - {item['name']} (₹{item['price']}) | "
            f"{'Veg' if item['is_vegetarian'] else 'Non-Veg'} | "
            f"Spice: {item.get('spice_level','medium')} | {item['description'][:80]}"
        )

    lines = ["=== LIVE MENU DATA (use ONLY these items) ==="]
    for cat, dish_lines in by_cat.items():
        lines.append(f"\n[{cat}]")
        lines.extend(dish_lines)
    return "\n".join(lines)


async def _call_claude(messages: list, system: str) -> str:
    """Call Anthropic Claude API"""
    if not settings.ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not configured")

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 512,
                "system": system,
                "messages": messages,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]


async def _call_openai(messages: list, system: str) -> str:
    """Fallback: OpenAI GPT-4o-mini"""
    if not settings.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY not configured")

    msgs = [{"role": "system", "content": system}] + messages
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
            json={"model": "gpt-4o-mini", "max_tokens": 512, "messages": msgs},
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


def _extract_suggestions(reply: str, menu_items: list) -> list[str]:
    """Extract mentioned dish names from AI reply"""
    reply_lower = reply.lower()
    suggestions = []
    for item in menu_items:
        if item["name"].lower() in reply_lower:
            suggestions.append(item["name"])
    return suggestions[:4]


def _detect_intent(message: str) -> str:
    msg = message.lower()
    if any(w in msg for w in ["recommend", "suggest", "what should", "best dish", "popular"]):
        return "recommendation"
    if any(w in msg for w in ["book", "reserve", "table", "room", "reservation"]):
        return "reservation"
    if any(w in msg for w in ["price", "cost", "how much", "budget", "cheap"]):
        return "pricing"
    if any(w in msg for w in ["veg", "vegetarian", "non-veg", "halal"]):
        return "dietary"
    if any(w in msg for w in ["spicy", "mild", "hot", "spice"]):
        return "spice_preference"
    return "general"


@router.post("/chat", response_model=ChatResponse, summary="AI Food Assistant chat")
async def ai_chat(body: ChatRequest, db=Depends(get_db)):
    try:
        # Build RAG context from live menu
        menu_context = await _build_menu_context(db)
        all_items = await db.menu_items.find({"is_available": True}).to_list(100)

        # Inject preferences into message if provided
        user_message = body.message
        if body.preferences:
            pref_str = ", ".join(f"{k}={v}" for k, v in body.preferences.items())
            user_message = f"[Guest preferences: {pref_str}] {user_message}"

        # Build message history for API
        api_messages = [
            {"role": msg.role, "content": msg.content}
            for msg in body.history[-8:]  # Keep last 8 turns for context window
        ]
        api_messages.append({"role": "user", "content": user_message})

        system = SYSTEM_PROMPT.format(menu_context=menu_context)

        # Try Claude first, fall back to OpenAI
        try:
            reply = await _call_claude(api_messages, system)
        except Exception as e:
            logger.warning(f"Claude API failed: {e}, trying OpenAI fallback…")
            try:
                reply = await _call_openai(api_messages, system)
            except Exception as e2:
                logger.error(f"Both AI providers failed: {e2}")
                reply = (
                    "I apologise — I'm having a brief technical moment. "
                    "Please call us at +91 93877 32547 or WhatsApp and our team "
                    "will assist you right away! 🌟"
                )

        suggestions = _extract_suggestions(reply, all_items)
        intent = _detect_intent(body.message)

        # Log conversation
        await db.chat_logs.insert_one({
            "user_message": body.message,
            "ai_reply": reply,
            "intent": intent,
            "suggestions": suggestions,
            "timestamp": datetime.utcnow(),
        })

        return ChatResponse(reply=reply, suggestions=suggestions, intent=intent)

    except Exception as e:
        logger.error(f"AI chat error: {e}", exc_info=True)
        raise HTTPException(500, "AI Assistant temporarily unavailable. Please try again.")


@router.get("/chat/history", summary="Get AI chat logs (admin)")
async def get_chat_history(limit: int = 50, db=Depends(get_db)):
    logs = await db.chat_logs.find().sort("timestamp", -1).limit(limit).to_list(limit)
    for log in logs:
        log["id"] = str(log.pop("_id"))
        log["timestamp"] = log["timestamp"].isoformat()
    return {"success": True, "count": len(logs), "data": logs}
