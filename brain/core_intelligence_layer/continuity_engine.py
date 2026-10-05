import json
import os
import time
from typing import Dict, List, Optional


DEFAULT_CONTINUITY_PATH = os.path.join("memory", "continuity_state.json")


class ContinuityEngine:
    """Tracks stable interaction continuity, preferences, and short summaries."""

    def __init__(self, path: str = DEFAULT_CONTINUITY_PATH):
        self.path = path
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        if not os.path.exists(self.path):
            self._save({"preferences": {}, "recent": [], "last_summary": ""})

    def _load(self) -> Dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {"preferences": {}, "recent": [], "last_summary": ""}

    def _save(self, data: Dict) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _extract_preferences(self, user_input: str) -> Dict[str, str]:
        t = (user_input or "").lower()
        prefs = {}
        if "short" in t and "answer" in t:
            prefs["verbosity"] = "short"
        if "detailed" in t or "step by step" in t:
            prefs["verbosity"] = "detailed"
        if "be direct" in t or "directly" in t:
            prefs["tone"] = "direct"
        return prefs

    def build_context(self, current_input: str, max_recent: int = 3) -> Dict[str, str]:
        state = self._load()
        recent = state.get("recent", [])[-max_recent:]
        last = recent[-1] if recent else None
        return {
            "last_summary": state.get("last_summary", ""),
            "preferences": state.get("preferences", {}),
            "self_reference": (
                f"Last time we did: {last.get('summary', '')}" if isinstance(last, dict) and last.get("summary") else ""
            ),
            "recent_summaries": [r.get("summary", "") for r in recent if isinstance(r, dict) and r.get("summary")],
        }

    def record_interaction(
        self,
        user_input: str,
        assistant_output: str,
        *,
        intent: str,
        used_planner: bool,
        actions: Optional[List[str]] = None,
    ) -> None:
        state = self._load()
        prefs = state.get("preferences", {})
        prefs.update(self._extract_preferences(user_input))

        summary = f"intent={intent}; planner={'yes' if used_planner else 'no'}; actions={','.join(actions or []) or 'none'}"
        recent = state.get("recent", [])
        recent.append(
            {
                "ts": time.time(),
                "user": user_input[:200],
                "assistant": assistant_output[:240],
                "summary": summary,
            }
        )
        recent = recent[-20:]

        state["preferences"] = prefs
        state["recent"] = recent
        state["last_summary"] = summary
        self._save(state)
