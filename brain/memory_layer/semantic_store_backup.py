# brain/memory/semantic_store.py
import os
import json
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer
from typing import List

DEFAULT_INDEX = os.path.join("memory", "semantic.index")
DEFAULT_META = os.path.join("memory", "semantic_meta.json")
os.makedirs(os.path.dirname(DEFAULT_INDEX), exist_ok=True)

class SemanticStore:
    def __init__(self,
                 model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
                 index_path: str = DEFAULT_INDEX,
                 meta_path: str = DEFAULT_META):
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_sentence_embedding_dimension()
        self.index_path = index_path
        self.meta_path = meta_path

        if os.path.exists(index_path):
            self.index = faiss.read_index(index_path)
        else:
            self.index = faiss.IndexFlatL2(self.dim)

        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                self.meta = json.load(f)
        else:
            self.meta = []

    def _save(self):
        faiss.write_index(self.index, self.index_path)
        with open(self.meta_path, "w", encoding="utf-8") as f:
            json.dump(self.meta, f, indent=2, ensure_ascii=False)

    def add(self, text: str):
        emb = self.model.encode([text], convert_to_numpy=True, show_progress_bar=False)
        self.index.add(np.array(emb).astype("float32"))
        self.meta.append(text)
        self._save()

    def search(self, query: str, k: int = 5) -> List[str]:
        if len(self.meta) == 0:
            return []
        emb = self.model.encode([query], convert_to_numpy=True, show_progress_bar=False)
        D, I = self.index.search(np.array(emb).astype("float32"), k)
        results = []
        for idx in I[0]:
            if idx >= 0 and idx < len(self.meta):
                results.append(self.meta[idx])
        return results
