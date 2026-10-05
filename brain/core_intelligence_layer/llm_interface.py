import json
import subprocess
import textwrap
import logging
from typing import Optional

from brain.core_intelligence_layer.retriever import index_documents
from backend.config_layer import settings as config

logger = logging.getLogger("llm_interface")
logger.setLevel(logging.INFO)

# Try importing ChatOllama (preferred). If not installed, we'll fallback to subprocess.
try:
    from langchain_ollama import ChatOllama  # type: ignore
except Exception:
    ChatOllama = None

OLLAMA_MODEL = config.CHAT_MODEL  # Execution & Conversation Engine (fast, natural)
DEFAULT_TEMPERATURE = config.CHAT_TEMPERATURE


def _safe_join_memories(mem_hits) -> str:
    """Turn recall() result into a safe short string for RAG context."""
    if not mem_hits:
        return ""
    if isinstance(mem_hits, (list, tuple)):
        # Keep it short: join up to 5 hits of moderate length
        items = [str(x).strip() for x in mem_hits if x]
        return "\n".join(items[:5])
    return str(mem_hits)


def get_llm_client(temperature: float = DEFAULT_TEMPERATURE):
    """Return a langchain ChatOllama client if available, else None."""
    if ChatOllama is None:
        return None
    try:
        return ChatOllama(model=OLLAMA_MODEL, temperature=temperature)
    except Exception as e:
        logger.exception("Failed to instantiate ChatOllama: %s", e)
        return None


def _call_ollama_subprocess(prompt: str, timeout: Optional[int] = getattr(config, "OLLAMA_TIMEOUT_SEC", 60)) -> str:
    """
    Fallback runner: call the 'ollama' CLI. Returns decoded string (errors replaced).
    """
    try:
        proc = subprocess.Popen(
            ["ollama", "run", OLLAMA_MODEL],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out_bytes, err_bytes = proc.communicate(input=prompt.encode("utf-8"), timeout=timeout)
        # decode with replace to avoid UnicodeDecodeError seen earlier
        out = out_bytes.decode("utf-8", errors="replace") if isinstance(out_bytes, (bytes, bytearray)) else str(out_bytes)
        if proc.returncode != 0:
            logger.warning("ollama subprocess returned %s; stderr=%s", proc.returncode, err_bytes.decode("utf-8", errors="replace") if err_bytes else "")
        return out.strip()
    except subprocess.TimeoutExpired:
        proc.kill()
        logger.exception("ollama subprocess timed out")
        return ""
    except FileNotFoundError:
        logger.exception("ollama CLI not found. Install Ollama or ensure it's on PATH.")
        return ""
    except Exception:
        logger.exception("Unexpected error calling ollama subprocess")
        return ""


def ask_ollama(user_prompt: str, use_client_first: bool = True, use_memory: bool = True, temperature: Optional[float] = None) -> str:
    """
    QWEN EXECUTION MODE: Fast conversational responses and plan execution
    
    Qwen's role in the dual-model system:
    - Executes action plans created by DeepSeek R1
    - Generates natural, conversational responses
    - Handles simple queries directly (no planning needed)
    - Synthesizes final user-facing output
    
    This function:
      - Obtains memory hits via recall() for context
      - Builds a compact RAG-style prompt
    - Queries Qwen via ChatOllama (fast execution)
      - Indexes conversation into semantic memory

    Returns plain assistant text (empty string on failure).
    """
    try:
        # Use the caller's prompt directly. Higher layers are responsible for
        # assembling any system prompt, profile block, or memory context.
        full_prompt = textwrap.dedent(str(user_prompt)).strip()

        # Qwen generates response (fast execution)
        chosen_temperature = DEFAULT_TEMPERATURE if temperature is None else temperature
        client = get_llm_client(chosen_temperature) if use_client_first else None
        response_text = ""

        if client:
            try:
                resp = client.invoke(full_prompt)
                response_text = getattr(resp, "content", str(resp)).strip()
            except Exception:
                logger.exception("ChatOllama.invoke failed; falling back to subprocess")
                response_text = _call_ollama_subprocess(full_prompt)
        else:
            response_text = _call_ollama_subprocess(full_prompt)

        # Index minimal memory (avoid spamming memory with everything)
        try:
            if response_text and len(user_prompt) > 4 and len(response_text) > 4:
                index_documents([f"User: {user_prompt}", f"Daniel: {response_text}"])
        except Exception:
            logger.exception("Failed to index documents")

        return response_text or ""
    except Exception:
        logger.exception("ask_ollama top-level failure")
        return ""
