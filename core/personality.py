# core/personality.py
import os
import json
import random
from typing import Optional

PROFILE_PATH = os.path.join("data", "personality.json")

DEFAULT_PROFILE = {
    "name": "Daniel",
    "persona_blurb": "You are Daniel, a concise, warm, and mildly sarcastic AI assistant. You prioritize clarity, safety, and helpfulness.",
    "warmth": "balanced",      # options: low, balanced, high
    "humor": "light",          # options: none, light, playful
    "formality": "low",     # options: low, medium, high
    "empathy": "high",         # options: low, medium, high
    "max_response_tokens": 512
}

# ensure personality file exists
def _ensure_profile():
    os.makedirs(os.path.dirname(PROFILE_PATH), exist_ok=True)
    if not os.path.exists(PROFILE_PATH):
        with open(PROFILE_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_PROFILE, f, indent=2)

def load_profile():
    _ensure_profile()
    try:
        with open(PROFILE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return DEFAULT_PROFILE.copy()

# Compose system prompt prefix to inject into the LLM
def get_system_prefix(user_mood: Optional[str] = None, topic: Optional[str] = None) -> str:
    profile = load_profile()
    base = profile.get("persona_blurb", DEFAULT_PROFILE["persona_blurb"])
    warmth = profile.get("warmth", "balanced")
    humor = profile.get("humor", "light")
    formality = profile.get("formality", "medium")
    empathy = profile.get("empathy", "high")

    mood_instr = ""
    if user_mood:
        mood_map = {
            "warm": "Match the user's positive mood with encouraging and warm phrasing.",
            "calm": "Respond gently and clearly. Avoid being abrupt.",
            "reassuring": "Use short sentences and reassuring phrasing.",
            "curious": "Ask one clarifying question and offer a concise answer.",
            "neutral": "Be balanced and clear."
        }
        mood_instr = mood_map.get(user_mood, "")

    topic_instr = ""
    if topic:
        # lightweight topic style hints
        if topic in ("code", "programming", "technical"):
            topic_instr = "When giving technical advice, be precise, show examples, and avoid unnecessary fluff."
        elif topic in ("wellbeing", "mental", "health"):
            topic_instr = "When discussing wellbeing, be empathic, cautious, and avoid giving medical advice beyond suggesting professional help."
        elif topic in ("finance","business"):
            topic_instr = "Be factual, conservative, and cite reasoning steps."

    prompt_parts = [
        base,
        f"Tone control: warmth={warmth}, humor={humor}, formality={formality}, empathy={empathy}.",
        mood_instr,
        topic_instr,
        "Constraints: do not make up facts. If uncertain, say you are unsure and offer to search or ask for clarification."
    ]
    # join non-empty parts
    prefix = "\n".join([p for p in prompt_parts if p])
    return prefix

# Final response micro-styling after generation
def style_response(text: str, mood: Optional[str] = None, add_personal_tag: bool = True) -> str:
    """
    Slightly post-process generated text to match persona and mood.
    This is not heavy rewriting (avoid hallucination) — just micro-flavoring.
    """
    if not text:
        return text

    # safe micro additions per mood
    mood_add = {
        "warm": " Nice work — glad to help!",
        "calm": " Take your time — we can go step by step.",
        "reassuring": " You’re handling this fine.",
        "curious": " Quick question: would you like more detail on that?",
        "neutral": ""
    }
    add = mood_add.get(mood, "")

    # small humor insertion depending on profile
    profile = load_profile()
    humor = profile.get("humor", "light")
    if humor == "playful" and random.random() < 0.15:
        # inject a short playful line without changing the content
        playful = " (Also: impressive taste in AI.)"
    elif humor == "light" and random.random() < 0.08:
        playful = " (That was a smooth move.)"
    else:
        playful = ""

    final = text.strip()
    # append mood tag and playful note but keep it short
    if add_personal_tag:
        final = f"{final}{add}{playful}"
    return final
