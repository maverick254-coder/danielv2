import json
from typing import Any, Dict, Optional

from brain.providers.base_provider import BaseProvider


class ModelGateway:
    """Abstraction layer over planning + response generation models."""

    def __init__(self, provider: BaseProvider, planner: Optional[Any] = None):
        self.provider = provider
        self.planner = planner

    def set_provider(self, provider: BaseProvider) -> None:
        self.provider = provider

    def set_planner(self, planner: Optional[Any]) -> None:
        self.planner = planner

    def generate_response(self, context: Dict[str, Any], intent: str, constraints: Dict[str, Any]) -> str:
        prompt = self._build_response_prompt(context=context, intent=intent, constraints=constraints)
        return self.provider.generate(prompt, intent=intent, constraints=constraints)

    def generate_plan(self, task: str, context: Dict[str, Any]) -> Dict[str, Any]:
        if not self.planner:
            return {"action": "answer", "query": task}

        raw = self.planner.plan_step(task, context)
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except Exception:
                return {"action": "answer", "query": task, "final": raw[:300]}
        return {"action": "answer", "query": task}

    def _build_response_prompt(self, context: Dict[str, Any], intent: str, constraints: Dict[str, Any]) -> str:
        system_prompt = context.get("system_prompt", "").strip()
        user_text = context.get("user_input", "")
        memory = context.get("memory_context", "")
        observation = context.get("observation", "")
        style = constraints.get("style", "structured, analytical, grounded")
        verbosity = constraints.get("verbosity", "medium")

        parts = []
        if system_prompt:
            parts.append(system_prompt)
        else:
            parts.append("You are Daniel. Keep identity stable.")

        parts.extend([
            f"Intent: {intent}",
            f"Style: {style}",
            f"Verbosity: {verbosity}",
            f"Memory context: {memory}",
            f"Observation: {observation}",
            f"User request: {user_text}",
            "Respond clearly and directly.",
        ])
        return "\n".join(parts)
