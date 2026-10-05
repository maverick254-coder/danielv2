from .base_provider import BaseProvider


import textwrap
import logging
from brain.core_intelligence_layer.llm_interface import get_llm_client, _call_ollama_subprocess
from brain.core_intelligence_layer.retriever import index_documents

logger = logging.getLogger("LocalProvider")

class LocalProvider(BaseProvider):
    """
    Provider for local LLMs (e.g., DeepSeek, Dolphin-Mistral).
    """
    def generate(self, prompt: str, **kwargs) -> str:
        """
        Generate a response from the local LLM (prefers ChatOllama, falls back to ollama CLI).
        The caller is responsible for supplying any memory or system context.
        """
        try:
            # Use the prompt assembled by the orchestrator or higher-level caller.
            full_prompt = textwrap.dedent(str(prompt)).strip()

            # Generate response (prefer ChatOllama, fallback to subprocess)
            client = get_llm_client()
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
                if response_text and len(prompt) > 4 and len(response_text) > 4:
                    index_documents([f"User: {prompt}", f"Daniel: {response_text}"])
            except Exception:
                logger.exception("Failed to index documents")

            return response_text or ""
        except Exception:
            logger.exception("LocalProvider.generate top-level failure")
            return ""

    def get_name(self) -> str:
        return "local"
