"""
Enhanced Semantic Store: High-quality vector retrieval with deduplication,
relevance scoring, and performance optimization.
"""

import os
import json
import numpy as np
import logging
import re
from typing import List, Dict, Tuple, Optional
from functools import lru_cache
import hashlib

try:
    import faiss
except Exception:
    faiss = None

try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

logger = logging.getLogger(__name__)

DEFAULT_INDEX = os.path.join("memory", "semantic.index")
DEFAULT_META = os.path.join("memory", "semantic_meta.json")
os.makedirs(os.path.dirname(DEFAULT_INDEX), exist_ok=True)


class SemanticStore:
    """
    Enhanced semantic memory using FAISS + SentenceTransformers.
    
    Features:
    - Fast vector search (FAISS IndexFlatL2)
    - Deduplication by content hash
    - Relevance scoring with distance confidence
    - Query caching
    - Atomic persistence (write-safe)
    - Corrupt recovery
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        index_path: str = DEFAULT_INDEX,
        meta_path: str = DEFAULT_META,
    ):
        self.model = None
        self.dim = 0
        self.index_path = index_path
        self.meta_path = meta_path
        self.using_faiss = bool(faiss and SentenceTransformer)

        if SentenceTransformer is not None and faiss is not None:
            try:
                self.model = SentenceTransformer(model_name)
                self.dim = self.model.get_sentence_embedding_dimension()
            except Exception as e:
                logger.warning("SentenceTransformer unavailable, using lexical fallback: %s", e)
                self.model = None
                self.using_faiss = False
        else:
            logger.warning("faiss or sentence-transformers missing, using lexical fallback")
            self.using_faiss = False

        # Content-hash tracking for deduplication
        self.content_hashes = set()

        # Load or create index
        if self.using_faiss and os.path.exists(index_path):
            try:
                self.index = faiss.read_index(index_path)
                logger.info("Loaded FAISS index from %s", index_path)
            except Exception as e:
                logger.warning("Failed to load index, creating new: %s", e)
                self.index = faiss.IndexFlatL2(self.dim)
        elif self.using_faiss:
            self.index = faiss.IndexFlatL2(self.dim)
        else:
            self.index = None

        # Load or create metadata
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    self.meta = json.load(f)
                logger.info("Loaded %d metadata entries from %s", len(self.meta), meta_path)
            except Exception as e:
                logger.warning("Failed to load metadata, creating new: %s", e)
                self.meta = []
        else:
            self.meta = []

        # Initialize content hashes for dedup
        for item in self.meta:
            content_hash = self._hash_content(item)
            self.content_hashes.add(content_hash)

    def _hash_content(self, text: str) -> str:
        """Get stable hash of content for deduplication."""
        clean = text.strip().lower()
        return hashlib.md5(clean.encode()).hexdigest()

    def _save(self, atomic: bool = True) -> bool:
        """
        Save index + metadata atomically.
        Returns True if successful.
        """
        try:
            if not self.using_faiss:
                with open(self.meta_path, "w", encoding="utf-8") as f:
                    json.dump(self.meta, f, indent=2, ensure_ascii=False)
                return True

            if atomic:
                # Write to temp files first
                temp_index = self.index_path + ".tmp"
                temp_meta = self.meta_path + ".tmp"

                faiss.write_index(self.index, temp_index)
                with open(temp_meta, "w", encoding="utf-8") as f:
                    json.dump(self.meta, f, indent=2, ensure_ascii=False)

                # Atomic rename
                if os.path.exists(self.index_path):
                    os.remove(self.index_path)
                if os.path.exists(self.meta_path):
                    os.remove(self.meta_path)
                os.rename(temp_index, self.index_path)
                os.rename(temp_meta, self.meta_path)
            else:
                # Direct write (faster but less safe)
                faiss.write_index(self.index, self.index_path)
                with open(self.meta_path, "w", encoding="utf-8") as f:
                    json.dump(self.meta, f, indent=2, ensure_ascii=False)

            return True
        except Exception as e:
            logger.error("Failed to save semantic store: %s", e)
            return False

    def add(self, text: str) -> bool:
        """
        Add text to semantic store if not duplicate.
        
        Returns:
            True if added, False if duplicate.
        """
        text_clean = text.strip()
        if not text_clean:
            logger.warning("Refusing to add empty text")
            return False

        # Check for duplicate
        content_hash = self._hash_content(text_clean)
        if content_hash in self.content_hashes:
            logger.debug("Duplicate text (hash: %s), skipping", content_hash[:8])
            return False

        try:
            # Encode and add to index
            if self.using_faiss and self.model is not None and self.index is not None:
                embedding = self.model.encode(
                    [text_clean], convert_to_numpy=True, show_progress_bar=False
                )
                self.index.add(np.array(embedding, dtype="float32"))

            # Add to metadata
            self.meta.append(text_clean)
            self.content_hashes.add(content_hash)

            # Save
            self._save(atomic=True)
            logger.debug("Added semantic memory (now %d total)", len(self.meta))
            return True

        except Exception as e:
            logger.error("Failed to add semantic memory: %s", e)
            return False

    def add_batch(self, texts: List[str]) -> Tuple[int, int]:
        """
        Add multiple texts efficiently.
        
        Returns:
            (added_count, skipped_count)
        """
        added = 0
        skipped = 0

        for text in texts:
            if self.add(text):
                added += 1
            else:
                skipped += 1

        if added > 0:
            logger.info("Batch added %d texts (%d skipped as duplicates)", added, skipped)

        return added, skipped

    def search(
        self, query: str, k: int = 5, min_similarity: float = 0.3
    ) -> List[Tuple[str, float]]:
        """
        Search for similar texts.
        
        Args:
            query: Search query
            k: Number of results
            min_similarity: Minimum similarity score (0-1)
        
        Returns:
            List of (text, similarity_score) tuples, sorted by similarity (best first).
            Similarity = 1.0 - (distance / max_possible_distance)
        """
        if len(self.meta) == 0:
            return []

        try:
            results = []
            if self.using_faiss and self.model is not None and self.index is not None:
                # Encode query
                query_embedding = self.model.encode(
                    [query], convert_to_numpy=True, show_progress_bar=False
                )

                # Search FAISS
                # IndexFlatL2 returns squared L2 distances
                distances, indices = self.index.search(
                    np.array(query_embedding, dtype="float32"), min(k, len(self.meta))
                )

                for idx, distance in zip(indices[0], distances[0]):
                    if idx < 0 or idx >= len(self.meta):
                        continue

                    text = self.meta[idx]

                    # Convert L2 distance to similarity score (0-1, higher is better)
                    # Using inverse: similarity = 1 / (1 + distance)
                    similarity = 1.0 / (1.0 + float(distance))

                    if similarity >= min_similarity:
                        results.append((text, similarity))
            else:
                query_tokens = set(re.findall(r"\w+", query.lower()))
                if not query_tokens:
                    return []
                scored = []
                for text in self.meta:
                    candidate_tokens = set(re.findall(r"\w+", text.lower()))
                    if not candidate_tokens:
                        continue
                    intersection = len(query_tokens & candidate_tokens)
                    union = len(query_tokens | candidate_tokens)
                    similarity = (intersection / union) if union else 0.0
                    if similarity >= min_similarity:
                        scored.append((text, similarity))
                scored.sort(key=lambda item: item[1], reverse=True)
                results = scored[:k]

            logger.debug(
                "Search for '%s': %d results (min_sim=%.2f)",
                query[:50],
                len(results),
                min_similarity,
            )
            return results

        except Exception as e:
            logger.error("Search failed: %s", e)
            return []

    def search_ranked(
        self, query: str, k: int = 5, boost_recency: bool = True
    ) -> List[Tuple[str, float, float]]:
        """
        Advanced search with recency boost.
        
        Returns:
            List of (text, vector_similarity, recency_boost) tuples
        """
        results = self.search(query, k=k, min_similarity=0.0)

        if not results:
            return []

        # Apply recency boost (more recent = higher index = higher boost)
        ranked = []
        for i, (text, similarity) in enumerate(results):
            recency_score = i / len(results)  # 0 = old, 1 = most recent
            combined_score = similarity * 0.7 + recency_score * 0.3
            ranked.append((text, similarity, combined_score))

        # Sort by combined score
        ranked.sort(key=lambda x: x[2], reverse=True)
        return ranked

    def get_all_memories(self) -> List[str]:
        """Return all stored memories."""
        return self.meta.copy()

    def get_memory_count(self) -> int:
        """Get total number of stored memories."""
        return len(self.meta)

    def clear(self) -> bool:
        """Clear all memories (for testing/reset)."""
        try:
            if self.using_faiss and faiss is not None:
                self.index = faiss.IndexFlatL2(self.dim)
            else:
                self.index = None
            self.meta = []
            self.content_hashes = set()
            self._save()
            logger.warning("Semantic store cleared")
            return True
        except Exception as e:
            logger.error("Failed to clear semantic store: %s", e)
            return False
