"""
Daniel AI - API Server
Minimal Flask server for the React UI
"""

import os
import sys
import logging
import ast
import json
import time
import subprocess
import concurrent.futures
import threading
import queue
import re
import uuid
from collections import OrderedDict
from typing import Any, Callable
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from brain.core_intelligence_layer.response_normalizer import ResponseNormalizer
from backend.config_layer import settings as config
try:
    from prometheus_client import Counter, Summary, Gauge, generate_latest, REGISTRY, CONTENT_TYPE_LATEST
    PROMETHEUS_AVAILABLE = True
except Exception:
    PROMETHEUS_AVAILABLE = False

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
START_TIME = time.time()

# Try to import core brain (preferred path)
try:
    from brain.core_intelligence_layer.orchestrator import Orchestrator
    ORCHESTRATOR_AVAILABLE = True
    logger.info("âœ… Orchestrator available")
except Exception as e:
    logger.warning(f"âš ï¸  Orchestrator not available: {e}")
    ORCHESTRATOR_AVAILABLE = False


def check_ollama_available():
    """Quick check if Ollama is responsive on localhost:11434"""
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1)
        result = sock.connect_ex(('localhost', 11434))
        sock.close()
        if result == 0:
            logger.info("âœ… Ollama detected on localhost:11434")
            return True
        else:
            logger.warning("âš ï¸  Ollama not reachable on localhost:11434 (will use mock LLM)")
            return False
    except Exception as e:
        logger.warning(f"âš ï¸  Could not check Ollama: {e}")
        return False


OLLAMA_AVAILABLE = check_ollama_available()

# Try to import models
try:
    from brain.core_intelligence_layer.llama3_client import ReasoningClient
    REASONING_AVAILABLE = OLLAMA_AVAILABLE
    if REASONING_AVAILABLE:
        logger.info("âœ… DeepSeek R1 8B (reasoning/planning) available")
    else:
        logger.info("ðŸ“¦ DeepSeek R1 disabled (Ollama not reachable)")
except Exception as e:
    logger.warning(f"âš ï¸  ReasoningClient import failed: {e}")
    REASONING_AVAILABLE = False

# Qwen 2.5 3B is the conversation LLM (via llm_interface.ask_ollama)
DOLPHIN_AVAILABLE = OLLAMA_AVAILABLE  # Same check for conversational model
if DOLPHIN_AVAILABLE:
    logger.info("âœ… Qwen 2.5 3B (conversation) available")
else:
    logger.info("ðŸ“¦ Qwen 2.5 3B disabled (will use mock LLM)")

# Load environment variables from .env
try:
    load_dotenv()
    logger.info("âœ… .env loaded")
except Exception as _:
    pass

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configure for large file uploads
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 * 1024  # 2GB max total request size
app.config['UPLOAD_FOLDER'] = os.getenv('LOCAL_STORAGE_PATH', 'data/uploads')
app.config['REQUEST_TIMEOUT'] = 600  # 10 minutes for folder uploads

# Register file storage API routes
try:
    from brain.file_data_layer.file_routes import file_bp
    app.register_blueprint(file_bp)
    logger.info("âœ… File routes registered at /api/files")
except Exception as e:
    logger.warning(f"âš ï¸  Could not register file routes: {e}")

# Global instances (lazy init for speed)
llm_instance = None
orchestrator_instance = None
EXECUTION_TIMEOUT_SEC = 120  # Increased for DeepSeek R1 reasoning (can take 30-60s)
_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)

# Simple runtime metrics
METRICS = {
    'chat_count': 0,
    'last_chat_ms': 0.0,
    'avg_chat_ms': 0.0,
    'last_latency_bucket': 'simple',
    'chat_latency_simple': {
        'count': 0,
        'last_ms': 0.0,
        'avg_ms': 0.0,
        'total_ms': 0.0,
        'min_ms': 0.0,
        'max_ms': 0.0,
    },
    'chat_latency_deep': {
        'count': 0,
        'last_ms': 0.0,
        'avg_ms': 0.0,
        'total_ms': 0.0,
        'min_ms': 0.0,
        'max_ms': 0.0,
    },
    'memory': {
        'system_percent': 0.0,
        'system_available_mb': 0.0,
        'process_rss_mb': 0.0,
    },
}
_response_normalizer = ResponseNormalizer()

# Prometheus metrics (if available)
if PROMETHEUS_AVAILABLE:
    PROM_CHAT_SIMPLE_COUNT = Counter('chat_latency_simple_count', 'Count of simple chat messages')
    PROM_CHAT_SIMPLE_MS = Summary('chat_latency_simple_ms', 'Simple chat latency in milliseconds')

    PROM_CHAT_DEEP_COUNT = Counter('chat_latency_deep_count', 'Count of deep chat messages')
    PROM_CHAT_DEEP_MS = Summary('chat_latency_deep_ms', 'Deep chat latency in milliseconds')

    PROM_SYSTEM_MEMORY = Gauge('system_memory_percent', 'System memory percent')
    PROM_SYSTEM_AVAILABLE_MB = Gauge('system_memory_available_mb', 'System available MB')
    PROM_PROCESS_RSS_MB = Gauge('process_rss_mb', 'Process RSS in MB')

    PROM_STAGED_QUEUED = Gauge('staged_queued', 'Number of queued staged tasks')
    PROM_STAGED_RUNNING = Gauge('staged_running', 'Number of running staged tasks')
    PROM_TIER3_INTAKE = Gauge('tier3_intake_enabled', 'Tier3 intake enabled (1/0)')
    PROM_MEMORY_CRITICAL = Gauge('memory_critical', 'Memory critical flag (1/0)')

# Latency optimization state
_CACHE_TTL_SEC = 180
_CACHE_MAX = 300
_TASK_RETENTION_SEC = int(os.getenv('CHAT_TASK_RETENTION_SEC', '900'))
_TASK_MAX_RECORDS = int(os.getenv('CHAT_TASK_MAX_RECORDS', '500'))
_STAGED_CONCURRENCY_MAX = max(1, int(os.getenv('CHAT_TASK_MAX_CONCURRENT', '1')))
_STAGED_QUEUE_MAX = max(1, int(os.getenv('CHAT_TASK_QUEUE_MAX', '4')))
_STAGED_MEMORY_SOFT_LIMIT_PCT = float(os.getenv('CHAT_TASK_MEMORY_SOFT_LIMIT_PCT', '82'))
_STAGED_MEMORY_CRITICAL_LIMIT_PCT = float(os.getenv('CHAT_TASK_MEMORY_CRITICAL_LIMIT_PCT', '90'))
_intent_cache: "OrderedDict[str, tuple[str, int, float]]" = OrderedDict()
_response_cache: "OrderedDict[str, tuple[str, float]]" = OrderedDict()
_chat_tasks: dict[str, dict[str, Any]] = {}
_chat_tasks_lock = threading.Lock()
_staged_job_queue = queue.PriorityQueue(maxsize=_STAGED_QUEUE_MAX)
_staged_workers_started = False
_staged_workers_lock = threading.Lock()
_tier3_intake_enabled = True
_memory_critical = False
_memory_monitor_started = False
_memory_monitor_lock = threading.Lock()
_last_memory_percent = 0.0
_unload_triggered = False
_MODEL_HEALTH = {
    'deepseek': {'status': 'unknown', 'available_vram_mb': None, 'required_vram_mb': getattr(config, 'DEEPSEEK_MIN_VRAM_MB', 6000), 'mode': 'unknown'},
    'qwen': {'status': 'unknown', 'available_vram_mb': None, 'required_vram_mb': getattr(config, 'QWEN_MIN_VRAM_MB', 2500), 'mode': 'unknown'},
}


def _probe_free_vram_mb() -> int | None:
    try:
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode == 0:
            values = [int(line.strip()) for line in result.stdout.splitlines() if line.strip().isdigit()]
            if values:
                return max(values)
    except Exception:
        pass

    try:
        import psutil

        return int(psutil.virtual_memory().available / (1024 * 1024))
    except Exception:
        return None


def _refresh_model_health() -> dict:
    free_vram_mb = _probe_free_vram_mb()
    deepseek_required = int(getattr(config, 'DEEPSEEK_MIN_VRAM_MB', 6000))
    qwen_required = int(getattr(config, 'QWEN_MIN_VRAM_MB', 2500))

    def _make_entry(required_mb: int) -> dict:
        if free_vram_mb is None:
            return {'status': 'unknown', 'available_vram_mb': None, 'required_vram_mb': required_mb, 'mode': 'unknown'}
        status = 'available' if free_vram_mb >= required_mb else 'degraded'
        return {
            'status': status,
            'available_vram_mb': free_vram_mb,
            'required_vram_mb': required_mb,
            'mode': status,
        }

    _MODEL_HEALTH['deepseek'] = _make_entry(deepseek_required)
    _MODEL_HEALTH['qwen'] = _make_entry(qwen_required)
    if free_vram_mb is not None and free_vram_mb < deepseek_required:
        logger.warning("DeepSeek VRAM below minimum: %s MB free < %s MB required", free_vram_mb, deepseek_required)
    if free_vram_mb is not None and free_vram_mb < qwen_required:
        logger.warning("Qwen VRAM below minimum: %s MB free < %s MB required", free_vram_mb, qwen_required)
    return _MODEL_HEALTH


def _cache_get(cache: OrderedDict, key: str):
    entry = cache.get(key)
    if not entry:
        return None
    value, ts = entry
    if time.time() - ts > _CACHE_TTL_SEC:
        try:
            del cache[key]
        except Exception:
            pass
        return None
    return value


def _cache_set(cache: OrderedDict, key: str, value: Any):
    cache[key] = (value, time.time())
    cache.move_to_end(key)
    while len(cache) > _CACHE_MAX:
        cache.popitem(last=False)


def _get_memory_snapshot() -> dict[str, float]:
    try:
        import psutil
        system = psutil.virtual_memory()
        process = psutil.Process(os.getpid())
        return {
            'system_percent': float(system.percent),
            'system_available_mb': round(system.available / (1024 * 1024), 1),
            'process_rss_mb': round(process.memory_info().rss / (1024 * 1024), 1),
        }
    except Exception:
        return {
            'system_percent': 0.0,
            'system_available_mb': 0.0,
            'process_rss_mb': 0.0,
        }


def _current_staged_counts() -> dict[str, int]:
    with _chat_tasks_lock:
        queued = sum(1 for t in _chat_tasks.values() if t.get('status') == 'queued')
        running = sum(1 for t in _chat_tasks.values() if t.get('status') == 'running')
        completed = sum(1 for t in _chat_tasks.values() if t.get('status') == 'completed')
        failed = sum(1 for t in _chat_tasks.values() if t.get('status') == 'failed')
    return {
        'queued': queued,
        'running': running,
        'completed': completed,
        'failed': failed,
        'tracked': queued + running + completed + failed,
    }


def _record_latency(bucket: str, duration_ms: float) -> None:
    key = f'chat_latency_{bucket}'
    stats = METRICS.setdefault(key, {
        'count': 0,
        'last_ms': 0.0,
        'avg_ms': 0.0,
        'total_ms': 0.0,
        'min_ms': 0.0,
        'max_ms': 0.0,
    })
    stats['count'] += 1
    stats['last_ms'] = float(duration_ms)
    stats['total_ms'] += float(duration_ms)
    stats['avg_ms'] = stats['total_ms'] / stats['count']
    stats['min_ms'] = float(duration_ms) if stats['count'] == 1 else min(stats['min_ms'], float(duration_ms))
    stats['max_ms'] = float(duration_ms) if stats['count'] == 1 else max(stats['max_ms'], float(duration_ms))
    METRICS['chat_count'] += 1
    METRICS['last_chat_ms'] = float(duration_ms)
    METRICS['avg_chat_ms'] = (METRICS['avg_chat_ms'] * (METRICS['chat_count'] - 1) + duration_ms) / METRICS['chat_count']
    METRICS['last_latency_bucket'] = bucket
    # Update Prometheus metrics if available
    try:
        if PROMETHEUS_AVAILABLE:
            if bucket == 'simple':
                PROM_CHAT_SIMPLE_COUNT.inc()
                PROM_CHAT_SIMPLE_MS.observe(float(duration_ms))
            else:
                PROM_CHAT_DEEP_COUNT.inc()
                PROM_CHAT_DEEP_MS.observe(float(duration_ms))
    except Exception:
        logger.exception('Failed to update Prometheus latency metrics')


def _staged_priority(user_message: str) -> int:
    msg = _normalize_message_key(user_message)
    urgent_markers = ('urgent', 'priority', 'blocker', 'production', 'prod', 'outage', 'sev', 'critical')
    if any(marker in msg for marker in urgent_markers):
        return 0
    return 5


def _ensure_staged_workers() -> None:
    global _staged_workers_started
    if _staged_workers_started:
        return
    with _staged_workers_lock:
        if _staged_workers_started:
            return
        for worker_index in range(_STAGED_CONCURRENCY_MAX):
            thread = threading.Thread(target=_staged_worker_loop, args=(worker_index,), daemon=True)
            thread.start()
        _staged_workers_started = True


def _staged_worker_loop(worker_index: int) -> None:
    while True:
        priority, created_at, task_id = _staged_job_queue.get()
        task_message = ''
        monitor_thread = None
        stop_monitor = threading.Event()
        memory_peak = 0.0
        try:
            with _chat_tasks_lock:
                task = _chat_tasks.get(task_id)
                if not task:
                    continue
                task_message = task.get('message', '')
                task['status'] = 'running'
                task['stage'] = 'planning'
                task['progress'] = 25
                task['worker_index'] = worker_index
                task['started_at'] = time.time()
                task['memory_start'] = _get_memory_snapshot()
                task['memory_state'] = 'normal'
                if task['memory_start']['system_percent'] >= _STAGED_MEMORY_CRITICAL_LIMIT_PCT:
                    raise RuntimeError(f"Memory pressure too high ({task['memory_start']['system_percent']:.1f}%)")
                if task['memory_start']['system_percent'] >= _STAGED_MEMORY_SOFT_LIMIT_PCT:
                    task['memory_state'] = 'elevated'

            memory_peak = task['memory_start']['system_percent']

            def _monitor_memory():
                nonlocal memory_peak
                while not stop_monitor.wait(2.0):
                    snapshot = _get_memory_snapshot()
                    memory_peak = max(memory_peak, snapshot['system_percent'])
                    with _chat_tasks_lock:
                        current = _chat_tasks.get(task_id)
                        if current:
                            current['memory_current'] = snapshot
                            current['memory_peak_percent'] = round(memory_peak, 1)
                            current['memory_state'] = 'critical' if snapshot['system_percent'] >= _STAGED_MEMORY_CRITICAL_LIMIT_PCT else ('elevated' if snapshot['system_percent'] >= _STAGED_MEMORY_SOFT_LIMIT_PCT else 'normal')

            monitor_thread = threading.Thread(target=_monitor_memory, daemon=True)
            monitor_thread.start()

            start = time.time()
            orch = get_orchestrator()
            if not orch:
                raise RuntimeError('Orchestrator unavailable')

            with _chat_tasks_lock:
                task = _chat_tasks.get(task_id)
                if task:
                    task['stage'] = 'reasoning'
                    task['progress'] = 45

            response = run_with_timeout(orch.run_mission, task_message)

            with _chat_tasks_lock:
                task = _chat_tasks.get(task_id)
                if task:
                    task['stage'] = 'normalizing'
                    task['progress'] = 85

            response = _response_normalizer.normalize(response, intent='analysis', verbosity='medium')
            dt = (time.time() - start) * 1000
            _record_latency('deep', dt)

            with _chat_tasks_lock:
                task = _chat_tasks.get(task_id)
                if task:
                    task.update({
                        'stage': 'completed',
                        'progress': 100,
                        'status': 'completed',
                        'result': response,
                        'elapsed_ms': round(dt, 0),
                        'completed_at': time.time(),
                        'memory_end': _get_memory_snapshot(),
                        'memory_peak_percent': round(memory_peak, 1),
                        'memory_state': 'critical' if memory_peak >= _STAGED_MEMORY_CRITICAL_LIMIT_PCT else ('elevated' if memory_peak >= _STAGED_MEMORY_SOFT_LIMIT_PCT else 'normal'),
                    })
            METRICS['memory'] = _get_memory_snapshot()
            _cleanup_chat_tasks()
        except Exception as e:
            with _chat_tasks_lock:
                task = _chat_tasks.get(task_id)
                if task:
                    task.update({
                        'stage': 'failed',
                        'status': 'failed',
                        'progress': 100,
                        'error': str(e),
                        'completed_at': time.time(),
                        'memory_end': _get_memory_snapshot(),
                        'memory_peak_percent': round(memory_peak, 1),
                    })
            METRICS['memory'] = _get_memory_snapshot()
            _cleanup_chat_tasks()
        finally:
            stop_monitor.set()
            if monitor_thread:
                monitor_thread.join(timeout=1.0)
            _staged_job_queue.task_done()


def _cleanup_chat_tasks() -> None:
    """Bound staged task memory by TTL and max-record limits."""
    now = time.time()
    with _chat_tasks_lock:
        # Remove terminal tasks older than retention window.
        stale_ids = []
        for task_id, task in _chat_tasks.items():
            status = task.get('status')
            if status in ('completed', 'failed'):
                done_at = float(task.get('completed_at', task.get('created_at', now)))
                if now - done_at > _TASK_RETENTION_SEC:
                    stale_ids.append(task_id)
        for task_id in stale_ids:
            _chat_tasks.pop(task_id, None)

        # If still above cap, evict oldest terminal tasks first, then oldest overall.
        if len(_chat_tasks) > _TASK_MAX_RECORDS:
            ordered = sorted(
                _chat_tasks.items(),
                key=lambda kv: float(kv[1].get('created_at', 0.0))
            )
            removable = [
                tid for tid, t in ordered
                if t.get('status') in ('completed', 'failed')
            ]
            for tid in removable:
                if len(_chat_tasks) <= _TASK_MAX_RECORDS:
                    break
                _chat_tasks.pop(tid, None)
            while len(_chat_tasks) > _TASK_MAX_RECORDS and ordered:
                tid, _ = ordered.pop(0)
                _chat_tasks.pop(tid, None)


def _normalize_message_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _safe_arithmetic_eval(expression: str) -> str | None:
    allowed_binops = {
        ast.Add: lambda left, right: left + right,
        ast.Sub: lambda left, right: left - right,
        ast.Mult: lambda left, right: left * right,
        ast.Div: lambda left, right: left / right,
        ast.FloorDiv: lambda left, right: left // right,
        ast.Mod: lambda left, right: left % right,
        ast.Pow: lambda left, right: left ** right,
    }
    allowed_unary = {
        ast.UAdd: lambda value: value,
        ast.USub: lambda value: -value,
    }

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in allowed_binops:
            return allowed_binops[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in allowed_unary:
            return allowed_unary[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported arithmetic")

    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval(tree)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value)
    except Exception:
        return None


def _extract_simple_arithmetic_expression(message: str) -> str | None:
    if not message:
        return None
    matches = re.findall(r"(?:\d+(?:\.\d+)?\s*[+\-*/%]\s*)+\d+(?:\.\d+)?", message)
    if matches:
        return matches[0]
    return None


def _classify_tier(user_message: str) -> tuple[int, str]:
    """
    Tier 0: trivial greetings/confirmations (instant)
    Tier 1: simple (Qwen only)
    Tier 2: moderate (Qwen + memory)
    Tier 3: complex (DeepSeek planning, staged)
    """
    msg = _normalize_message_key(user_message)

    trivial_patterns = [
        r"^(hi|hey|hello|yo|sup|good morning|good evening)[!?.]*$",
        r"^(say\s+)?(hi|hello|hey)[!?.]*$",
        r"^(ok|okay|thanks|thank you|yes|no|yep|nope|cool|nice|great|alright)[!?.]*$",
    ]
    for p in trivial_patterns:
        if re.match(p, msg):
            return 0, "trivial"

    math_probe = _extract_simple_arithmetic_expression(msg)
    if math_probe:
        return 0, "trivial"

    complex_markers = [
        "analyze", "architecture", "migration", "step-by-step", "step by step",
        "risks", "mitigations", "design plan", "roadmap", "strategy",
        "debug this system", "investigate", "deep reasoning", "compare approaches",
    ]
    if any(m in msg for m in complex_markers):
        return 3, "complex"

    moderate_markers = [
        "remember", "recap", "summarize", "what we just", "previous", "based on",
        "context", "continue", "follow up", "last time",
    ]
    if any(m in msg for m in moderate_markers):
        return 2, "moderate"

    return 1, "simple"


def _classify_tier_cached(user_message: str) -> tuple[int, str]:
    key = _normalize_message_key(user_message)
    cached = _cache_get(_intent_cache, key)
    if cached is not None:
        return cached
    value = _classify_tier(user_message)
    _cache_set(_intent_cache, key, value)
    return value


def _fast_lane_response(user_message: str) -> str:
    msg = _normalize_message_key(user_message)
    if any(k in msg for k in ["hi", "hey", "hello", "yo", "good morning", "good evening"]):
        return "Hey. I'm here and ready. What do you want to tackle?"
    math_probe = _extract_simple_arithmetic_expression(msg)
    if math_probe:
        answer = _safe_arithmetic_eval(math_probe)
        if answer is not None:
            return answer
    if any(k in msg for k in ["thanks", "thank you"]):
        return "You're welcome. Ready for the next step."
    if msg in {"ok", "okay", "yes", "no", "yep", "nope", "alright"}:
        return "Got it. Tell me the next action."
    return "Ready. What do you need?"


def _start_staged_task(task_id: str, user_message: str) -> tuple[bool, str]:
    _ensure_staged_workers()
    priority = _staged_priority(user_message)
    # Respect memory-based throttling
    global _tier3_intake_enabled, _memory_critical
    if _memory_critical:
        with _chat_tasks_lock:
            task = _chat_tasks.get(task_id)
            if task:
                task.update({
                    'stage': 'rejected',
                    'status': 'failed',
                    'progress': 100,
                    'error': 'Memory critical - cannot accept staged tasks',
                    'completed_at': time.time(),
                })
        return False, 'memory_critical'
    if not _tier3_intake_enabled:
        with _chat_tasks_lock:
            task = _chat_tasks.get(task_id)
            if task:
                task.update({
                    'stage': 'rejected',
                    'status': 'failed',
                    'progress': 100,
                    'error': 'Memory soft limit exceeded - intake paused',
                    'completed_at': time.time(),
                })
        return False, 'memory_soft'

    try:
        _staged_job_queue.put_nowait((priority, time.time(), task_id))
    except queue.Full:
        with _chat_tasks_lock:
            task = _chat_tasks.get(task_id)
            if task:
                task.update({
                    'stage': 'rejected',
                    'status': 'failed',
                    'progress': 100,
                    'error': 'Staged queue is full',
                    'completed_at': time.time(),
                })
        return False, 'full'

    with _chat_tasks_lock:
        task = _chat_tasks.get(task_id)
        if task:
            task.update({
                'stage': 'queued',
                'status': 'queued',
                'progress': 5,
                'priority': priority,
            })
    return True, 'ok'

def _update_chat_metrics(duration_ms: float):
    try:
        _record_latency('simple', duration_ms)
    except Exception:
        logger.exception("Failed to update chat metrics")


def _start_memory_monitor(interval_sec: int = 3):
    global _memory_monitor_started, _tier3_intake_enabled, _memory_critical, _last_memory_percent
    if _memory_monitor_started:
        return
    with _memory_monitor_lock:
        if _memory_monitor_started:
            return
        def _monitor():
            logger.info("Starting memory monitor thread")
            import psutil
            nonlocal_interval = interval_sec
            while True:
                try:
                    snapshot = _get_memory_snapshot()
                    pct = snapshot.get('system_percent', 0.0)
                    _last_memory_percent = pct
                    METRICS['memory'] = snapshot
                    # update prometheus gauges if available
                    try:
                        if PROMETHEUS_AVAILABLE:
                            PROM_SYSTEM_MEMORY.set(float(snapshot.get('system_percent', 0.0)))
                            PROM_SYSTEM_AVAILABLE_MB.set(float(snapshot.get('system_available_mb', 0.0)))
                            PROM_PROCESS_RSS_MB.set(float(snapshot.get('process_rss_mb', 0.0)))
                            counts = _current_staged_counts()
                            PROM_STAGED_QUEUED.set(int(counts.get('queued', 0)))
                            PROM_STAGED_RUNNING.set(int(counts.get('running', 0)))
                            PROM_TIER3_INTAKE.set(1 if _tier3_intake_enabled else 0)
                            PROM_MEMORY_CRITICAL.set(1 if _memory_critical else 0)
                    except Exception:
                        logger.exception('Failed to update Prometheus gauges')
                    # Hysteresis: avoid flapping by adding small buffer
                    if pct >= _STAGED_MEMORY_CRITICAL_LIMIT_PCT:
                        _memory_critical = True
                        # Trigger an unload attempt once when critical
                        try:
                            if not _unload_triggered:
                                threading.Thread(target=_attempt_model_unload, daemon=True).start()
                                _unload_triggered = True
                        except Exception:
                            logger.exception("Failed to trigger model unload")
                    elif pct <= max(0, _STAGED_MEMORY_CRITICAL_LIMIT_PCT - 2):
                        _memory_critical = False

                    if pct >= _STAGED_MEMORY_SOFT_LIMIT_PCT:
                        _tier3_intake_enabled = False
                    elif pct <= max(0, _STAGED_MEMORY_SOFT_LIMIT_PCT - 3):
                        _tier3_intake_enabled = True

                    time.sleep(interval_sec)
                except Exception:
                    logger.exception("Memory monitor encountered an error")
                    time.sleep(interval_sec)

        thread = threading.Thread(target=_monitor, daemon=True)
        thread.start()
        _memory_monitor_started = True


def _attempt_model_unload() -> bool:
    """Attempt to unload or swap heavy models to free memory.

    Strategy:
    - If `Orchestrator` exposes an unload API, call it.
    - Otherwise, attempt a graceful Ollama model unload if supported (best-effort).
    - If neither is possible, log instructions for manual intervention.
    Returns True if an unload action was executed, False otherwise.
    """
    try:
        logger.warning("Memory critical: attempting to unload heavy models to relieve pressure")
        orch = get_orchestrator()
        unload_retries = int(os.getenv('CHAT_UNLOAD_RETRIES', '3'))
        backoff = float(os.getenv('CHAT_UNLOAD_BACKOFF_SEC', '2.0'))

        # 1) Orchestrator-level unloads (preferred)
        if orch:
            for attempt in range(1, unload_retries + 1):
                try:
                    if hasattr(orch, 'unload_heavy_models'):
                        ok = orch.unload_heavy_models()
                        logger.info(f"Orchestrator: unload_heavy_models() invoked -> {ok}")
                        if ok is True or ok is None:
                            return True
                    if hasattr(orch, 'unload_models'):
                        ok = orch.unload_models()
                        logger.info(f"Orchestrator: unload_models() invoked -> {ok}")
                        if ok is True or ok is None:
                            return True
                    # Some orchestrators may expose per-model unload function
                    if hasattr(orch, 'unload_model') and hasattr(orch, 'list_loaded_models'):
                        try:
                            loaded = orch.list_loaded_models()
                            heavy_names = ['deepseek-r1:8b', 'qwen2.5:3b']
                            for name in loaded:
                                if any(h in name for h in heavy_names):
                                    orch.unload_model(name)
                                    logger.info(f"Orchestrator: unload_model({name}) requested")
                            return True
                        except Exception:
                            pass
                except Exception as e:
                    logger.exception(f"Orchestrator unload attempt {attempt} failed: {e}")
                time.sleep(backoff)

        # 2) Non-orchestrator best-effort: Ollama control API (non-standard across versions)
        if OLLAMA_AVAILABLE:
            try:
                import requests
                # Try to list models and call a stop/unload action where supported
                try:
                    r = requests.get('http://localhost:11434/api/models', timeout=4)
                    models = r.json() if r.ok else []
                except Exception:
                    models = []

                heavy = ['deepseek-r1:8b', 'qwen2.5:3b']
                for m in models:
                    name = None
                    if isinstance(m, dict):
                        name = m.get('name') or m.get('model')
                    else:
                        name = str(m)
                    if not name:
                        continue
                    if any(h in name for h in heavy):
                        # Try `ollama stop <name>` via CLI as a last-resort safe call
                        try:
                            subprocess.run(["ollama", "stop", name], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6)
                            logger.info(f"Called ollama stop for {name}")
                            return True
                        except Exception:
                            logger.exception(f"Failed to call ollama stop for {name}")
            except Exception as e:
                logger.exception(f"Ollama unload attempt failed: {e}")

        logger.warning("No automated unload performed — manual intervention may be required (restart service, unload models, or increase system memory)")
        return False
    except Exception:
        logger.exception("_attempt_model_unload failed")
        return False


def run_with_timeout(fn: Callable[..., Any], *args, timeout: int = EXECUTION_TIMEOUT_SEC, **kwargs):
    future = _executor.submit(fn, *args, **kwargs)
    try:
        return future.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        future.cancel()
        raise TimeoutError(f"Operation timed out after {timeout}s")


def ensure_ollama_running(timeout_sec: int = 8) -> bool:
    """Start Ollama if not running; wait until port is ready."""
    if check_ollama_available():
        return True
    try:
        logger.info("ðŸ”„ Starting Ollama service (ollama serve)")
        subprocess.Popen([
            "ollama", "serve"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        logger.error(f"Failed to start Ollama: {e}")
        return False

    t0 = time.time()
    while time.time() - t0 < timeout_sec:
        if check_ollama_available():
            logger.info("âœ… Ollama is now running")
            return True
        time.sleep(0.5)
    logger.warning("âš ï¸  Ollama did not become ready in time")
    return False


def warmup_models() -> tuple[bool, bool]:
    """Probe deepseek-r1:8b and qwen2.5:3b via Ollama API to confirm readiness."""
    deepseek_ok = False
    dolphin_ok = False
    try:
        import requests
        if not check_ollama_available():
            return (False, False)
        # Probe DeepSeek R1 8B (reasoning model)
        try:
            r1 = requests.post(
                "http://localhost:11434/api/generate",
                json={"model": "deepseek-r1:8b", "prompt": "hello", "stream": False},
                timeout=5,
            )
            deepseek_ok = r1.ok
        except Exception as e:
            logger.warning(f"DeepSeek R1 warmup failed: {e}")
        # Probe Qwen 2.5 3B (conversation model)
        try:
            r2 = requests.post(
                "http://localhost:11434/api/generate",
                json={"model": "qwen2.5:3b", "prompt": "hello", "stream": False},
                timeout=5,
            )
            dolphin_ok = r2.ok
        except Exception as e:
            logger.warning(f"Qwen warmup failed: {e}")
    except Exception as e:
        logger.error(f"Warmup error: {e}")
    return (deepseek_ok, dolphin_ok)


def get_orchestrator():
    """Get or create singleton orchestrator."""
    global orchestrator_instance

    if orchestrator_instance is not None:
        return orchestrator_instance

    if not ORCHESTRATOR_AVAILABLE:
        return None

    try:
        orchestrator_instance = Orchestrator()
        logger.info("âœ… Orchestrator initialized")
        return orchestrator_instance
    except Exception as e:
        logger.error(f"Failed to initialize orchestrator: {e}", exc_info=True)
        return None


def get_llm():
    """Get or create LLM instance (DeepSeek R1 for reasoning)"""
    global llm_instance, REASONING_AVAILABLE
    
    if llm_instance is not None:
        return llm_instance
    
    if REASONING_AVAILABLE:
        try:
            llm_instance = ReasoningClient(model="deepseek-r1:8b", temperature=0.3)
            logger.info("âœ… DeepSeek R1 8B initialized successfully")
            return llm_instance
        except Exception as e:
            logger.error(f"Failed to initialize DeepSeek R1: {e}")
            REASONING_AVAILABLE = False
            logger.info("ðŸ“¦ Falling back to mock LLM")
    
    # Return mock LLM
    logger.info("ðŸ“¦ Using mock LLM (for development/offline mode)")
    return MockLLM()


class MockLLM:
    """Mock LLM for development/testing"""
    
    RESPONSES = {
        "hello": "Hi! I'm Daniel, your AI assistant. How can I help you today?",
        "help": "I can help you with coding, answering questions, analyzing files, and much more. What would you like to do?",
        "how are you": "I'm functioning well! Thanks for asking. Ready to assist you with any tasks.",
        "what can you do": "I can analyze code, answer questions, suggest improvements, execute tasks, and help with project management. Just ask!",
        "javascript": "JavaScript is a versatile programming language primarily used for web development. It runs in browsers and Node.js. Is there something specific about JavaScript you'd like help with?",
        "python": "Python is a powerful, readable programming language great for data science, web development, and automation. What would you like to know or build?",
        "analyze": "I'd be happy to analyze something for you. Please provide the code, file, or content you'd like me to examine.",
    }
    
    def invoke(self, text: str) -> str:
        """Generate mock response"""
        text_lower = text.lower()
        
        # Check for keyword matches
        for keyword, response in self.RESPONSES.items():
            if keyword in text_lower:
                return response
        
        # Default response
        return f"I understand you're asking about: '{text}'. That's interesting! Could you provide more context so I can give you a better answer?"


# ============================================
# API ENDPOINTS
# ============================================

@app.route('/api/chat', methods=['POST'])
def chat():
    """Handle chat messages"""
    try:
        data = request.json
        user_message = data.get('message', '').strip()
        
        if not user_message:
            return jsonify({'error': 'No message provided'}), 400
        
        logger.info(f"ðŸ“¨ User: {user_message}")
        from brain.core_intelligence_layer.llm_interface import ask_ollama
        from core.personality import get_system_prefix, style_response
        from core.emotion import update_emotional_state

        tier, tier_label = _classify_tier_cached(user_message)
        cache_key = f"{tier}:{_normalize_message_key(user_message)}"
        cached_response = _cache_get(_response_cache, cache_key)

        # Tier 0: trivial instant path (no memory/planning)
        if tier == 0:
            t0 = time.time()
            response = cached_response or _fast_lane_response(user_message)
            dt = (time.time() - t0) * 1000
            _record_latency('simple', dt)
            if not cached_response:
                _cache_set(_response_cache, cache_key, response)
            return jsonify({
                'message': response,
                'status': 'success',
                'mode': 'tier0-fastlane',
                'tier': tier,
                'tier_label': tier_label,
                'latency_ms': round(dt, 0),
            })

        # Tier 3: staged complex processing
        if tier == 3:
            _cleanup_chat_tasks()
            task_id = str(uuid.uuid4())
            with _chat_tasks_lock:
                _chat_tasks[task_id] = {
                    'task_id': task_id,
                    'status': 'queued',
                    'stage': 'acknowledged',
                    'progress': 5,
                    'created_at': time.time(),
                    'message': user_message,
                }
            accepted, reason = _start_staged_task(task_id, user_message)
            if not accepted:
                if reason == 'memory_critical':
                    headers = {'Retry-After': '30'}
                    return jsonify({
                        'error': 'Memory critical - cannot accept Tier-3 tasks',
                        'status': 'rejected',
                        'mode': 'tier3-staged',
                        'tier': tier,
                        'tier_label': tier_label,
                        'retry_after_sec': 30,
                        'message': 'System memory is critically high. Reduce load or try again later.'
                    }), 503, headers
                if reason == 'memory_soft':
                    headers = {'Retry-After': '15'}
                    return jsonify({
                        'error': 'Memory pressure - intake paused',
                        'status': 'rejected',
                        'mode': 'tier3-staged',
                        'tier': tier,
                        'tier_label': tier_label,
                        'retry_after_sec': 15,
                        'message': 'System memory usage is elevated. Retry shortly.'
                    }), 429, headers
                # default: full
                headers = {'Retry-After': '15'}
                return jsonify({
                    'error': 'Too many staged jobs already queued',
                    'status': 'rejected',
                    'mode': 'tier3-staged',
                    'tier': tier,
                    'tier_label': tier_label,
                    'retry_after_sec': 15,
                    'message': 'The staged job queue is full. Retry after several seconds or reduce request complexity.'
                }), 429, headers
            return jsonify({
                'status': 'accepted',
                'mode': 'tier3-staged',
                'tier': tier,
                'tier_label': tier_label,
                'task_id': task_id,
                'ack': 'Got it. I am working through the deeper reasoning now.',
                'poll': f'/api/chat/task/{task_id}'
            }), 202

        # Tier 1/2: Qwen direct path (tier1 no memory, tier2 with memory)
        t0 = time.time()
        if cached_response:
            response = cached_response
            mode = f'tier{tier}-cached'
        else:
            emo = update_emotional_state(user_message)
            mood = emo.get('mood', 'neutral')
            system_prefix = get_system_prefix(user_mood=mood)
            full_prompt = f"{system_prefix}\n\nUser: {user_message}\n\nAssistant:"

            use_memory = bool(tier == 2)
            response = ask_ollama(full_prompt, use_memory=use_memory)
            response = _response_normalizer.normalize(
                response,
                intent='question' if tier == 1 else 'analysis',
                verbosity='medium' if tier == 1 else 'short',
            )
            response = style_response(response, mood=mood)
            _cache_set(_response_cache, cache_key, response)
            mode = f'tier{tier}-qwen'

        dt = (time.time() - t0) * 1000
        _record_latency('simple', dt)

        logger.info(f"ðŸ¤– AI [{mode}]: {str(response)[:120]}...")

        if not response:
            response = "I could not generate a response. Please try rephrasing."

        return jsonify({
            'message': response,
            'status': 'success',
            'mode': mode,
            'tier': tier,
            'tier_label': tier_label,
            'latency_ms': round(dt, 0),
        })
    except TimeoutError as e:
        logger.error(f"â±ï¸  Chat timed out: {e}")
        return jsonify({'error': str(e), 'status': 'timeout'}), 504
    except Exception as e:
        logger.error(f"âŒ Chat error: {str(e)}", exc_info=True)
        import traceback
        traceback.print_exc()  # Print full traceback to console
        return jsonify({'error': str(e)}), 500


@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    model_health = _refresh_model_health()
    overall = 'degraded' if any(entry.get('status') == 'degraded' for entry in model_health.values()) else 'ok'
    return jsonify({'status': overall, 'message': 'Daniel API is running', 'models': model_health})


@app.route('/api/models/status', methods=['GET'])
def models_status():
    """Return the status of AI models (Ollama, DeepSeek R1, Qwen)"""
    try:
        # Check if models are actually working by warming them up
        ollama_running = check_ollama_available()
        deepseek_ok = False
        dolphin_ok = False
        
        if ollama_running:
            deepseek_ok, dolphin_ok = warmup_models()
        
        model_health = _refresh_model_health()

        # Determine overall mode
        if deepseek_ok and dolphin_ok:
            mode = 'optimal'
        elif deepseek_ok or dolphin_ok:
            mode = 'degraded'
        else:
            mode = 'mock'

        if any(entry.get('status') == 'degraded' for entry in model_health.values()):
            mode = 'degraded'
        
        return jsonify({
            'ollama': {
                'status': 'running' if ollama_running else 'unavailable',
                'available': ollama_running
            },
            'deepseek': {
                'status': 'available' if deepseek_ok else 'unavailable',
                'available': deepseek_ok,
                'role': 'Reasoning Engine',
                'model': 'DeepSeek R1 8B'
            },
            'dolphin': {
                'status': 'available' if dolphin_ok else 'unavailable',
                'available': dolphin_ok,
                'role': 'Conversation Engine',
                'model': 'Qwen 2.5 3B',
                'health': model_health.get('qwen', {}),
            },
            'deepseek_health': model_health.get('deepseek', {}),
            'qwen_health': model_health.get('qwen', {}),
            'mode': mode,
            'message': 'All systems operational - DeepSeek reasoning + Qwen conversation' if mode == 'optimal' else 
                      'Running in degraded mode' if mode == 'degraded' else
                      'Using mock responses (models unavailable)'
        })
    except Exception as e:
        logger.error(f"Model status check error: {e}")
        return jsonify({
            'ollama': {'status': 'error', 'available': False},
            'deepseek': {'status': 'error', 'available': False, 'role': 'Reasoning Engine', 'model': 'DeepSeek R1 8B'},
            'dolphin': {'status': 'error', 'available': False, 'role': 'Conversation Engine', 'model': 'Qwen 2.5 3B'},
            'mode': 'error',
            'message': str(e)
        }), 500


@app.route('/api/metrics', methods=['GET'])
def metrics():
    """Return real runtime statistics from the backend."""
    try:
        import psutil
        uptime_sec = time.time() - START_TIME
        sys_stats = {
            'cpu_percent': psutil.cpu_percent(interval=0),
            'mem_percent': psutil.virtual_memory().percent,
            'uptime_sec': int(uptime_sec),
        }
        orch = get_orchestrator()
        orch_metrics = orch.get_metrics() if orch else None
        _cleanup_chat_tasks()
        METRICS['memory'] = _get_memory_snapshot()
        with _chat_tasks_lock:
            active_tasks = sum(1 for t in _chat_tasks.values() if t.get('status') in ('queued', 'running'))
            completed_tasks = sum(1 for t in _chat_tasks.values() if t.get('status') == 'completed')
            failed_tasks = sum(1 for t in _chat_tasks.values() if t.get('status') == 'failed')
            retained_tasks = len(_chat_tasks)
        staged_counts = _current_staged_counts()
        return jsonify({
            'chat': METRICS,
            'system': sys_stats,
            'orchestrator': orch_metrics,
            'staging': {
                'active': active_tasks,
                'completed': completed_tasks,
                'failed': failed_tasks,
                'retained': retained_tasks,
                'queued_limit': _STAGED_QUEUE_MAX,
                'concurrency_limit': _STAGED_CONCURRENCY_MAX,
                'retention_sec': _TASK_RETENTION_SEC,
                'max_records': _TASK_MAX_RECORDS,
                'counts': staged_counts,
                'memory_soft_limit_pct': _STAGED_MEMORY_SOFT_LIMIT_PCT,
                'memory_critical_limit_pct': _STAGED_MEMORY_CRITICAL_LIMIT_PCT,
            },
        })
    except Exception as e:
        logger.error(f"Metrics error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/metrics', methods=['GET'])
def prometheus_metrics():
    """Prometheus-style plain text metrics for basic monitoring."""
    try:
        if PROMETHEUS_AVAILABLE:
            data = generate_latest()
            return (data, 200, {'Content-Type': CONTENT_TYPE_LATEST})
        # Fallback to basic text output when prometheus client not installed
        lines = []
        s = METRICS.get('chat_latency_simple', {})
        lines.append(f"chat_latency_simple_count {int(s.get('count',0))}")
        lines.append(f"chat_latency_simple_avg_ms {float(s.get('avg_ms',0.0))}")
        d = METRICS.get('chat_latency_deep', {})
        lines.append(f"chat_latency_deep_count {int(d.get('count',0))}")
        lines.append(f"chat_latency_deep_avg_ms {float(d.get('avg_ms',0.0))}")
        mem = METRICS.get('memory', {})
        lines.append(f"system_memory_percent {float(mem.get('system_percent',0.0))}")
        lines.append(f"system_memory_available_mb {float(mem.get('system_available_mb',0.0))}")
        lines.append(f"process_rss_mb {float(mem.get('process_rss_mb',0.0))}")
        counts = _current_staged_counts()
        lines.append(f"staged_queued {int(counts.get('queued',0))}")
        lines.append(f"staged_running {int(counts.get('running',0))}")
        lines.append(f"staged_tracked {int(counts.get('tracked',0))}")
        lines.append(f"tier3_intake_enabled {1 if _tier3_intake_enabled else 0}")
        lines.append(f"memory_critical {1 if _memory_critical else 0}")

        return ("\n".join(lines), 200, {'Content-Type': 'text/plain; version=0.0.4'})
    except Exception as e:
        logger.exception("Prometheus metrics generation failed")
        return ("# error\n", 500, {'Content-Type': 'text/plain'})


@app.route('/api/chat/task/<task_id>', methods=['GET'])
@app.route('/api/chat/status/<task_id>', methods=['GET'])
def chat_task_status(task_id: str):
    """Poll staged complex-task progress and final result."""
    _cleanup_chat_tasks()
    with _chat_tasks_lock:
        task = _chat_tasks.get(task_id)
    if not task:
        return jsonify({'error': 'Task not found'}), 404

    status = task.get('status', 'unknown')
    payload = {
        'task_id': task_id,
        'status': status,
        'stage': task.get('stage', 'unknown'),
        'progress': task.get('progress', 0),
    }

    if status == 'completed':
        payload['message'] = task.get('result', '')
        payload['elapsed_ms'] = task.get('elapsed_ms', 0)
    elif status == 'failed':
        payload['error'] = task.get('error', 'Unknown error')
    else:
        created = task.get('created_at', time.time())
        payload['elapsed_ms'] = round((time.time() - created) * 1000, 0)

    payload['priority'] = task.get('priority', 5)
    payload['memory_state'] = task.get('memory_state', 'normal')
    payload['memory_peak_percent'] = task.get('memory_peak_percent', 0.0)
    payload['memory_start'] = task.get('memory_start')
    payload['memory_end'] = task.get('memory_end')

    return jsonify(payload)


@app.route('/api/context', methods=['GET'])
def get_context():
    """Get current system context"""
    try:
        import psutil
        import platform
        
        # Get active window (Windows-specific, adapt for other OS)
        active_window = None
        try:
            if platform.system() == 'Windows':
                import win32gui
                import win32process
                
                hwnd = win32gui.GetForegroundWindow()
                if hwnd:
                    title = win32gui.GetWindowText(hwnd)
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    try:
                        process = psutil.Process(pid)
                        app_name = process.name()
                    except:
                        app_name = "Unknown"
                    
                    active_window = {
                        'title': title,
                        'app': app_name,
                        'processName': app_name
                    }
        except Exception as e:
            logger.warning(f"Could not get active window: {e}")
        
        # Detect idle time (simplified)
        idle_time = 0
        
        context = {
            'activeWindow': active_window,
            'environment': {
                'type': 'unknown',
                'confidence': 0,
                'indicators': []
            },
            'files': {
                'active': None,
                'recent': [],
                'project': None
            },
            'focus': {
                'state': 'focused',
                'idleTimeSeconds': idle_time
            },
            'clipboard': {
                'hasContent': False,
                'type': 'unknown'
            }
        }
        
        return jsonify(context)
        
    except Exception as e:
        logger.error(f"Context error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/llm-status', methods=['GET'])
def llm_status():
    """Get status of LLM backends (Ollama, DeepSeek R1, Qwen 2.5 3B)"""
    try:
        import socket
        
        # Check Ollama connection
        ollama_running = False
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            result = sock.connect_ex(('localhost', 11434))
            sock.close()
            ollama_running = (result == 0)
        except:
            pass
        
        # Check which models are available
        deepseek_available = REASONING_AVAILABLE and ollama_running
        dolphin_available = DOLPHIN_AVAILABLE and ollama_running
        
        status = {
            'ollama': {
                'running': ollama_running,
                'host': 'localhost',
                'port': 11434
            },
            'deepseek': {
                'available': deepseek_available,
                'role': 'Reasoning Engine',
                'model': 'DeepSeek R1 8B'
            },
            'dolphin_mistral': {
                'available': dolphin_available,
                'role': 'Conversation Engine',
                'model': 'Qwen 2.5 3B'
            },
            'mode': 'optimal' if (deepseek_available and dolphin_available) else ('mock' if not ollama_running else 'degraded')
        }
        
        return jsonify(status)
    except Exception as e:
        logger.error(f"LLM status error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/system/restart', methods=['POST'])
def restart_system():
    """Restart the entire system (orchestrator and LLM instances)"""
    try:
        global orchestrator_instance, llm_instance, REASONING_AVAILABLE, DOLPHIN_AVAILABLE, OLLAMA_AVAILABLE
        logger.info("ðŸ”„ System restart requested")
        
        # Clear instances
        orchestrator_instance = None
        llm_instance = None
        
        # Ensure Ollama is running (start if needed)
        ollama_started = ensure_ollama_running()
        OLLAMA_AVAILABLE = check_ollama_available()

        # Warm up models to verify availability
        deepseek_ok, dolphin_ok = warmup_models()
        REASONING_AVAILABLE = bool(deepseek_ok and OLLAMA_AVAILABLE)
        DOLPHIN_AVAILABLE = bool(dolphin_ok and OLLAMA_AVAILABLE)

        # Reinitialize orchestrator and LLM
        get_orchestrator()
        get_llm()

        logger.info(
            f"âœ… Restart complete | Ollama: {OLLAMA_AVAILABLE} | DeepSeek: {REASONING_AVAILABLE} | Qwen: {DOLPHIN_AVAILABLE}"
        )
        return jsonify({
            'status': 'success',
            'message': 'System restarted',
            'ollama_started': ollama_started,
            'reasoning_available': REASONING_AVAILABLE,
            'llama3_available': REASONING_AVAILABLE,
            'dolphin_mistral_available': DOLPHIN_AVAILABLE,
        })
    except Exception as e:
        logger.error(f"Restart failed: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/api/system/unload_models', methods=['POST'])
def api_unload_models():
    """Manual trigger to attempt unloading heavy models."""
    try:
        # Safely resolve the unload function; if it's missing for any reason,
        # try reloading the module to ensure the symbol is available.
        import sys, importlib
        mod = sys.modules.get(__name__)
        func = getattr(mod, '_attempt_model_unload', None) if mod else None
        if func is None:
            try:
                mod = importlib.reload(importlib.import_module(__name__))
                func = getattr(mod, '_attempt_model_unload', None)
            except Exception:
                func = None

        if not func:
            raise RuntimeError("_attempt_model_unload is not available in this process")

        success = func()
        if success:
            return jsonify({'status': 'success', 'message': 'Unload attempted'}), 200
        else:
            return jsonify({'status': 'failed', 'message': 'No unload performed; check logs'}), 500
    except Exception as e:
        logger.exception("Unload API failed")
        return jsonify({'error': str(e)}), 500


@app.route('/api/execute', methods=['POST'])
def execute_action():
    """Execute an action"""
    try:
        data = request.json
        action = data.get('action')
        target = data.get('target')
        step = data.get('step')
        
        logger.info(f"ðŸ”§ Executing: {action} on {target} (step: {step})")
        
        # Use orchestrator if available
        orch = get_orchestrator()
        if orch:
            prompt = f"Execute {action}"
            if target:
                prompt += f" on {target}"
            prompt += f" (current step: {step})"

            t0 = time.time()
            output = run_with_timeout(orch.run_mission, prompt)
            dt = (time.time() - t0) * 1000
            logger.info(f"â±ï¸  execute via orchestrator took {dt:.0f}ms")

            return jsonify({
                'status': 'success',
                'output': output,
                'data': {}
            })
        else:
            # Mock execution
            return jsonify({
                'status': 'success',
                'output': f"Simulated {step} for {action}",
                'data': {}
            })
            
    except TimeoutError as e:
        logger.error(f"â±ï¸  Execute timed out: {e}")
        return jsonify({'error': str(e), 'status': 'timeout'}), 504
    except Exception as e:
        logger.error(f"Execution error: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/')
def index():
    """Root endpoint - API info"""
    return jsonify({
        'name': 'Daniel AI API',
        'status': 'running',
        'frontend': 'http://localhost:5174',
        'endpoints': {
            'chat': 'POST /api/chat',
            'context': 'GET /api/context',
            'execute': 'POST /api/execute',
            'health': 'GET /api/health'
        }
    })


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    
    logger.info(f"ðŸš€ Starting Daniel API Server on http://localhost:{port}")
    logger.info(f"ðŸ“¡ CORS enabled for all origins")
    # Start memory monitor (background thread)
    try:
        _start_memory_monitor()
    except Exception:
        logger.exception("Failed to start memory monitor")

    try:
        _refresh_model_health()
    except Exception:
        logger.exception("Failed to refresh model health")

    app.run(
        host='0.0.0.0',
        port=port,
        debug=False,
        use_reloader=False
    )
