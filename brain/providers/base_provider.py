from abc import ABC, abstractmethod
from typing import Any, Dict

class BaseProvider(ABC):
    """
    Abstract base class for all LLM providers.
    """
    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate a response from the LLM."""
        pass

    @abstractmethod
    def get_name(self) -> str:
        """Return the provider's name."""
        pass

    def generate_response(self, context: Dict[str, Any], intent: str, constraints: Dict[str, Any]) -> str:
        """Structured response API used by model gateways."""
        prompt = (
            f"Intent: {intent}\n"
            f"Constraints: {constraints}\n"
            f"Context: {context}\n"
            "Respond clearly and directly."
        )
        return self.generate(prompt, intent=intent, constraints=constraints)

    def generate_plan(self, task: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Default plan API for providers that do not implement planning natively."""
        return {"action": "answer", "query": task}
