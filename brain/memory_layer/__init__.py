# brain/memory/__init__.py
# Public exports for memory package. Keeps backward/forward compatibility.

from .episodic_store import EpisodicStore
from .semantic_store import SemanticStore
from .summarizer import Summarizer

# Backwards-compatibility aliases: some modules expect EpisodicMemory name,
# others expect EpisodicStore. Accept both.
EpisodicMemory = EpisodicStore

__all__ = [
    "EpisodicStore",
    "EpisodicMemory",
    "SemanticStore",
    "Summarizer",
]
