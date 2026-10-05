# brain/orchestrator.py

import time
import json
import logging
import threading
import re
import os
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from backend.tools_layer import system_tools as tools
from brain.core_intelligence_layer.llama3_client import get_llama3
from brain.core_intelligence_layer.llm_interface import ask_ollama
from brain.core_intelligence_layer.retriever import MemoryRetriever, recall, index_documents, fetch_recent_memories, add_memory
from brain.core_intelligence_layer.response_normalizer import ResponseNormalizer
from brain.core_intelligence_layer.cognitive_signature import CognitiveSignature
from brain.core_intelligence_layer.continuity_engine import ContinuityEngine
from brain.core_intelligence_layer.model_gateway import ModelGateway
from brain.core_intelligence_layer.output_validator import validate_response
from brain.memory_layer.episodic_store import EpisodicStore
from brain.memory_layer.user_profile import consume_surface_topics, load_profile, update_profile
from core.personality import style_response
from core.emotion import update_emotional_state
from core.personality import get_system_prefix
from backend.config_layer import settings as config

# Provider abstraction imports
from brain.providers.local_provider import LocalProvider
from brain.providers.fallback_provider import FallbackProvider
from brain.providers.base_provider import BaseProvider

logger = logging.getLogger("orchestrator")
logger.setLevel(logging.INFO)

# Import browser automation tools
try:
    from brain.integration_layer.browser_automation import (
        scrape_webpage_tool, screenshot_webpage_tool,
        fill_web_form_tool, monitor_webpage_tool
    )
    BROWSER_AVAILABLE = True
except ImportError:
    BROWSER_AVAILABLE = False
    logger.warning("Browser automation not available")

# Import email tools
try:
    from brain.integration_layer.email_integration import (
        read_emails_tool, send_email_tool,
        search_emails_tool, summarize_inbox_tool
    )
    EMAIL_AVAILABLE = True
except ImportError:
    EMAIL_AVAILABLE = False
    logger.warning("Email integration not available")

# Import knowledge graph tools
try:
    from brain.integration_layer.knowledge_graph import (
        add_knowledge_tool, query_knowledge_tool,
        find_connection_tool, knowledge_stats_tool
    )
    KNOWLEDGE_GRAPH_AVAILABLE = True
except ImportError:
    KNOWLEDGE_GRAPH_AVAILABLE = False
    logger.warning("Knowledge graph not available")

logger = logging.getLogger("orchestrator")
logger.setLevel(logging.INFO)

# --- CONFIG: from config.py ---
DRY_RUN = config.DRY_RUN
PLANNER_ENABLED = config.PLANNER_ENABLED
DRY_RUN = False                 # if True, planner results are logged but NOT executed
ACTION_TIMEOUTS = {
    "run_code": 5,              # seconds
    "search": 6,
    "execute_command": 10,
    "summarize": 8,
    "answer": 15,              # cap for direct LLM answer
}
TOOL_RESULT_SUMMARY_THRESHOLD = 200   # chars, above this we'll auto-summarize tool outputs
LLM_TIMEOUT_DEFAULT = 20
SUMMARY_CACHE_TTL_SEC = 180
SUMMARY_CACHE_MAX = 150
_summary_cache: "OrderedDict[str, tuple[str, float]]" = OrderedDict()
# ----------------------------
PERSONALITY_BRIEF_PATH = os.path.join(os.path.dirname(__file__), "personality.md")


def _summary_cache_get(key: str) -> Optional[str]:
    entry = _summary_cache.get(key)
    if not entry:
        return None
    value, ts = entry
    if time.time() - ts > SUMMARY_CACHE_TTL_SEC:
        try:
            del _summary_cache[key]
        except Exception:
            pass
        return None
    return value


def _summary_cache_set(key: str, value: str) -> None:
    _summary_cache[key] = (value, time.time())
    _summary_cache.move_to_end(key)
    while len(_summary_cache) > SUMMARY_CACHE_MAX:
        _summary_cache.popitem(last=False)


def _needs_planning(message: str) -> bool:
    """Route to planning only for explicit multi-step, reminder, or chained-tool requests."""
    if not message:
        return False
    
    msg = message.lower().strip()

    explicit_multi_step_patterns = [
        r"\bplan\b",
        r"\bfigure out\b",
        r"\bresearch and then\b",
        r"\bstep by step\b",
        r"\bstep-by-step\b",
    ]
    scheduling_patterns = [
        r"\bremind(?:er)?\b",
        r"\bschedule\b",
        r"\bcalendar\b",
        r"\bset a reminder\b",
        r"\bbook\b.*\bmeeting\b",
        r"\bappointment\b",
    ]
    tool_action_terms = [
        "search", "summarize", "analyze", "compare", "write", "create", "send",
        "run", "calculate", "extract", "check", "open", "review", "plan", "research",
        "fix", "debug", "configure", "schedule", "remind",
    ]

    if any(re.search(pattern, msg) for pattern in explicit_multi_step_patterns):
        return True
    if any(re.search(pattern, msg) for pattern in scheduling_patterns):
        return True

    matched_terms = [term for term in tool_action_terms if re.search(rf"\b{re.escape(term)}\b", msg)]
    if len(set(matched_terms)) >= 2 and any(connector in msg for connector in [" and ", " then ", " after ", " while ", " before "]):
        return True

    return False


def _load_personality_brief() -> str:
    try:
        with open(PERSONALITY_BRIEF_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        logger.exception("Failed to load personality brief")
        return "Daniel is a calm, dry, slightly formal personal assistant."


def _format_profile_block(profile: Dict[str, Any]) -> str:
    preferences = profile.get("preferences", {}) if isinstance(profile.get("preferences"), dict) else {}
    recurring_topics = profile.get("recurring_topics", []) if isinstance(profile.get("recurring_topics"), list) else []

    topic_lines = []
    for item in recurring_topics:
        if isinstance(item, dict):
            topic = str(item.get("topic", "")).strip()
            if not topic:
                continue
            count = item.get("count")
            topic_lines.append(f"{topic} ({count})" if count else topic)
        elif isinstance(item, str) and item.strip():
            topic_lines.append(item.strip())

    return "\n".join([
        "[User Profile]",
        f"Name: {profile.get('name') or 'Unknown'}",
        f"Preferences: {json.dumps(preferences, ensure_ascii=False)}" if preferences else "Preferences: {}",
        f"Recurring topics: {', '.join(topic_lines) if topic_lines else 'None'}",
    ])


def _build_system_prompt(profile: Dict[str, Any], memory_block: str) -> str:
    brief = _load_personality_brief()
    profile_block = _format_profile_block(profile)
    return "\n\n".join([
        brief,
        "RESPONSE FORMAT RULES (non-negotiable):\n- Always respond in natural spoken language.\n- Never output raw JSON, XML, code blocks, or structured data unless the user explicitly asks for it by name.\n- Tool calls and their results are internal. Never reference them directly in your response.\n- If you used a tool, speak about the result naturally: \"I found that...\" not \"{action: web_search, result: ...}\"",
        "[Runtime Instructions]\n- Surface relevant memories naturally, not as a dump at the top.\n- Flag deadlines, tasks, and repeated concerns proactively.\n- Keep responses direct and concise unless the user asks for detail.",
        profile_block,
        memory_block,
    ])


def _sanitize_for_speech(text: str) -> str:
    """Remove debug dumps, object reprs, JSON, and long memory sections before speaking."""
    if not text:
        return text
    s = str(text)

    # Remove python object reprs like: <brain.retriever.Doc object at 0x...>
    s = re.sub(r"<[A-Za-z0-9_.]+\s+object at 0x[0-9A-Fa-f]+>", "", s)

    # Remove JSON objects and arrays (both double and single quotes)
    s = re.sub(r'\{\s*"[^}]*\}', "", s, flags=re.DOTALL)
    s = re.sub(r"\{\s*'[^}]*\}", "", s, flags=re.DOTALL)
    s = re.sub(r'\[\s*[^\]]*\]', "", s, flags=re.DOTALL)

    # Remove error dict patterns like {'error': 'timeout after 6s'}
    s = re.sub(r"{\s*['\"]error['\"]:\s*['\"][^'\"]*['\"][^}]*}", "", s, flags=re.IGNORECASE)

    # Remove structured markers
    s = re.sub(r"Long-term memory context:.*?\n", "", s, flags=re.IGNORECASE|re.DOTALL)
    s = re.sub(r"Here is.*?JSON.*?plan:.*?\n", "", s, flags=re.IGNORECASE|re.DOTALL)
    s = re.sub(r"Relevant (knowledge|memory):.*?\n", "", s, flags=re.IGNORECASE|re.DOTALL)
    s = re.sub(r"Context:.*?\n", "", s, flags=re.IGNORECASE|re.DOTALL)
    s = re.sub(r"Observation:.*?\n", "", s, flags=re.IGNORECASE|re.DOTALL)
    s = re.sub(r"User:|Assistant:|Daniel:", "", s, flags=re.IGNORECASE)

    # Remove markdown code blocks
    s = re.sub(r"```[^`]*```", "", s, flags=re.DOTALL)
    s = re.sub(r"`[^`]*`", "", s)

    # Remove action plan/step markers
    s = re.sub(r"(Step|Action)\s*\d+.*?:", "", s, flags=re.IGNORECASE)

    # Collapse multiple spaces/newlines to a single space
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = s.replace("\n", " ")
    
    # Remove empty or overly short results
    if len(s) < 3:
        return ""
    
    return s

# Add a small helper to prefer concise final text (internal vs spoken)
def _select_spoken(final_candidates) -> str:
    """
    final_candidates may be:
        - plan.get('final')
        - last observation (string)
        - default assistant reply
    Prefer the shortest useful candidate for TTS (avoids dumping big objects).
    """
    if not final_candidates:
        return ""
    # ensure it's list-like
    if not isinstance(final_candidates, (list, tuple)):
        final_candidates = [final_candidates]

    # filter empties and non-strings
    strings = [str(x).strip() for x in final_candidates if x and (isinstance(x, str) or hasattr(x, "__str__"))]
    if not strings:
        return ""
    # choose concise candidate (shortest non-trivial)
    strings = [s for s in strings if len(s) > 2]
    strings.sort(key=len)
    return strings[0]



# Helper: robust JSON extraction from LLM output
def _extract_json_from_text(raw: Any) -> dict:
    """
    Try to find a JSON object inside raw text robustly.
    Returns {} on failure.
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    raw = str(raw)
    # quick direct attempt
    try:
        return json.loads(raw)
    except Exception:
        pass

    # find first { ... } balanced JSON block using simple search then fallback regex
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = raw[start:end+1]
        try:
            return json.loads(candidate)
        except Exception:
            pass

    # regex fallback: find the first {...} block (supports nested is limited)
    # use a non-greedy-ish balanced approach via regex for most LLM outputs
    try:
        match = re.search(r"\{(?:[^{}]|\{[^{}]*\})*\}", raw, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception:
        pass

    return {}

# --- Action handlers ---
def _handle_search(plan: dict, mission: str) -> Any:
    q = plan.get("query") or plan.get("text") or mission
    timeout = ACTION_TIMEOUTS.get("search", 6)
    # tools.search_tool is synchronous and simple; respect timeout by running in thread if needed
    return _call_with_timeout(tools.search_tool, (q,), {}, timeout)

def _handle_run_code(plan: dict, mission: str) -> Any:
    code = plan.get("code") or plan.get("text") or ""
    timeout = ACTION_TIMEOUTS.get("run_code", 5)
    # tools.run_code_tool already accepts timeout; prefer that interface if present
    try:
        return tools.run_code_tool(code, timeout=timeout)
    except TypeError:
        return _call_with_timeout(tools.run_code_tool, (code,), {"timeout": timeout}, timeout + 1)

def _handle_summarize(plan: dict, memories: List[str], docs: List[Any], mission: str) -> Any:
    query = plan.get("query") or mission
    summary_prompt = (
        "Summarize the following context in one or two sentences focusing on important facts.\n\n"
        f"User request: {query}\n\n"
        f"Recent memories: {memories}\n\n"
        f"Knowledge docs: {[d.page_content for d in docs] if docs else []}\n"
    )
    timeout = ACTION_TIMEOUTS.get("summarize", 8)
    return _call_with_timeout(ask_ollama, (summary_prompt,), {}, timeout)

def _handle_remember(plan: dict) -> Any:
    info = plan.get("memory") or plan.get("info") or plan.get("text")
    if not info:
        return "No memory payload provided."
    add_memory(info)
    return "Memory saved."

def _handle_recall_memory(plan: dict, retriever: MemoryRetriever) -> Any:
    q = plan.get("query", "")
    hits = retriever.recall(q)
    if not hits:
        return "Nothing found."
    return [d.page_content for d in hits]

def _handle_answer(plan: dict, mission: str) -> Any:
    q = plan.get("query") or mission
    t0 = time.time()
    result = ask_ollama(q)
    dt = (time.time() - t0) * 1000
    logger.info(f"â±ï¸  ask_ollama answer took {dt:.0f}ms")
    return result

def _handle_execute_command(plan: dict, mission: str) -> Any:
    cmd = plan.get("command") or plan.get("text") or ""
    timeout = plan.get("timeout", ACTION_TIMEOUTS.get("execute_command", 10))
    safe_mode = plan.get("safe_mode", True)
    if not cmd:
        return "No command provided."
    return tools.execute_command_tool(cmd, timeout=timeout, safe_mode=safe_mode)

def _handle_get_time(plan: dict) -> Any:
    timezone = plan.get("timezone")
    return tools.get_current_time_tool(timezone=timezone)

def _handle_get_weather(plan: dict, mission: str) -> Any:
    location = plan.get("location") or plan.get("query") or "auto"
    return tools.get_weather_tool(location)

def _handle_get_location(plan: dict) -> Any:
    return tools.get_location_tool()

def _handle_get_system_info(plan: dict) -> Any:
    return tools.get_system_info_tool()

def _handle_find_places(plan: dict, mission: str) -> Any:
    query = plan.get("query") or plan.get("place") or mission
    location = plan.get("location")
    return tools.find_places_tool(query, location)

def _handle_get_directions(plan: dict, mission: str) -> Any:
    origin = plan.get("origin") or plan.get("from")
    destination = plan.get("destination") or plan.get("to")
    mode = plan.get("mode", "driving")  # driving, walking, cycling
    if not origin or not destination:
        return {"error": "Need both origin and destination for directions"}
    return tools.get_directions_tool(origin, destination, mode)

def _handle_get_news(plan: dict, mission: str) -> Any:
    topic = plan.get("topic") or plan.get("query")
    country = plan.get("country", "us")
    return tools.get_news_tool(topic, country)

def _handle_calculate(plan: dict, mission: str) -> Any:
    expression = plan.get("expression") or plan.get("query") or mission
    return tools.calculate_tool(expression)

def _handle_delegate_agent(plan: dict, mission: str) -> Any:
    """Delegate task to a specialized agent"""
    from brain.multi_agent import delegate_to_agent
    
    task = plan.get("task") or plan.get("query") or mission
    agent_type = plan.get("agent_type") or plan.get("agent")
    context = plan.get("context")
    
    return delegate_to_agent(task, agent_type, context)

def _handle_read_file(plan: dict, mission: str) -> Any:
    filepath = plan.get("filepath") or plan.get("file") or plan.get("path")
    max_lines = plan.get("max_lines", 1000)
    if not filepath:
        return {"error": "No filepath provided"}
    return tools.read_file_tool(filepath, max_lines)

def _handle_write_file(plan: dict, mission: str) -> Any:
    filepath = plan.get("filepath") or plan.get("file") or plan.get("path")
    content = plan.get("content") or plan.get("text") or ""
    mode = plan.get("mode", "w")
    if not filepath:
        return {"error": "No filepath provided"}
    return tools.write_file_tool(filepath, content, mode)

def _handle_list_files(plan: dict, mission: str) -> Any:
    directory = plan.get("directory") or plan.get("dir") or "."
    pattern = plan.get("pattern", "*")
    return tools.list_files_tool(directory, pattern)

def _handle_analyze_file(plan: dict, mission: str) -> Any:
    filepath = plan.get("filepath") or plan.get("file") or plan.get("path")
    if not filepath:
        return {"error": "No filepath provided"}
    return tools.analyze_file_tool(filepath)

def _handle_set_reminder(plan: dict, mission: str) -> Any:
    message = plan.get("message") or plan.get("reminder") or mission
    when = plan.get("when") or plan.get("time") or "30 minutes"
    return tools.set_reminder_tool(message, when)

def _handle_list_reminders(plan: dict, mission: str) -> Any:
    return tools.list_reminders_tool()

def _handle_clear_reminder(plan: dict, mission: str) -> Any:
    reminder_id = plan.get("id") or plan.get("reminder_id")
    if not reminder_id:
        return {"error": "No reminder ID provided"}
    return tools.clear_reminder_tool(int(reminder_id))

# Browser automation handlers
def _handle_scrape_webpage(plan: dict, mission: str) -> Any:
    if not BROWSER_AVAILABLE:
        return {"error": "Browser automation not available. Run: pip install playwright && playwright install"}
    url = plan.get("url") or plan.get("webpage")
    selector = plan.get("selector")
    return scrape_webpage_tool(url, selector)

def _handle_screenshot_webpage(plan: dict, mission: str) -> Any:
    if not BROWSER_AVAILABLE:
        return {"error": "Browser automation not available"}
    url = plan.get("url") or plan.get("webpage")
    filepath = plan.get("filepath") or "screenshot.png"
    full_page = plan.get("full_page", True)
    return screenshot_webpage_tool(url, filepath, full_page)

def _handle_fill_web_form(plan: dict, mission: str) -> Any:
    if not BROWSER_AVAILABLE:
        return {"error": "Browser automation not available"}
    url = plan.get("url") or plan.get("webpage")
    fields = plan.get("fields") or {}
    submit_selector = plan.get("submit_selector")
    return fill_web_form_tool(url, fields, submit_selector)

def _handle_monitor_webpage(plan: dict, mission: str) -> Any:
    if not BROWSER_AVAILABLE:
        return {"error": "Browser automation not available"}
    url = plan.get("url") or plan.get("webpage")
    selector = plan.get("selector")
    interval = plan.get("interval") or 300
    return monitor_webpage_tool(url, selector, interval)

# Email handlers
def _handle_read_emails(plan: dict, mission: str) -> Any:
    if not EMAIL_AVAILABLE:
        return {"error": "Email integration not available. Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client"}
    max_emails = plan.get("max_emails") or plan.get("count") or 10
    query = plan.get("query") or plan.get("search") or ""
    return read_emails_tool(max_emails, query)

def _handle_send_email(plan: dict, mission: str) -> Any:
    if not EMAIL_AVAILABLE:
        return {"error": "Email integration not available"}
    to = plan.get("to") or plan.get("recipient")
    subject = plan.get("subject")
    body = plan.get("body") or plan.get("message")
    html = plan.get("html", False)
    if not to or not subject or not body:
        return {"error": "Missing required fields: to, subject, body"}
    return send_email_tool(to, subject, body, html)

def _handle_search_emails(plan: dict, mission: str) -> Any:
    if not EMAIL_AVAILABLE:
        return {"error": "Email integration not available"}
    query = plan.get("query") or mission
    max_results = plan.get("max_results") or 20
    return search_emails_tool(query, max_results)

def _handle_summarize_inbox(plan: dict, mission: str) -> Any:
    if not EMAIL_AVAILABLE:
        return {"error": "Email integration not available"}
    return summarize_inbox_tool()

# Knowledge graph handlers
def _handle_add_knowledge(plan: dict, mission: str) -> Any:
    if not KNOWLEDGE_GRAPH_AVAILABLE:
        return {"error": "Knowledge graph not available. Run: pip install networkx"}
    entity1 = plan.get("entity1") or plan.get("subject")
    relationship = plan.get("relationship") or plan.get("relation") or "relates_to"
    entity2 = plan.get("entity2") or plan.get("object")
    entity1_type = plan.get("entity1_type") or "concept"
    entity2_type = plan.get("entity2_type") or "concept"
    if not entity1 or not entity2:
        return {"error": "Missing required fields: entity1, entity2"}
    return add_knowledge_tool(entity1, relationship, entity2, entity1_type, entity2_type)

def _handle_query_knowledge(plan: dict, mission: str) -> Any:
    if not KNOWLEDGE_GRAPH_AVAILABLE:
        return {"error": "Knowledge graph not available"}
    entity = plan.get("entity") or plan.get("query")
    max_depth = plan.get("max_depth") or 1
    return query_knowledge_tool(entity, max_depth)

def _handle_find_connection(plan: dict, mission: str) -> Any:
    if not KNOWLEDGE_GRAPH_AVAILABLE:
        return {"error": "Knowledge graph not available"}
    entity1 = plan.get("entity1") or plan.get("from")
    entity2 = plan.get("entity2") or plan.get("to")
    if not entity1 or not entity2:
        return {"error": "Missing required fields: entity1, entity2"}
    return find_connection_tool(entity1, entity2)

def _handle_knowledge_stats(plan: dict, mission: str) -> Any:
    if not KNOWLEDGE_GRAPH_AVAILABLE:
        return {"error": "Knowledge graph not available"}
    return knowledge_stats_tool()

# Map actions to handlers
_ACTION_MAP = {
    "search": lambda plan, mission, **ctx: _handle_search(plan, mission),
    "run_code": lambda plan, mission, **ctx: _handle_run_code(plan, mission),
    "execute_command": lambda plan, mission, **ctx: _handle_execute_command(plan, mission),
    "get_time": lambda plan, **ctx: _handle_get_time(plan),
    "get_weather": lambda plan, mission, **ctx: _handle_get_weather(plan, mission),
    "get_location": lambda plan, **ctx: _handle_get_location(plan),
    "get_system_info": lambda plan, **ctx: _handle_get_system_info(plan),
    "find_places": lambda plan, mission, **ctx: _handle_find_places(plan, mission),
    "get_directions": lambda plan, mission, **ctx: _handle_get_directions(plan, mission),
    "get_news": lambda plan, mission, **ctx: _handle_get_news(plan, mission),
    "calculate": lambda plan, mission, **ctx: _handle_calculate(plan, mission),
    "delegate_agent": lambda plan, mission, **ctx: _handle_delegate_agent(plan, mission),
    "read_file": lambda plan, mission, **ctx: _handle_read_file(plan, mission),
    "write_file": lambda plan, mission, **ctx: _handle_write_file(plan, mission),
    "list_files": lambda plan, mission, **ctx: _handle_list_files(plan, mission),
    "analyze_file": lambda plan, mission, **ctx: _handle_analyze_file(plan, mission),
    "set_reminder": lambda plan, mission, **ctx: _handle_set_reminder(plan, mission),
    "list_reminders": lambda plan, mission, **ctx: _handle_list_reminders(plan, mission),
    "clear_reminder": lambda plan, mission, **ctx: _handle_clear_reminder(plan, mission),
    # Browser automation
    "scrape_webpage": lambda plan, mission, **ctx: _handle_scrape_webpage(plan, mission),
    "screenshot_webpage": lambda plan, mission, **ctx: _handle_screenshot_webpage(plan, mission),
    "fill_web_form": lambda plan, mission, **ctx: _handle_fill_web_form(plan, mission),
    "monitor_webpage": lambda plan, mission, **ctx: _handle_monitor_webpage(plan, mission),
    # Email integration
    "read_emails": lambda plan, mission, **ctx: _handle_read_emails(plan, mission),
    "send_email": lambda plan, mission, **ctx: _handle_send_email(plan, mission),
    "search_emails": lambda plan, mission, **ctx: _handle_search_emails(plan, mission),
    "summarize_inbox": lambda plan, mission, **ctx: _handle_summarize_inbox(plan, mission),
    # Knowledge graph
    "add_knowledge": lambda plan, mission, **ctx: _handle_add_knowledge(plan, mission),
    "query_knowledge": lambda plan, mission, **ctx: _handle_query_knowledge(plan, mission),
    "find_connection": lambda plan, mission, **ctx: _handle_find_connection(plan, mission),
    "knowledge_stats": lambda plan, mission, **ctx: _handle_knowledge_stats(plan, mission),
    # Core actions
    "summarize": lambda plan, mission, memories=None, docs=None, **ctx: _handle_summarize(plan, memories or [], docs or [], mission),
    "remember": lambda plan, **ctx: _handle_remember(plan),
    "recall_memory": lambda plan, retriever=None, **ctx: _handle_recall_memory(plan, retriever),
    "answer": lambda plan, mission, **ctx: _handle_answer(plan, mission),
    "small_talk": lambda plan, mission, **ctx: _handle_answer(plan, mission),
}

# Utility: run a callable with timeout using thread
def _call_with_timeout(fn, args=(), kwargs=None, timeout=5):
    kwargs = kwargs or {}
    result_container = {"result": None, "exception": None}
    def _target():
        try:
            result_container["result"] = fn(*args, **kwargs)
        except Exception as e:
            result_container["exception"] = e

    th = threading.Thread(target=_target, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        return {"error": f"timeout after {timeout}s"}
    if result_container["exception"]:
        return {"error": str(result_container["exception"])}
    return result_container["result"]

# Tool result summarizer (automatic)
def _maybe_summarize_tool_result(result: Any) -> Any:
    try:
        text = json.dumps(result) if not isinstance(result, str) else result
    except Exception:
        text = str(result)
    if len(text) > TOOL_RESULT_SUMMARY_THRESHOLD:
        cache_key = text[:500]
        cached = _summary_cache_get(cache_key)
        if cached:
            return cached
        # ask response model to summarize a large tool result concisely
        summ_prompt = f"Summarize this tool result in two sentences suitable for a user:\n\n{text}"
        summarized = ask_ollama(summ_prompt, use_memory=False)
        if summarized:
            _summary_cache_set(cache_key, summarized)
        return summarized
    return result


def sanitize_for_response(tool_results: list) -> str:
    """Convert raw tool outputs into plain English summaries for the final responder."""
    summaries = []
    for result in tool_results:
        if isinstance(result, dict):
            action = result.get("action", "unknown")
            if action == "web_search":
                summaries.append(f"Web search completed. Found {len(result.get('results', []))} results.")
            elif action == "file_read":
                summaries.append(f"Read file: {result.get('path', '')}.")
            elif action == "reminder_set":
                summaries.append(f"Reminder set for {result.get('time', 'the specified time')}.")
            else:
                summaries.append(f"Action '{action}' completed successfully.")
        else:
            text = str(result).strip()
            if text:
                summaries.append(text)
    return "\n".join(summaries)


def _classify_intent(message: str) -> str:
    """Deterministic intent classifier for stable routing decisions."""
    msg = (message or "").lower()
    if any(k in msg for k in ["code", "function", "script", "refactor", "debug", "bug"]):
        return "code"
    if any(k in msg for k in ["analyze", "compare", "evaluate", "investigate"]):
        return "analysis"
    if any(k in msg for k in ["plan", "strategy", "roadmap", "steps"]):
        return "planning"
    if any(k in msg for k in ["status", "health", "uptime", "metrics"]):
        return "status"
    if "?" in msg:
        return "question"
    return "general"


def _resolve_verbosity(message: str, preferences: Dict[str, Any]) -> str:
    """Deterministic verbosity selection using explicit cues and stored preferences."""
    msg = (message or "").lower()
    if "short" in msg or "brief" in msg:
        return "short"
    if "detailed" in msg or "step by step" in msg or "in depth" in msg:
        return "detailed"
    pref = (preferences or {}).get("verbosity")
    if pref in {"short", "medium", "detailed"}:
        return pref
    return "medium"


def _is_continuity_request(message: str) -> bool:
    msg = (message or "").lower()
    markers = [
        "what we just discussed",
        "recap",
        "summarize what we just",
        "summarise what we just",
        "previous direction",
        "last thing",
    ]
    return any(m in msg for m in markers)


def _needs_reminder_nudge(message: str, executed_actions: Optional[List[str]] = None) -> bool:
    msg = (message or "").lower()
    if not msg:
        return False
    if executed_actions and any(action == "set_reminder" for action in executed_actions):
        return False

    date_patterns = [
        r"\btomorrow\b",
        r"\bfriday\b",
        r"\bdeadline\b",
        r"\bdue\b",
        r"\bby\s+\w+",
        r"\btonight\b",
        r"\bthis\s+afternoon\b",
        r"\bthis\s+morning\b",
    ]
    if any(re.search(pattern, msg) for pattern in date_patterns):
        return True

    task_words = ["task", "remind", "follow up", "meeting", "appointment", "call", "submit", "finish", "send"]
    if any(word in msg for word in task_words):
        return True

    return False




import os

class Orchestrator:
    def __init__(self, provider: BaseProvider = None):
        # planner for reasoning/planning
        try:
            self.planner = get_llama3()
            logger.info("🧠 Orchestrator using DeepSeek R1 (planning) + Qwen 2.5 3B (answers)")
        except Exception as e:
            self.planner = None
            logger.warning(f"⚠️  DeepSeek planner not available ({e}); using direct Qwen mode")

        # attach memory systems
        self.episodic = EpisodicStore()
        self.retriever = MemoryRetriever()
        self.user_profile = load_profile()
        self.session_opening_topics = consume_surface_topics()
        self.session_opening_topic_used = False

        # Provider selection logic
        provider_name = os.environ.get("DANIEL_PROVIDER", "fallback").lower()
        self._provider_map = {
            "local": LocalProvider,
            "fallback": FallbackProvider,
            # "cloud": CloudProvider,  # Uncomment when implemented
        }
        if provider:
            self.provider = provider
        else:
            self.provider = self._provider_map.get(provider_name, FallbackProvider)()

        # identity hardening layers
        self.normalizer = ResponseNormalizer()
        self.signature = CognitiveSignature()
        self.continuity = ContinuityEngine()
        self.gateway = ModelGateway(provider=self.provider, planner=self.planner)

        # runtime metrics (true stats)
        self.metrics = {
            'planner_runs': 0,
            'planner_ms_total': 0.0,
            'actions_total': 0,
            'action_ms_total': 0.0,
            'last_action_ms': 0.0,
            'per_action': {
                'search': 0,
                'run_code': 0,
                'execute_command': 0,
                'summarize': 0,
                'answer': 0,
                'recall_memory': 0,
                'remember': 0,
            },
            'memory_recall_count': 0,
            'memory_recall_hits': 0,
            'memory_add_count': 0,
        }

    def set_provider(self, provider_name: str):
        """Dynamically set the active provider by name ('local', 'fallback', 'cloud')."""
        provider_name = provider_name.lower()
        if provider_name in self._provider_map:
            self.provider = self._provider_map[provider_name]()
            self.gateway.set_provider(self.provider)
            logger.info(f"Provider switched to: {provider_name}")
        else:
            logger.warning(f"Unknown provider: {provider_name}. No change made.")

    def get_provider_status(self) -> dict:
        """Return info about the current provider and available options."""
        return {
            "active": self.provider.get_name() if hasattr(self.provider, "get_name") else str(type(self.provider)),
            "available": list(self._provider_map.keys()),
        }

    def run_mission(self, user_input: str, memory_context: Optional[str] = None) -> str:
        mission = user_input.strip()
        emo = update_emotional_state(mission)
        mood = emo.get("mood", "neutral")

        if not mission:
            return ""

        # 1) Build context and continuity bundle
        memories = self.episodic.fetch_recent_memories(limit=8)
        continuity_request = _is_continuity_request(mission)
        docs = [] if continuity_request else self.retriever.recall(user_input)
        continuity = self.continuity.build_context(mission)
        self.user_profile = load_profile()
        structured_memory_block = self.retriever.build_context_block(mission, user_profile=self.user_profile)
        system_prompt = _build_system_prompt(self.user_profile, structured_memory_block)

        try:
            self.metrics['memory_recall_count'] += 1
            self.metrics['memory_recall_hits'] += len(docs or [])
        except Exception:
            pass

        context = {
            "memories": memories,
            "docs": docs,
            "external_memory": memory_context,
            "continuity": continuity,
            "continuity_request": continuity_request,
            "system_prompt": system_prompt,
            "memory_context": structured_memory_block,
        }
        logger.info("Orch: context bundle prepared with %d memories and %d docs", len(memories), len(docs))

        # 2) Deterministic decision profile (same input type -> same route)
        intent = _classify_intent(mission)
        verbosity = _resolve_verbosity(mission, continuity.get("preferences", {}))
        needs_deep_reasoning = _needs_planning(mission)
        logger.info("Decision profile | intent=%s | deep_reasoning=%s | verbosity=%s", intent, needs_deep_reasoning, verbosity)

        # 3) Plan generation via model gateway
        raw_plan: Any = ""
        plan: Dict[str, Any] = {}

        if self.planner and PLANNER_ENABLED and needs_deep_reasoning:
            try:
                logger.info(f"🧠 Complex query → DeepSeek R1 planning phase")
                t0 = time.time()
                raw_plan = self.gateway.generate_plan(mission, context)
                dt = (time.time() - t0) * 1000
                logger.info(f"⏱️  DeepSeek planning: {dt:.0f}ms")
                try:
                    self.metrics['planner_runs'] += 1
                    self.metrics['planner_ms_total'] += float(dt)
                except Exception:
                    pass
                logger.debug("DeepSeek plan: %s", str(raw_plan)[:2000])
                logger.info(f"🚀 Plan ready → Provider execution phase begins")
            except Exception:
                logger.exception("DeepSeek planning failed (Provider fallback).")
                raw_plan = ""
        else:
            if not needs_deep_reasoning:
                logger.info(f"💬 Simple query → Provider direct mode (no planning needed)")
            elif not PLANNER_ENABLED:
                logger.info("Planner disabled → Provider direct mode")
            raw_plan = {"action": "answer", "query": mission}

        # 4) Parse plan robustly
        try:
            if isinstance(raw_plan, dict):
                plan = raw_plan
            elif isinstance(raw_plan, str):
                plan = _extract_json_from_text(raw_plan)
                if not plan and raw_plan.strip() and len(raw_plan.strip()) < 1000:
                    plan = {"final": raw_plan.strip()}
        except Exception:
            plan = {}

        if "action" in plan and plan.get("action") not in _ACTION_MAP.keys() and "final" not in plan:
            plan["action"] = "answer"
            plan["query"] = plan.get("query") or plan.get("text") or mission

        # 5) Normalize plan shape
        steps = []
        if "steps" in plan:
            if isinstance(plan["steps"], list):
                steps = plan["steps"]
            else:
                steps = []
        elif plan.get("action"):
            steps = [plan]
        else:
            steps = [{"action": "answer", "query": mission}]

        observations = []
        executed_actions = []
        if DRY_RUN:
            logger.info("DRY_RUN enabled: planner output (no execution): %s", json.dumps(plan, default=str, indent=2))

        # 6) Execute plan steps
        for idx, step in enumerate(steps):
            if not isinstance(step, dict):
                step = _extract_json_from_text(step) or {"final": str(step)}
            action = step.get("action")
            executed_actions.append(action or f"step_{idx}")

            if DRY_RUN:
                observations.append({"dry_run": True, "step": step})
                continue

            if idx == 0:
                logger.info("🚀 Starting plan execution (%d steps)", len(steps))

            handler = _ACTION_MAP.get(action)
            try:
                t0 = time.time()
                if action == "answer":
                    obs = self.gateway.generate_response(
                        context={
                            "user_input": step.get("query") or step.get("text") or mission,
                            "memory_context": continuity.get("self_reference", "") if continuity_request else continuity.get("last_summary", ""),
                            "observation": "",
                            "observation_summary": sanitize_for_response(observations),
                            "system_prompt": system_prompt,
                        },
                        intent="status" if continuity_request else intent,
                        constraints=self.signature.as_constraints(
                            intent="status" if continuity_request else intent,
                            verbosity=verbosity,
                        ),
                    )
                elif handler:
                    if action == "recall_memory":
                        obs = handler(step, mission=mission, retriever=self.retriever)
                    elif action == "summarize":
                        obs = handler(step, mission=mission, memories=memories, docs=docs)
                    else:
                        obs = handler(step, mission=mission)
                else:
                    obs = self.gateway.generate_response(
                        context={
                            "user_input": step.get("query") or step.get("text") or mission,
                            "memory_context": continuity.get("last_summary", ""),
                            "observation": "",
                            "observation_summary": sanitize_for_response(observations),
                            "system_prompt": system_prompt,
                        },
                        intent=intent,
                        constraints=self.signature.as_constraints(intent=intent, verbosity=verbosity),
                    )
                dt = (time.time() - t0) * 1000
                logger.info(f"⏱️  Provider {action or 'answer'}: {dt:.0f}ms")
                try:
                    self.metrics['actions_total'] += 1
                    self.metrics['action_ms_total'] += float(dt)
                    self.metrics['last_action_ms'] = float(dt)
                    akey = (action or 'answer')
                    if akey in self.metrics['per_action']:
                        self.metrics['per_action'][akey] += 1
                    # Track memory adds on successful remember
                    if akey == 'remember':
                        if not (isinstance(obs, dict) and 'error' in obs):
                            self.metrics['memory_add_count'] += 1
                except Exception:
                    pass
            except Exception as e:
                logger.exception("Action execution failed on step %d", idx)
                obs = {"error": f"action {action} failed: {e}"}

            # Summarize if big
            obs = _maybe_summarize_tool_result(obs)
            observations.append(obs)

        # 7) Build candidate response
        final_text = plan.get("final")
        if not final_text and observations:
            last_step = steps[-1] if steps else {}
            final_text = last_step.get("final")

        # Determine assistant_thoughts (internal) and assistant_spoken candidate (what to say)
        assistant_thoughts = plan.get("final") or None

        # Extract clean observation text for candidate selection
        last_obs = None
        if observations:
            try:
                last_item = observations[-1]
                # If it's a dict with error, extract the error message
                if isinstance(last_item, dict):
                    if "error" in last_item:
                        last_obs = last_item["error"]
                    elif "result" in last_item:
                        last_obs = str(last_item["result"])[:300]
                    else:
                        last_obs = None
                else:
                    last_obs = str(last_item)[:300]
            except Exception:
                last_obs = None

        assistant_spoken_candidate = _select_spoken([assistant_thoughts, last_obs, final_text])

        assistant_spoken_clean = ""
        # If we already have a good candidate, sanitize & use it
        if assistant_spoken_candidate:
            assistant_spoken_clean = _sanitize_for_speech(assistant_spoken_candidate)
            if len(assistant_spoken_clean) < 3 and final_text:
                # Fallback to final_text if sanitization removed too much
                assistant_spoken_clean = _sanitize_for_speech(final_text)
  
        MAX_SPOKEN_CHARS = 250

        if assistant_spoken_clean and len(assistant_spoken_clean) > MAX_SPOKEN_CHARS:
            short_prompt = f"Shorten for voice (single sentence): {assistant_spoken_clean}"
            short = _call_with_timeout(ask_ollama, (short_prompt,), {}, 3)
            if isinstance(short, dict) and "error" in short:
                assistant_spoken_clean = assistant_spoken_clean[:MAX_SPOKEN_CHARS] + "..."
            else:
                assistant_spoken_clean = (short if isinstance(short, str) else str(short))[:MAX_SPOKEN_CHARS]

        # If nothing suitable, synthesize through model gateway
        if not assistant_spoken_clean:
            system_style = get_system_prefix(user_mood=mood)
            prompt_parts = [system_style, f"User: {mission}", ""]
            if continuity_request and continuity.get("self_reference"):
                prompt_parts.append("Continuity anchor:")
                prompt_parts.append(str(continuity.get("self_reference")))
                prompt_parts.append("")
            if memories:
                prompt_parts.append("Context:")
                prompt_parts.append(str(memories[-1]))
                prompt_parts.append("")
            if docs:
                prompt_parts.append("Relevant knowledge:")
                prompt_parts.append(str(docs[0].page_content))
                prompt_parts.append("")
            if observations:
                obs_summary = sanitize_for_response(observations)
                if obs_summary:
                    prompt_parts.append("Observation:")
                    prompt_parts.append(str(obs_summary))
                    prompt_parts.append("")
            if memory_context:
                prompt_parts.append("Long-term memory context:")
                prompt_parts.append(str(memory_context))

            constructed_prompt = "\n".join([str(p) for p in prompt_parts if p])
            try:
                logger.info(f"📢  Provider synthesizing final response")
                assistant_spoken_clean = _sanitize_for_speech(
                    self.gateway.generate_response(
                        context={
                            "user_input": mission,
                            "memory_context": continuity.get("self_reference", ""),
                            "observation": observation_summary,
                            "prompt": constructed_prompt,
                            "system_prompt": system_prompt,
                        },
                        intent=intent,
                        constraints=self.signature.as_constraints(intent=intent, verbosity=verbosity),
                    )
                )
            except Exception:
                assistant_spoken_clean = ""

        # 8) Apply response normalization layer + cognitive signature
        normalized = self.normalizer.normalize(
            assistant_spoken_clean,
            intent=intent,
            verbosity=verbosity,
            cognitive_signature=self.signature.prefix_for_intent(intent),
        )

        _, normalized = validate_response(normalized, user_requested_code=False)

        # 9) Persist continuity and memory
        try:
            safe_thoughts = str(assistant_thoughts or "")
            if len(safe_thoughts) > 800:
                safe_thoughts = safe_thoughts[:800] + " ...[truncated]"
            self.episodic.add_event(f"User: {mission} | Assistant_thoughts: {safe_thoughts} | Assistant_spoken: {normalized}")
            update_profile(f"User: {mission}\nAssistant: {normalized}\nNotes: {safe_thoughts}")

            self.continuity.record_interaction(
                mission,
                normalized,
                intent=intent,
                used_planner=bool(self.planner and PLANNER_ENABLED and needs_deep_reasoning),
                actions=executed_actions,
            )
        except Exception:
            logger.exception("Failed to save episodic memory")

        if normalized:
            parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", normalized) if p.strip()]
            deduplicated = []
            seen = set()
            for part in parts:
                key = re.sub(r"\W+", "", part.lower())
                if key and key not in seen:
                    seen.add(key)
                    deduplicated.append(part)
            normalized = " ".join(deduplicated)

        final_return = style_response(normalized, mood=mood)

        if self.session_opening_topics and not self.session_opening_topic_used:
            opener = f"You've been thinking about {', '.join(self.session_opening_topics)} lately — anything I can help with there?"
            final_return = f"{opener} {final_return}".strip()
            self.session_opening_topic_used = True

        if _needs_reminder_nudge(mission, executed_actions):
            reminder_prompt = "Want me to set a reminder for that?"
            if reminder_prompt.lower() not in final_return.lower():
                final_return = f"{final_return} {reminder_prompt}".strip()
        
        if not final_return or len(final_return.strip()) < 3:
            final_return = "I'm processing that request. Could you provide a bit more context?"
            
        return final_return

    def get_metrics(self) -> dict:
        try:
            m = dict(self.metrics)
            # derive averages
            planner_runs = m.get('planner_runs', 0) or 0
            actions_total = m.get('actions_total', 0) or 0
            m['planner_avg_ms'] = (m.get('planner_ms_total', 0.0) / planner_runs) if planner_runs > 0 else 0.0
            m['action_avg_ms'] = (m.get('action_ms_total', 0.0) / actions_total) if actions_total > 0 else 0.0
            return m
        except Exception:
            return self.metrics
