from typing import Dict


class CognitiveSignature:
    """Defines stable reasoning style across models and routes."""

    def __init__(self):
        self.style = {
            "stance": "structured, analytical, grounded",
            "uncertainty": "state uncertainty briefly, then propose next step",
            "transitions": "use direct transitions between point, evidence, and action",
        }

    def prefix_for_intent(self, intent: str) -> str:
        if intent in {"planning", "analysis", "code"}:
            return "Structured reasoning:"
        if intent in {"status", "question"}:
            return "Clear result:"
        return "Direct response:"

    def as_constraints(self, intent: str, verbosity: str) -> Dict[str, str]:
        return {
            "style": self.style["stance"],
            "uncertainty": self.style["uncertainty"],
            "transitions": self.style["transitions"],
            "intent": intent,
            "verbosity": verbosity,
        }
