"""Persistent user profile storage for Daniel."""

import json
import logging
import os
import re
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from backend.config_layer import settings as config

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
PROFILE_PATH = os.path.join(PROJECT_ROOT, "data", "user_profile.json")
DEFAULT_PROFILE: Dict[str, Any] = {
    "name": "",
    "preferences": {},
    "emotional_flags": [],
    "recurring_topics": [],
    "topic_counts": {},
    "last_updated": None,
}


def _now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _ensure_profile_file() -> None:
    os.makedirs(os.path.dirname(PROFILE_PATH), exist_ok=True)
    if not os.path.exists(PROFILE_PATH):
        profile = dict(DEFAULT_PROFILE)
        profile["last_updated"] = _now_iso()
        with open(PROFILE_PATH, "w", encoding="utf-8") as f:
            json.dump(profile, f, indent=2, ensure_ascii=False)


def _load_raw_profile() -> Dict[str, Any]:
    _ensure_profile_file()
    try:
        with open(PROFILE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else dict(DEFAULT_PROFILE)
    except Exception:
        logger.exception("Failed to load user profile; using defaults")
        return dict(DEFAULT_PROFILE)


def _normalize_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(DEFAULT_PROFILE)
    normalized.update({k: v for k, v in profile.items() if k in normalized or k == "topic_counts"})

    if not isinstance(normalized.get("preferences"), dict):
        normalized["preferences"] = {}
    if not isinstance(normalized.get("emotional_flags"), list):
        normalized["emotional_flags"] = []
    if not isinstance(normalized.get("recurring_topics"), list):
        normalized["recurring_topics"] = []
    if not isinstance(normalized.get("topic_counts"), dict):
        normalized["topic_counts"] = {}

    recurring_topics: List[Dict[str, Any]] = []
    for item in normalized["recurring_topics"]:
        if isinstance(item, dict):
            topic = str(item.get("topic", "")).strip()
            if not topic:
                continue
            recurring_topics.append(
                {
                    "topic": topic,
                    "count": int(item.get("count", 0) or 0),
                    "surface_in_next_session": bool(item.get("surface_in_next_session", False)),
                }
            )
        elif isinstance(item, str) and item.strip():
            topic = item.strip()
            recurring_topics.append(
                {
                    "topic": topic,
                    "count": int(normalized["topic_counts"].get(topic.lower(), 3)),
                    "surface_in_next_session": False,
                }
            )
    normalized["recurring_topics"] = recurring_topics
    normalized["name"] = str(normalized.get("name") or "").strip()
    normalized["last_updated"] = normalized.get("last_updated") or _now_iso()
    return normalized


def _save_profile(profile: Dict[str, Any]) -> None:
    normalized = _normalize_profile(profile)
    normalized["last_updated"] = _now_iso()
    with open(PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(normalized, f, indent=2, ensure_ascii=False)


def load_profile() -> Dict[str, Any]:
    """Load the persisted user profile."""
    return _normalize_profile(_load_raw_profile())


def consume_surface_topics() -> List[str]:
    """Return topics flagged for the next session and clear the flag."""
    profile = load_profile()
    surfaced_topics: List[str] = []

    for item in profile.get("recurring_topics", []):
        if isinstance(item, dict) and item.get("surface_in_next_session"):
            topic = str(item.get("topic", "")).strip()
            if topic:
                surfaced_topics.append(topic)
            item["surface_in_next_session"] = False

    if surfaced_topics:
        _save_profile(profile)

    return surfaced_topics


def _clean_json_text(text: str) -> str:
    if not text:
        return ""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_json(text: str) -> Dict[str, Any]:
    cleaned = _clean_json_text(text)
    if not cleaned:
        return {}
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}


def _call_profile_llm(session_summary: str) -> Dict[str, Any]:
    prompt = (
        "Extract durable user profile updates from this session summary. "
        "Return strict JSON with keys name, preferences, emotional_flags, and session_topics. "
        "Use short strings only. If nothing is known, return empty arrays or objects.\n\n"
        f"Session summary: {session_summary.strip()}"
    )

    try:
        proc = subprocess.Popen(
            ["ollama", "run", config.CHAT_MODEL],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stdout, stderr = proc.communicate(input=prompt.encode("utf-8"), timeout=10)
        if proc.returncode != 0:
            logger.warning(
                "Profile extraction failed: %s",
                stderr.decode("utf-8", errors="replace") if stderr else "",
            )
            return {}
        raw = stdout.decode("utf-8", errors="replace") if isinstance(stdout, (bytes, bytearray)) else str(stdout)
        return _extract_json(raw)
    except Exception:
        logger.exception("Profile extraction LLM call failed")
        return {}


def _merge_preferences(current: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(current)
    for key, value in updates.items():
        if value is None:
            continue
        if isinstance(value, list):
            existing = merged.get(key, []) if isinstance(merged.get(key), list) else []
            combined: List[Any] = []
            for item in existing + value:
                if item not in combined:
                    combined.append(item)
            merged[key] = combined
        else:
            merged[key] = value
    return merged


def _merge_topics(profile: Dict[str, Any], session_topics: List[str]) -> None:
    topic_counts = profile.setdefault("topic_counts", {})
    recurring_by_topic = {
        str(item.get("topic", "")).strip().lower(): item
        for item in profile.get("recurring_topics", [])
        if isinstance(item, dict) and str(item.get("topic", "")).strip()
    }

    for topic in session_topics:
        topic_name = str(topic).strip()
        if not topic_name:
            continue
        key = topic_name.lower()
        topic_counts[key] = int(topic_counts.get(key, 0) or 0) + 1

        if topic_counts[key] >= 3:
            item = recurring_by_topic.get(key)
            if item:
                item["topic"] = topic_name
                item["count"] = topic_counts[key]
                item["surface_in_next_session"] = True
            else:
                profile.setdefault("recurring_topics", []).append(
                    {
                        "topic": topic_name,
                        "count": topic_counts[key],
                        "surface_in_next_session": True,
                    }
                )


def _merge_profile(current: Dict[str, Any], updates: Dict[str, Any], session_summary: str) -> Dict[str, Any]:
    profile = _normalize_profile(current)

    extracted_name = str(updates.get("name") or "").strip()
    if extracted_name and not profile.get("name"):
        profile["name"] = extracted_name

    prefs = updates.get("preferences")
    if isinstance(prefs, dict) and prefs:
        profile["preferences"] = _merge_preferences(profile.get("preferences", {}), prefs)

    emotional_flags = updates.get("emotional_flags")
    if isinstance(emotional_flags, list):
        existing_flags = profile.get("emotional_flags", [])
        for flag in emotional_flags:
            flag_text = str(flag).strip()
            if flag_text and flag_text not in existing_flags:
                existing_flags.append(flag_text)
        profile["emotional_flags"] = existing_flags

    session_topics = updates.get("session_topics")
    if isinstance(session_topics, list):
        _merge_topics(profile, [str(topic).strip() for topic in session_topics if str(topic).strip()])

    if not profile.get("name"):
        fallback_name_match = re.search(
            r"\b(?:my name is|call me)\s+([A-Za-z][A-Za-z' -]{1,40})",
            session_summary,
            flags=re.IGNORECASE,
        )
        if fallback_name_match:
            profile["name"] = fallback_name_match.group(1).strip()

    profile["last_updated"] = _now_iso()
    return profile


def update_profile(session_summary: str) -> None:
    """Update the profile from a session summary using a lightweight LLM extraction."""
    summary = (session_summary or "").strip()
    if not summary:
        return

    current = load_profile()
    updates = _call_profile_llm(summary)
    merged = _merge_profile(current, updates, summary)
    _save_profile(merged)