"""
Memory Optimizer: Advanced memory consolidation, deduplication, and caching.
Ensures memories stay high-quality and relevant without bloat.
"""

import json
import os
import time
import hashlib
from typing import List, Dict, Any, Tuple
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


class MemoryOptimizer:
    """Manages memory consolidation, deduplication, and quality control."""

    def __init__(self):
        self.seen_hashes = set()  # Track memory text hashes to avoid duplicates
        self.importance_cache = {}  # Cache query→memories importance ranking

    def deduplicate_text(self, text: str, existing_memories: List[str]) -> Tuple[bool, str]:
        """
        Check if text is a duplicate or near-duplicate of existing memories.
        
        Returns:
            (is_duplicate: bool, reason: str)
        """
        text_clean = text.strip().lower()
        text_hash = hashlib.md5(text_clean.encode()).hexdigest()

        if text_hash in self.seen_hashes:
            return True, "Exact hash match with previous memory"

        # Check semantic similarity with existing memories (simple token overlap)
        text_tokens = set(text_clean.split())
        for mem in existing_memories[-20:]:  # Check recent memories
            mem_tokens = set(mem.lower().split())
            overlap = len(text_tokens & mem_tokens)
            similarity = overlap / max(len(text_tokens), len(mem_tokens))
            if similarity > 0.75:  # 75% similar
                return True, f"Similar to recent memory ({similarity:.1%} overlap)"

        self.seen_hashes.add(text_hash)
        return False, "Unique"

    def score_importance(
        self,
        memory: str,
        query: str,
        context: Dict[str, Any] = None,
        recency_boost: float = 1.0,
    ) -> float:
        """
        Score a memory's importance/relevance to a query.
        Higher score = more relevant.

        Factors:
        - Token overlap with query
        - Recent boost (more recent = higher score)
        - Context relevance (if provided)
        """
        score = 0.0

        # 1) Token overlap (primary signal)
        memory_tokens = set(memory.lower().split())
        query_tokens = set(query.lower().split())
        if memory_tokens and query_tokens:
            overlap = len(memory_tokens & query_tokens)
            score += (overlap / len(query_tokens)) * 100

        # 2) Recency boost
        score *= recency_boost

        # 3) Length bonus (longer, more detailed memories are often better)
        if len(memory) > 50:
            score += 5

        return score

    def filter_low_quality_memories(self, memories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Remove low-quality or incomplete memories.
        
        Criteria for removal:
        - Empty or whitespace-only
        - Too short (<5 chars)
        - Looks like error/debug output
        """
        filtered = []
        for mem in memories:
            text = mem.get("text", "").strip()

            # Skip empty
            if not text:
                continue

            # Skip too short
            if len(text) < 5:
                logger.debug("Skipping very short memory: %s", text)
                continue

            # Skip error dumps / debug lines
            if any(marker in text for marker in ["Error:", "Traceback", "===", "DEBUG:"]):
                logger.debug("Skipping debug/error memory: %s", text[:50])
                continue

            filtered.append(mem)

        return filtered

    def rank_memories_by_importance(
        self, memories: List[str], query: str
    ) -> List[Tuple[str, float]]:
        """
        Rank memories by importance to a query.
        Returns list of (memory_text, importance_score) tuples, sorted descending.
        """
        ranked = []
        now = time.time()

        for i, mem in enumerate(memories):
            # Recency boost: more recent memories get higher boost
            age_seconds = now - time.time()  # Approximation
            recency_boost = 1.0 + (0.2 * (1 - min(i / len(memories), 1.0)))

            importance = self.score_importance(mem, query, recency_boost=recency_boost)
            ranked.append((mem, importance))

        # Sort descending by importance
        ranked.sort(key=lambda x: x[1], reverse=True)
        return ranked

    def get_salient_memories(
        self, memories: List[str], query: str, max_count: int = 3
    ) -> List[str]:
        """
        Return top N most salient/important memories for a query.
        """
        ranked = self.rank_memories_by_importance(memories, query)
        return [mem for mem, _ in ranked[:max_count]]

    def compress_memory_batch(
        self, memories: List[str], llama3_client=None
    ) -> List[str]:
        """
        Compress redundant memories into distilled facts.
        Requires llama3_client for summarization.
        """
        if not llama3_client or len(memories) < 5:
            return memories

        try:
            # Group similar memories
            groups = self._cluster_similar_memories(memories)

            compressed = []
            for group in groups:
                if len(group) > 2:
                    # Summarize group
                    combined = " ".join(group)
                    prompt = (
                        f"Compress these related memories into one concise fact:\n{combined}\n\nCompressed: "
                    )
                    result = llama3_client.generate(prompt).strip()
                    compressed.append(result)
                else:
                    # Keep as-is
                    compressed.extend(group)

            logger.info("Compressed %d memories into %d", len(memories), len(compressed))
            return compressed
        except Exception as e:
            logger.warning("Memory compression failed: %s", e)
            return memories

    def _cluster_similar_memories(self, memories: List[str]) -> List[List[str]]:
        """
        Simple clustering: group memories with high token overlap.
        """
        groups = []
        used = set()

        for i, mem in enumerate(memories):
            if i in used:
                continue

            group = [mem]
            mem_tokens = set(mem.lower().split())

            for j, other in enumerate(memories[i + 1 :], start=i + 1):
                if j in used:
                    continue

                other_tokens = set(other.lower().split())
                overlap = len(mem_tokens & other_tokens)
                similarity = overlap / max(len(mem_tokens), len(other_tokens))

                if similarity > 0.6:  # 60% similar = same group
                    group.append(other)
                    used.add(j)

            groups.append(group)
            used.add(i)

        return groups


class MemoryCleaner:
    """Periodic memory maintenance: cleanup, consolidation, quality checks."""

    def __init__(self, optimizer: MemoryOptimizer):
        self.optimizer = optimizer

    def clean_episodic_memories(self, memories: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Clean episodic memories: filter low-quality, remove duplicates, reorder.
        """
        # 1) Remove low-quality
        cleaned = self.optimizer.filter_low_quality_memories(memories)

        # 2) Deduplicate by content
        seen = set()
        deduped = []
        for mem in cleaned:
            text = mem.get("text", "").strip()
            if text not in seen:
                deduped.append(mem)
                seen.add(text)

        logger.info(
            "Cleaned %d memories → %d (removed %d low-quality/duplicates)",
            len(memories),
            len(deduped),
            len(memories) - len(deduped),
        )
        return deduped

    def enforce_memory_limits(
        self, memories: List[Dict[str, Any]], max_count: int = 500
    ) -> List[Dict[str, Any]]:
        """
        Enforce size limits:
        - If over limit, keep most recent + highest-quality
        - Prefer removing duplicates and very short items
        """
        if len(memories) <= max_count:
            return memories

        # Score each memory
        scored = []
        for i, mem in enumerate(memories):
            text = mem.get("text", "").strip()
            age_rank = i / len(memories)  # 0 = old, 1 = recent
            quality = len(text) / 100  # Longer = better
            importance = age_rank * 0.7 + quality * 0.3
            scored.append((importance, mem))

        # Keep top N by importance
        scored.sort(reverse=True)
        kept = [mem for _, mem in scored[:max_count]]

        logger.info(
            "Enforced memory limit: %d → %d (removed %d lowest-quality)",
            len(memories),
            len(kept),
            len(memories) - len(kept),
        )
        return kept
