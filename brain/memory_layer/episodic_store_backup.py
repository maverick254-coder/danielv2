# brain/memory/episodic_store.py
import json
import os
import time
from typing import List

DEFAULT_PATH = os.path.join("memory", "episodic.json")
os.makedirs(os.path.dirname(DEFAULT_PATH), exist_ok=True)

class EpisodicStore:
    def __init__(self, path: str = DEFAULT_PATH, max_items: int = 500):
        self.path = path
        self.max_items = max_items
        if not os.path.exists(self.path):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([], f)

    def _load(self) -> List[dict]:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self, data: List[dict]):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data[-self.max_items:], f, indent=2, ensure_ascii=False)

    # New name used by orchestrator/main (keeps intent clear)
    def add_event(self, text: str):
        data = self._load()
        data.append({"time": time.time(), "text": text.strip()})
        self._save(data)

    # Old name kept for compatibility
    def add_memory(self, text: str):
        return self.add_event(text)

    def fetch_recent_memories(self, limit: int = 8):
        data = self._load()
        return [m.get("text", "") for m in data[-limit:]]
