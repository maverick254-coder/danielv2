import re
from typing import Optional


class ResponseNormalizer:
    """Final response shaping layer: enforce structure, tone, and verbosity."""

    _APOLOGY_PATTERN = re.compile(
        r"\b(sorry|i apologize|apologies|i'm sorry|i am sorry)\b", re.IGNORECASE
    )

    def _dedupe_sentences(self, text: str) -> str:
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text or "") if p.strip()]
        deduped = []
        seen = set()
        for p in parts:
            k = re.sub(r"\W+", "", p.lower())
            if k not in seen:
                seen.add(k)
                deduped.append(p)
        return " ".join(deduped)

    def _remove_immediate_repetition(self, text: str) -> str:
        """Collapse immediate repeated short clauses like 'How are you? How are you?'"""
        s = re.sub(r"\s+", " ", text or "").strip()
        # Repeated sentence pattern.
        s = re.sub(r"\b(.{4,120}?[.!?])\s+\1\b", r"\1", s, flags=re.IGNORECASE)
        # Repeated phrase pattern (short chunks without punctuation).
        s = re.sub(r"\b([A-Za-z][^.!?]{3,80})\s+\1\b", r"\1", s, flags=re.IGNORECASE)
        return re.sub(r"\s{2,}", " ", s).strip()

    def _apply_verbosity(self, text: str, verbosity: str) -> str:
        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        if not parts:
            return ""
        if verbosity == "short":
            return " ".join(parts[:2])
        if verbosity == "detailed":
            return " ".join(parts[:6])
        return " ".join(parts[:4])

    def _ensure_structure(self, text: str, intro_hint: str) -> str:
        clean = (text or "").strip()
        if not clean:
            return ""

        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", clean) if p.strip()]
        if len(parts) == 1:
            return f"{intro_hint} {parts[0]}"

        intro = parts[0]
        explanation = " ".join(parts[1:-1]).strip() if len(parts) > 2 else parts[1]
        conclusion = parts[-1]
        return f"{intro} {explanation} {conclusion}".strip()

    def normalize(
        self,
        raw_text: str,
        *,
        intent: str = "general",
        verbosity: str = "medium",
        cognitive_signature: Optional[str] = None,
    ) -> str:
        """Normalize model output into Daniel's stable voice and structure."""
        text = (raw_text or "").strip()
        if not text:
            return ""

        # Remove model quirks and rambling markers.
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"\b(as an ai|as a language model)\b[^.]*\.?", "", text, flags=re.IGNORECASE)
        text = self._APOLOGY_PATTERN.sub("", text)
        text = re.sub(r"\s{2,}", " ", text).strip(" ,.-")

        text = self._dedupe_sentences(text)
        text = self._remove_immediate_repetition(text)
        text = self._apply_verbosity(text, verbosity)

        intro_hint = "Here is the direct answer:"
        if intent in {"analysis", "code", "planning"}:
            intro_hint = "Here is the structured breakdown:"
        elif intent in {"status", "question"}:
            intro_hint = "Here is the result:"

        text = self._ensure_structure(text, intro_hint)

        if cognitive_signature:
            text = f"{cognitive_signature} {text}".strip()

        return text.strip()
