"""
Advanced Memory Retriever: Orchestrates semantic + episodic retrieval
with importance scoring, deduplication, and quality filtering.
"""

import logging
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass

from brain.memory_layer.episodic_store import EpisodicStore
from brain.memory_layer.semantic_store import SemanticStore
from brain.memory_layer.memory_optimizer import MemoryOptimizer, MemoryCleaner

logger = logging.getLogger(__name__)


@dataclass
class MemoryHit:
    """Single retrieved memory with metadata."""

    text: str
    source: str  # "episodic" or "semantic"
    similarity: float  # 0-1, relevance score
    recency: float  # 0-1, based on time
    combined_score: float  # Final ranking score
    timestamp: Optional[float] = None


class AdvancedMemoryRetriever:
    """
    Unified memory retrieval combining episodic and semantic stores.
    
    Features:
    - Dual-path retrieval (recent events + semantic search)
    - Importance ranking
    - Deduplication
    - Quality filtering
    - Configurable weighting
    """

    def __init__(
        self,
        episodic_path: str = None,
        semantic_index_path: str = None,
        semantic_meta_path: str = None,
        weight_recency: float = 0.3,
        weight_similarity: float = 0.4,
        weight_length: float = 0.3,
    ):
        """
        Args:
            episodic_path: Path to episodic store JSON
            semantic_index_path: Path to FAISS index
            semantic_meta_path: Path to semantic metadata
            weight_recency: How much recent events are preferred (0-1)
            weight_similarity: How much vector similarity matters (0-1)
            weight_length: How much detail/length matters (0-1)
        """
        self.episodic = EpisodicStore(path=episodic_path) if episodic_path else EpisodicStore()
        self.semantic = SemanticStore(
            index_path=semantic_index_path, meta_path=semantic_meta_path
        )
        self.optimizer = MemoryOptimizer()
        self.cleaner = MemoryCleaner(self.optimizer)

        # Weighting for combined scoring
        total_weight = weight_recency + weight_similarity + weight_length
        self.weight_recency = weight_recency / total_weight
        self.weight_similarity = weight_similarity / total_weight
        self.weight_length = weight_length / total_weight

        logger.info(
            "AdvancedMemoryRetriever initialized (recency=%.2f, similarity=%.2f, length=%.2f)",
            self.weight_recency,
            self.weight_similarity,
            self.weight_length,
        )

    def recall(
        self, query: str, top_k: int = 5, include_episodic: bool = True
    ) -> List["Doc"]:
        """
        Retrieve relevant memories (episodic + semantic).
        
        Args:
            query: Search query
            top_k: Number of results
            include_episodic: Include recent events
        
        Returns:
            List of Doc objects (for orchestrator compatibility)
        """
        hits = self._retrieve_advanced(query, top_k=top_k, include_episodic=include_episodic)
        return [Doc(hit.text) for hit in hits]

    def recall_ranked(
        self, query: str, top_k: int = 5, include_episodic: bool = True
    ) -> List[Tuple[str, float]]:
        """
        Retrieve with ranking scores.
        
        Returns:
            List of (memory_text, combined_score) tuples
        """
        hits = self._retrieve_advanced(query, top_k=top_k, include_episodic=include_episodic)
        return [(hit.text, hit.combined_score) for hit in hits]

    def _retrieve_advanced(
        self, query: str, top_k: int = 5, include_episodic: bool = True
    ) -> List[MemoryHit]:
        """
        Internal advanced retrieval with scoring.
        """
        hits = []

        # 1) Semantic search (always)
        semantic_results = self.semantic.search_ranked(query, k=top_k * 2)
        for text, vector_sim, recency_boost in semantic_results:
            hit = self._score_memory(
                text, query, source="semantic", vector_similarity=vector_sim
            )
            hits.append(hit)

        # 2) Episodic search (if enabled)
        if include_episodic:
            recent_memories = self.episodic.fetch_recent_memories(limit=top_k)
            for text in recent_memories:
                hit = self._score_memory(text, query, source="episodic")
                hits.append(hit)

        # 3) Deduplicate (keep highest score per text)
        hits_dedup = self._deduplicate_hits(hits)

        # 4) Sort by combined score
        hits_dedup.sort(key=lambda h: h.combined_score, reverse=True)

        # 5) Return top K
        return hits_dedup[:top_k]

    def _score_memory(
        self,
        text: str,
        query: str,
        source: str = "unknown",
        vector_similarity: float = 0.0,
        timestamp: Optional[float] = None,
    ) -> MemoryHit:
        """
        Score a single memory on multiple dimensions.
        """
        import time

        # Token overlap (semantic relevance)
        query_tokens = set(query.lower().split())
        text_tokens = set(text.lower().split())
        token_overlap = len(query_tokens & text_tokens) / max(len(query_tokens), 1)

        # Length score (longer = more detailed)
        length_score = min(len(text) / 200, 1.0)  # Cap at 200 chars

        # Recency score
        if timestamp:
            age_seconds = time.time() - timestamp
            recency_score = max(1.0 - (age_seconds / (24 * 3600)), 0.0)  # 1.0 = now, 0 = 1day old
        else:
            recency_score = 0.5  # Neutral if unknown

        # Combined score
        combined_score = (
            self.weight_recency * recency_score
            + self.weight_similarity * (vector_similarity or token_overlap)
            + self.weight_length * length_score
        )

        return MemoryHit(
            text=text,
            source=source,
            similarity=vector_similarity or token_overlap,
            recency=recency_score,
            combined_score=combined_score,
            timestamp=timestamp,
        )

    def _deduplicate_hits(self, hits: List[MemoryHit]) -> List[MemoryHit]:
        """Remove duplicate memories, keeping highest score."""
        seen = {}
        for hit in hits:
            # Normalize text for comparison
            key = hit.text.strip().lower()
            if key not in seen or hit.combined_score > seen[key].combined_score:
                seen[key] = hit

        return list(seen.values())

    def add_memory(self, text: str, store_episodic: bool = True, store_semantic: bool = True) -> bool:
        """Add memory to one or both stores."""
        added = False

        if store_episodic:
            if self.episodic.add_event(text):
                added = True

        if store_semantic:
            if self.semantic.add(text):
                added = True

        return added

    def maintenance(self, clean_episodic: bool = True, compress_semantic: bool = False) -> Dict[str, Any]:
        """
        Run memory maintenance: cleanup, dedup, compression.
        
        Returns:
            Stats about what was cleaned/optimized.
        """
        stats = {"cleaned": 0, "compressed": 0}

        if clean_episodic:
            data = self.episodic._load()
            cleaned = self.cleaner.clean_episodic_memories(data)
            stats["cleaned"] = len(data) - len(cleaned)
            self.episodic._save(cleaned)

        if compress_semantic:
            # TODO: Implement semantic compression with LLM
            pass

        logger.info("Memory maintenance completed: %s", stats)
        return stats

    def get_stats(self) -> Dict[str, Any]:
        """Get memory system statistics."""
        return {
            "episodic": self.episodic.get_memory_stats(),
            "semantic": {
                "total": self.semantic.get_memory_count(),
            },
        }


class Doc:
    """Document wrapper for orchestrator compatibility."""

    def __init__(self, text: str):
        self.page_content = text
