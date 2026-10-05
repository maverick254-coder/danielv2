"""Daily morning briefing scheduler for Daniel."""

import logging
import threading
import time
from datetime import datetime
from typing import Callable, Optional

from backend.config_layer import settings as config
from backend.tools_layer import system_tools as tools
from brain.memory_layer.user_profile import load_profile

logger = logging.getLogger(__name__)

_briefing_lock = threading.Lock()
_last_briefing_date: Optional[str] = None


def _today_key() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _briefing_due(now: datetime) -> bool:
    target = str(getattr(config, "MORNING_BRIEFING_TIME", "08:00") or "08:00")
    try:
        hour_str, minute_str = target.split(":", 1)
        target_hour = int(hour_str)
        target_minute = int(minute_str)
    except Exception:
        target_hour, target_minute = 8, 0

    current_minutes = now.hour * 60 + now.minute
    target_minutes = target_hour * 60 + target_minute
    return current_minutes >= target_minutes


def build_morning_briefing() -> str:
    profile = load_profile()
    location_info = tools.get_location_tool()
    location = location_info.get("city") or location_info.get("region") or location_info.get("country") or "your area"
    weather = tools.get_weather_tool(location)

    greeting_name = profile.get("name") or ""
    greeting = f"Good morning{', ' + greeting_name if greeting_name else ''}."

    if "error" not in weather:
        weather_line = (
            f"Weather for {weather.get('location', location)}: {weather.get('temperature_c', '?')}°C, "
            f"{weather.get('condition', 'unknown')}."
        )
    else:
        weather_line = "Weather check unavailable right now."

    recurring_topics = []
    for item in profile.get("recurring_topics", []) or []:
        if isinstance(item, dict) and item.get("surface_in_next_session"):
            topic = str(item.get("topic", "")).strip()
            if topic:
                recurring_topics.append(topic)

    reminder_line = ""
    try:
        reminders = tools.list_reminders_tool()
        if isinstance(reminders, dict) and reminders.get("count"):
            reminder_line = f"You have {reminders.get('count')} reminder(s) due today."
    except Exception:
        reminder_line = ""

    topic_line = (
        f"You've been thinking about {', '.join(recurring_topics)} lately."
        if recurring_topics
        else ""
    )

    closing = "Nothing dramatic yet. A sensible start, which is rare enough to note."
    parts = [greeting, weather_line]
    if reminder_line:
        parts.append(reminder_line)
    if topic_line:
        parts.append(topic_line)
    parts.append(closing)
    return " ".join(part for part in parts if part).strip()


def start_morning_briefing_scheduler(on_briefing: Callable[[str], None], voice_enabled: bool = False) -> threading.Thread:
    def _runner():
        global _last_briefing_date
        while True:
            try:
                now = datetime.now()
                today = _today_key()
                if _briefing_due(now) and _last_briefing_date != today:
                    briefing = build_morning_briefing()
                    with _briefing_lock:
                        _last_briefing_date = today
                    on_briefing(briefing)
                    if voice_enabled:
                        try:
                            from input_output.audio_output import speak

                            speak(briefing)
                        except Exception:
                            logger.exception("Failed to speak morning briefing")
            except Exception:
                logger.exception("Morning briefing scheduler tick failed")

            time.sleep(max(5, int(getattr(config, "BRIEFING_CHECK_INTERVAL_SEC", 30))))

    thread = threading.Thread(target=_runner, daemon=True, name="DanielMorningBriefing")
    thread.start()
    return thread