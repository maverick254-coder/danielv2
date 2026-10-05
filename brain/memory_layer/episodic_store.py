"""
Enhanced Episodic Store: Time-indexed event memory with quality control,
windowing, and atomic persistence.
"""

import json
import os
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

DEFAULT_PATH = os.path.join("memory", "episodic.json")
os.makedirs(os.path.dirname(DEFAULT_PATH), exist_ok=True)


class EpisodicStore:
    """
    Time-indexed episodic memory with:
    - Timestamp tracking
    - Quality filtering
    - Sliding window queries
    - Atomic persistence
    """

    def __init__(self, path: str = DEFAULT_PATH, max_items: int = 500):
        self.path = path
        self.max_items = max_items

        if not os.path.exists(self.path):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([], f)

    def _load(self) -> List[Dict[str, Any]]:
        """Load with corruption recovery."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if not isinstance(data, list):
                    logger.warning("Episodic store corrupted (not list), resetting")
                    return []
                return data
        except json.JSONDecodeError as e:
            logger.warning("Episodic store JSON corrupted, attempting recovery: %s", e)
            # Try to parse line-by-line for recovery
            try:
                recovered = []
                with open(self.path, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip().startswith("{"):
                            try:
                                recovered.append(json.loads(line))
                            except:
                                pass
                if recovered:
                    logger.info("Recovered %d entries from corrupted file", len(recovered))
                    return recovered
            except:
                pass
            return []
        except Exception as e:
            logger.error("Failed to load episodic store: %s", e)
            return []

    def _save(self, data: List[Dict[str, Any]], atomic: bool = True) -> bool:
        """Save with atomic writes."""
        try:
            # Trim to max size, keeping most recent
            trimmed = data[-self.max_items :]

            if atomic:
                # Write to temp first
                temp_path = self.path + ".tmp"
                with open(temp_path, "w", encoding="utf-8") as f:
                    json.dump(trimmed, f, indent=2, ensure_ascii=False)

                # Atomic rename
                if os.path.exists(self.path):
                    os.remove(self.path)
                os.rename(temp_path, self.path)
            else:
                # Direct write
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(trimmed, f, indent=2, ensure_ascii=False)

            logger.debug("Episodic store saved (%d entries)", len(trimmed))
            return True
        except Exception as e:
            logger.error("Failed to save episodic store: %s", e)
            return False

    def _validate_entry(self, text: str) -> Tuple[bool, str]:
        """Validate entry quality."""
        text_clean = text.strip()

        if not text_clean:
            return False, "Empty text"

        if len(text_clean) < 3:
            return False, "Too short"

        if any(marker in text_clean for marker in ["Error:", "Traceback", "===", "DEBUG:"]):
            return False, "Debug/error output"

        return True, "Valid"

    def add_event(self, text: str) -> bool:
        """
        Add timestamped event.
        
        Returns:
            True if added, False if rejected for quality reasons.
        """
        valid, reason = self._validate_entry(text)
        if not valid:
            logger.debug("Rejected episodic entry: %s (%s)", text[:50], reason)
            return False

        try:
            data = self._load()
            entry = {"timestamp": time.time(), "iso_time": datetime.now().isoformat(), "text": text.strip()}

            data.append(entry)
            self._save(data)
            logger.debug("Added episodic event: %s", text[:60])
            return True
        except Exception as e:
            logger.error("Failed to add event: %s", e)
            return False

    def add_memory(self, text: str) -> bool:
        """Compatibility alias."""
        return self.add_event(text)

    def fetch_recent_memories(self, limit: int = 8) -> List[str]:
        """Fetch most recent memories as text only."""
        data = self._load()
        if not data:
            return []

        recent = data[-limit:]
        return [m.get("text", "") for m in recent if m.get("text")]

    def fetch_recent_with_timestamps(self, limit: int = 8) -> List[Dict[str, Any]]:
        """Fetch most recent memories with metadata."""
        data = self._load()
        if not data:
            return []

        return data[-limit:]

    def fetch_time_window(self, seconds: int = 3600) -> List[Dict[str, Any]]:
        """
        Fetch events within last N seconds.
        Useful for recent context windows.
        """
        data = self._load()
        if not data:
            return []

        now = time.time()
        threshold = now - seconds
        return [m for m in data if m.get("timestamp", 0) >= threshold]

    def fetch_time_window_text(self, seconds: int = 3600) -> List[str]:
        """Fetch event texts within last N seconds."""
        events = self.fetch_time_window(seconds)
        return [e.get("text", "") for e in events if e.get("text")]

    def search_by_keyword(self, keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search recent memories by keyword."""
        data = self._load()
        keyword_lower = keyword.lower()

        matches = [m for m in data if keyword_lower in m.get("text", "").lower()]
        return matches[-limit:]

    def get_memory_count(self) -> int:
        """Get total number of stored events."""
        data = self._load()
        return len(data)

    def get_memory_stats(self) -> Dict[str, Any]:
        """Get statistics about stored memories."""
        data = self._load()

        if not data:
            return {"total": 0, "earliest": None, "latest": None, "avg_length": 0}

        timestamps = [m.get("timestamp", 0) for m in data]
        texts = [m.get("text", "") for m in data]

        return {
            "total": len(data),
            "earliest": datetime.fromtimestamp(min(timestamps)).isoformat(),
            "latest": datetime.fromtimestamp(max(timestamps)).isoformat(),
            "avg_length": sum(len(t) for t in texts) / len(texts) if texts else 0,
            "oldest_age_hours": (time.time() - min(timestamps)) / 3600 if timestamps else 0,
        }

    def clear(self) -> bool:
        """Clear all episodic memories."""
        try:
            self._save([])
            logger.warning("Episodic store cleared")
            return True
        except Exception as e:
            logger.error("Failed to clear episodic store: %s", e)
            return False

    def export_json(self, path: str) -> bool:
        """Export memories to JSON file for backup/analysis."""
        try:
            data = self._load()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info("Exported %d memories to %s", len(data), path)
            return True
        except Exception as e:
            logger.error("Failed to export episodic store: %s", e)
            return False

    def import_json(self, path: str, merge: bool = True) -> Tuple[bool, int]:
        """
        Import memories from JSON file.
        
        Args:
            path: Path to JSON file
            merge: If True, merge with existing; if False, replace
        
        Returns:
            (success, count_imported)
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                imported = json.load(f)

            if not isinstance(imported, list):
                logger.error("Import file is not a list")
                return False, 0

            current = self._load() if merge else []
            current.extend(imported)

            self._save(current)
            logger.info("Imported %d memories from %s", len(imported), path)
            return True, len(imported)
        except Exception as e:
            logger.error("Failed to import episodic store: %s", e)
            return False, 0
