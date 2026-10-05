import json
import textwrap
import logging
import subprocess
from typing import Optional

try:
    from langchain_ollama import ChatOllama
except Exception:
    ChatOllama = None

logger = logging.getLogger("reasoning_client")


class ReasoningClient:
    """
    DeepSeek R1 8B: Strategic Planning & Deep Reasoning Engine
    Role: Analyzes complex queries, creates multi-step action plans, performs deep analysis
    
    Qwen 2.5 3B: Conversational Execution Engine
    Role: Executes plans, generates natural responses, handles simple queries
    
    These models work together in a unified system:
    - DeepSeek thinks and plans (slow, thorough)
    - Dolphin executes and converses (fast, natural)
    """
    
    def __init__(self, model="deepseek-r1:8b", temperature=0.3, fallback_model="qwen2.5:3b"):
        self.model_name = model
        self.fallback_model = fallback_model
        self.temperature = temperature
        self.client = None
        self.fallback_client = None
        if ChatOllama is not None:
            try:
                self.client = ChatOllama(model=model, temperature=temperature)
            except Exception as e:
                logger.warning("ChatOllama init failed for %s: %s", model, e)
        if ChatOllama is not None:
            try:
                self.fallback_client = ChatOllama(model=fallback_model, temperature=0.3)
            except Exception as e:
                logger.warning("ChatOllama init failed for fallback %s: %s", fallback_model, e)
        logger.info(f"🧠 Reasoning Engine initialized: {model} (planning) + {fallback_model} (execution)")

    def _call_ollama_cli(self, model: str, prompt: str, timeout: int = 30) -> str:
        try:
            proc = subprocess.Popen(
                ["ollama", "run", model],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            out_bytes, err_bytes = proc.communicate(input=prompt.encode("utf-8"), timeout=timeout)
            out = out_bytes.decode("utf-8", errors="replace") if isinstance(out_bytes, (bytes, bytearray)) else str(out_bytes)
            if proc.returncode != 0:
                logger.warning(
                    "ollama CLI returned %s for %s: %s",
                    proc.returncode,
                    model,
                    err_bytes.decode("utf-8", errors="replace") if err_bytes else "",
                )
            return out.strip()
        except Exception as e:
            logger.error("ollama CLI generation failed for %s: %s", model, e)
            return ""

    def _get_fallback_client(self):
        """Lazy-load fallback client (Qwen 2.5 3B) on demand."""
        if self.fallback_client is None:
            if ChatOllama is not None:
                logger.info(f"Initializing fallback planner: {self.fallback_model}")
                self.fallback_client = ChatOllama(model=self.fallback_model, temperature=0.3)
        return self.fallback_client

    def generate(self, prompt: str, use_fallback=False) -> str:
        """Simple text generation with fallback support."""
        try:
            if ChatOllama is not None:
                client = self.client if not use_fallback else self._get_fallback_client()
                if client is not None:
                    resp = client.invoke(prompt)
                    return getattr(resp, "content", str(resp)).strip()
            model = self.fallback_model if use_fallback else self.model_name
            return self._call_ollama_cli(model, prompt)
        except Exception as e:
            logger.error(f"Generation failed on {self.model_name if not use_fallback else self.fallback_model}: {e}")
            if not use_fallback:
                logger.warning(f"Falling back to {self.fallback_model}")
                return self.generate(prompt, use_fallback=True)
            raise

    def plan_step(self, prompt: str, context: dict, tool_schema: dict = None) -> dict:
        """
        DeepSeek R1 PLANNING MODE: Strategic reasoning and action planning
        Creates structured JSON plans that Qwen will execute
        Falls back to Qwen if DeepSeek unavailable
        """
        ctx = json.dumps(context, default=str)
        schema_info = json.dumps(tool_schema) if tool_schema else "{}"

        llm_prompt = textwrap.dedent(f"""
        You generate ONLY a JSON object. No prose. No commentary. No code fences.
        Start your answer with '{{' and end with '}}'. Produce nothing before or after.

        Available tools (JSON): {schema_info}

        User input: {prompt}

        Context for reasoning (JSON): {ctx}

        Your JSON object may contain:
        - "action": string, one of ["search", "run_code", "answer", "final"]
        - "query": optional string
        - "code": optional string (for run_code)
        - "final": optional string (assistant's direct reply)

        If unsure, output:
        {{"action": "answer", "query": "{prompt}"}}
        """)

        # Try DeepSeek R1 for strategic planning
        try:
            logger.info(f"🧠 DeepSeek R1 analyzing query and creating plan...")
            out = self.generate(llm_prompt, use_fallback=False).strip()
            logger.info("✅ DeepSeek plan generated → ready for Qwen execution")
        except Exception as e:
            logger.warning(f"DeepSeek planning failed: {e} → Qwen fallback")
            try:
                out = self.generate(llm_prompt, use_fallback=True).strip()
                logger.info(f"✅ Qwen plan generated (fallback mode)")
            except Exception as e2:
                logger.error(f"Both planners failed: {e2}")
                out = ""

        # Hard clamp: auto-extract JSON even if the model slips
        try:
            first = out.find("{")
            last = out.rfind("}")
            if first != -1 and last != -1 and first < last:
                cleaned = out[first:last+1]
                result = json.loads(cleaned)
                if isinstance(result, dict):
                    return result
        except Exception:
            pass
        
        # Fallback: return safe action
        return {"action": "answer", "query": prompt, "final": out[:200]}



    def summary(self, text: str) -> str:
        prompt = f"Summarize the following text into one factual memory:\n{text}\nSummary:"
        return self.generate(prompt)


# Backward compatibility aliases
def get_llama3(model="deepseek-r1:8b", temperature=0.3):
    """Legacy function name - now returns DeepSeek R1 reasoning client"""
    return ReasoningClient(model=model, temperature=temperature)

def get_reasoning_client(model="deepseek-r1:8b", temperature=0.3):
    """Get DeepSeek R1 8B reasoning client for complex problem-solving"""
    return ReasoningClient(model=model, temperature=temperature)

# Keep old class name as alias for compatibility
Llama3Client = ReasoningClient
