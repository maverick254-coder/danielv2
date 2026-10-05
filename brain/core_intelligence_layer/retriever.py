# brain/retriever.py
"""
Compatibility/adapter layer for memory:
 - exposes functions: index_documents, add_memory, recall, fetch_recent_memories
 - exposes class MemoryRetriever (used by orchestrator) with .recall(query)
This wraps the lower-level stores in brain.memory_layer.*
"""

import json
import logging
import re
import subprocess
from typing import List, Any, Dict, Optional, Tuple

from backend.config_layer import settings as config
from brain.memory_layer.episodic_store import EpisodicStore
from brain.memory_layer.semantic_store import SemanticStore
from brain.memory_layer.user_profile import load_profile


logger = logging.getLogger(__name__)


# initialize
episodic = EpisodicStore()
semantic = SemanticStore()


def _normalize_sentiment(label: str) -> str:
    text = str(label or "").strip().lower()
    match = re.search(r"\b(neutral|positive|frustrated|urgent)\b", text)
    return match.group(1) if match else "neutral"


def _extract_existing_tag(text: str) -> Tuple[str, str]:
    match = re.match(r"^\[(neutral|positive|frustrated|urgent)\]\s*(.*)$", text.strip(), flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return "", text.strip()
    return _normalize_sentiment(match.group(1)), match.group(2).strip()


def _classify_sentiment(text: str) -> str:
    prompt = (
        "Classify the user's sentiment for this memory as one word only: neutral, positive, frustrated, or urgent. "
        f"Memory: {text.strip()}"
    )
    try:
        proc = subprocess.Popen(
            ["ollama", "run", config.CHAT_MODEL],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stdout, stderr = proc.communicate(input=prompt.encode("utf-8"), timeout=8)
        if proc.returncode != 0:
            logger.debug(
                "Sentiment classification failed: %s",
                stderr.decode("utf-8", errors="replace") if stderr else "",
            )
            return "neutral"
        raw = stdout.decode("utf-8", errors="replace") if isinstance(stdout, (bytes, bytearray)) else str(stdout)
        return _normalize_sentiment(raw)
    except Exception:
        logger.debug("Sentiment classification unavailable", exc_info=True)
        return "neutral"


def _render_profile_topics(profile: Dict[str, Any]) -> str:
    topics = []
    for item in profile.get("recurring_topics", []) or []:
        if isinstance(item, dict):
            topic = str(item.get("topic", "")).strip()
            if not topic:
                continue
            count = item.get("count")
            if count:
                topics.append(f"{topic} ({count})")
            else:
                topics.append(topic)
        elif isinstance(item, str) and item.strip():
            topics.append(item.strip())
    return ", ".join(topics) if topics else "None"


def _render_profile_block(profile: Optional[Dict[str, Any]] = None) -> str:
    profile = profile or load_profile()
    preferences = profile.get("preferences", {}) if isinstance(profile.get("preferences"), dict) else {}
    emotional_flags = profile.get("emotional_flags", []) if isinstance(profile.get("emotional_flags"), list) else []
    sections = [
        "[User Profile]",
        f"Name: {profile.get('name') or 'Unknown'}",
        f"Preferences: {json.dumps(preferences, ensure_ascii=False)}" if preferences else "Preferences: {}",
        f"Emotional flags: {', '.join(str(flag) for flag in emotional_flags) if emotional_flags else 'None'}",
        f"Recurring topics: {_render_profile_topics(profile)}",
    ]
    return "\n".join(sections)


def _render_recent_context(recent_memories: List[str]) -> str:
    lines = ["[Recent Context]"]
    if not recent_memories:
        lines.append("None")
        return "\n".join(lines)

    for entry in recent_memories:
        sentiment, body = _extract_existing_tag(entry)
        if sentiment:
            lines.append(f"- [{sentiment}] {body}")
        else:
            lines.append(f"- {body}")
    return "\n".join(lines)


def _render_relevant_memory(query: str, top_k: int = 5) -> str:
    hits = recall(query, top_k=top_k)
    lines = ["[Relevant Memory]"]
    if not hits:
        lines.append("None")
        return "\n".join(lines)

    for entry in hits:
        sentiment, body = _extract_existing_tag(entry)
        if sentiment:
            lines.append(f"- [{sentiment}] {body}")
        else:
            lines.append(f"- {body}")
    return "\n".join(lines)


# --- functional API (keeps old code working) ---
def index_documents(texts: List[str]):
    for t in texts:
        semantic.add(t)


def add_memory(text: str):
    # store in episodic + semantic
    text_clean = text.strip()
    if not text_clean:
        return
    sentiment = _classify_sentiment(text_clean)
    enriched_text = f"[{sentiment}] {text_clean}"
    episodic.add_event(enriched_text)
    semantic.add(enriched_text)


def fetch_recent_memories(limit: int = 8) -> List[str]:
    return episodic.fetch_recent_memories(limit=limit)


def recall(query: str, top_k: int = 5) -> List[str]:
    """
    Return semantic matches as a list of strings (not a concatenated blob).
    Legacy callers that expect a string can still join() the list.
    """
    if top_k <= 0:
        return []
    results = semantic.search(query, k=top_k)
    # semantic.search returns List[Tuple[str, float]], extract just the text
    return [text for text, score in results]


# --- class API expected by orchestrator ---
class Doc:
    def __init__(self, text: str):
        self.page_content = text


class MemoryRetriever:
    def __init__(self):
        # nothing heavy here; stores are singletons above
        pass

    def recall(self, query: str, top_k: int = 5) -> List[Doc]:
        hits = recall(query, top_k=top_k)
        return [Doc(t) for t in hits]

    def build_context_block(self, query: str, user_profile: Optional[Dict[str, Any]] = None, recent_limit: int = 3, top_k: int = 5) -> str:
        profile_block = _render_profile_block(user_profile)
        recent_block = _render_recent_context(fetch_recent_memories(limit=recent_limit))
        memory_block = _render_relevant_memory(query, top_k=top_k)
        return "\n\n".join([profile_block, recent_block, memory_block])
