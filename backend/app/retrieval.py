"""Thread-safe FAISS vector store with NumPy semantic & lexical fallbacks."""

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Any, Optional

import numpy as np

from .config import Settings
from .tools import LANGUAGE_TO_CODES

logger = logging.getLogger(__name__)

try:
    import faiss  # type: ignore
except (ImportError, OSError) as exc:
    faiss = None  # type: ignore
    logger.warning("FAISS unavailable (%s). Using NumPy/lexical fallback.", exc)

try:
    import torch
    from sentence_transformers import SentenceTransformer
except (ImportError, OSError) as exc:
    torch = None  # type: ignore
    SentenceTransformer = None  # type: ignore
    logger.warning(
        "SentenceTransformer unavailable (%s). Using lexical fallback.",
        exc,
    )


def _l2_normalize_rows(arr: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return (arr / norms).astype("float32")


class VectorStoreManager:
    """Singleton manager for all-MiniLM-L6-v2 embeddings and thread-safe FAISS/NumPy search."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._mutex = threading.Lock()
        self._unavailable_reason: Optional[str] = None
        self._model: Any = None
        self._index: Any = None
        self._numpy_matrix: Optional[np.ndarray] = None
        self._numpy_movies: list[dict[str, Any]] = []

        if torch is not None and SentenceTransformer is not None:
            try:
                torch.set_num_threads(2)
                self._model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
            except Exception as exc:
                self._unavailable_reason = f"Embedding model init failed: {exc}"
                logger.warning(self._unavailable_reason)
        else:
            self._unavailable_reason = (
                "SentenceTransformer unavailable on host; using lexical catalog search."
            )

        self._index, self._metadata = self._load_assets(
            settings.index_file, settings.metadata_file
        )
        self._known_ids: set[str] = {
            str(m["id"])
            for m in self._metadata.values()
            if isinstance(m, dict) and "id" in m
        }

        if faiss is None:
            if self._model is not None:
                self._unavailable_reason = (
                    "FAISS native DLL blocked on host; running in-memory NumPy semantic vector search."
                )
                self._build_numpy_fallback_index()
            else:
                self._unavailable_reason = (
                    "FAISS & SentenceTransformer blocked on host; running lexical catalog search."
                )

    @property
    def is_vector_ready(self) -> bool:
        return self._model is not None and (
            (self._index is not None and faiss is not None)
            or self._numpy_matrix is not None
        )

    @property
    def is_faiss_active(self) -> bool:
        return self._model is not None and self._index is not None and faiss is not None

    @property
    def unavailable_reason(self) -> Optional[str]:
        return self._unavailable_reason

    @staticmethod
    def _load_assets(
        index_path: Path, metadata_path: Path
    ) -> tuple[Any, dict[str, dict[str, Any]]]:
        metadata: dict[str, dict[str, Any]] = {}
        if metadata_path.exists():
            try:
                with metadata_path.open("r", encoding="utf-8") as f:
                    raw_meta = json.load(f)
                if isinstance(raw_meta, dict):
                    metadata = raw_meta
            except Exception:
                metadata = {}

        index: Any = None
        if faiss is not None:
            if index_path.exists():
                try:
                    index = faiss.read_index(str(index_path))
                except Exception:
                    index = faiss.IndexFlatL2(384)
            else:
                index = faiss.IndexFlatL2(384)

        return index, metadata

    def _build_numpy_fallback_index(self) -> None:
        """Build deduplicated in-memory normalized embedding matrix when FAISS DLL is blocked."""
        if self._model is None:
            return
        seen_ids: set[int] = set()
        unique_movies: list[dict[str, Any]] = []
        docs: list[str] = []
        for m in self._metadata.values():
            if not isinstance(m, dict) or not m.get("id"):
                continue
            m_id = int(m["id"])
            if m_id in seen_ids:
                continue
            seen_ids.add(m_id)
            unique_movies.append(dict(m))
            docs.append(
                f"{m.get('title', '')} {m.get('genres', '')} {m.get('overview', '')}".strip()
            )
        if docs:
            vecs = self._model.encode(docs, convert_to_numpy=True)
            self._numpy_matrix = _l2_normalize_rows(np.asarray(vecs, dtype="float32"))
            self._numpy_movies = unique_movies

    @property
    def known_ids(self) -> set[str]:
        """Thread-safe snapshot of currently indexed TMDB movie IDs."""
        with self._mutex:
            return set(self._known_ids)

    @staticmethod
    def distance_to_match_score(l2_dist: float) -> int:
        """Convert Euclidean L2 distance on unit vectors into a 60–99% match badge."""
        cosine = max(0.0, min(1.0, 1.0 - (l2_dist ** 2) / 2.0))
        return max(60, min(99, round(52 + cosine * 50)))

    def get_movie_from_store(self, movie_id: int) -> dict[str, Any] | None:
        """Look up a movie directly in local metadata by TMDB ID."""
        target = str(movie_id)
        with self._mutex:
            for m in self._metadata.values():
                if isinstance(m, dict) and str(m.get("id")) == target:
                    return dict(m)
        return None

    def find_movie_by_title(self, title: str) -> dict[str, Any] | None:
        """Find best matching movie in local metadata by title (for offline fallback)."""
        q = title.strip().lower()
        if not q:
            return None
        with self._mutex:
            items = [dict(m) for m in self._metadata.values() if isinstance(m, dict) and m.get("id")]
        exact = next((m for m in items if (m.get("title") or "").strip().lower() == q), None)
        if exact:
            return exact
        partial = [m for m in items if q in (m.get("title") or "").lower()]
        if partial:
            return max(partial, key=lambda m: float(m.get("popularity") or 0.0))
        return None

    def get_popular_movies(
        self, limit: int = 16, language: str = "All Languages"
    ) -> list[dict[str, Any]]:
        """Return deduplicated popular movies from local catalog as trending fallback."""
        with self._mutex:
            items = list(self._metadata.values())
        seen: set[int] = set()
        unique: list[dict[str, Any]] = []
        allowed_codes = LANGUAGE_TO_CODES.get(language) if language != "All Languages" else None
        for m in items:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            m_id = int(m["id"])
            if m_id in seen:
                continue
            if allowed_codes and (m.get("orig_lang") or "").lower() not in allowed_codes:
                continue
            seen.add(m_id)
            unique.append(dict(m))
        unique.sort(key=lambda m: float(m.get("popularity") or 0.0), reverse=True)
        return unique[:limit]

    def _lexical_fallback_search(self, vibe_prompt: str, k: int) -> list[dict[str, Any]]:
        """Token-overlap fallback over movie_metadata.json when embeddings are unavailable."""
        tokens = {t for t in re.findall(r"[a-z0-9]{3,}", vibe_prompt.lower())}
        with self._mutex:
            items = list(self._metadata.values())

        seen_ids: set[int] = set()
        scored: list[tuple[int, float, dict[str, Any]]] = []
        for m in items:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            m_id = int(m["id"])
            if m_id in seen_ids:
                continue
            seen_ids.add(m_id)
            haystack = f"{m.get('title', '')} {m.get('genres', '')} {m.get('overview', '')}".lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits > 0:
                scored.append((hits, float(m.get("popularity") or 0.0), m))

        scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
        results: list[dict[str, Any]] = []
        for hits, _, m in scored[:k]:
            dist = max(0.45, 0.90 - min(hits, 5) * 0.08)
            m_copy = dict(m)
            m_copy["match_score"] = self.distance_to_match_score(dist)
            results.append({"movie": m_copy, "distance": dist})
        return results

    def query_local(self, vibe_prompt: str, k: int = 20) -> list[dict[str, Any]]:
        """Query local FAISS index (or NumPy semantic / lexical fallback)."""
        if self._model is None:
            return self._lexical_fallback_search(vibe_prompt, k)

        q_vec = _l2_normalize_rows(
            np.asarray(self._model.encode([vibe_prompt], convert_to_numpy=True), dtype="float32")
        )

        if self.is_faiss_active:
            with self._mutex:
                if self._index.ntotal == 0:
                    return []
                fetch_k = min(max(k * 2, k), self._index.ntotal)
                distances, indices = self._index.search(q_vec, fetch_k)

                seen_ids: set[int] = set()
                candidates: list[dict[str, Any]] = []
                for idx, sq_dist in zip(indices[0], distances[0]):
                    if idx == -1:
                        continue
                    m_obj = self._metadata.get(str(idx))
                    if not isinstance(m_obj, dict) or not m_obj.get("id"):
                        continue
                    m_id = int(m_obj["id"])
                    if m_id in seen_ids:
                        continue
                    seen_ids.add(m_id)

                    l2_dist = float(np.sqrt(max(0.0, float(sq_dist))))
                    movie_copy = dict(m_obj)
                    movie_copy["match_score"] = self.distance_to_match_score(l2_dist)
                    candidates.append({"movie": movie_copy, "distance": l2_dist})
                    if len(candidates) >= k:
                        break
                return candidates

        # NumPy semantic vector search fallback when FAISS DLL is blocked
        with self._mutex:
            if self._numpy_matrix is None or not self._numpy_movies:
                return self._lexical_fallback_search(vibe_prompt, k)
            dists = np.linalg.norm(self._numpy_matrix - q_vec[0], axis=1)
            top_indices = np.argsort(dists)[:k]
            return [
                {
                    "movie": {
                        **dict(self._numpy_movies[int(idx)]),
                        "match_score": self.distance_to_match_score(float(dists[int(idx)])),
                    },
                    "distance": float(dists[int(idx)]),
                }
                for idx in top_indices
            ]

    def score_live_movies(
        self, vibe_prompt: str, live_movies: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Batch-encode live TMDb movies or return neutral scores in degraded mode."""
        if not live_movies:
            return []

        if self._model is None:
            return [
                {"movie": {**dict(movie), "match_score": 78}, "distance": 0.65}
                for movie in live_movies
            ]

        docs = [
            f"{m.get('title', '')} {m.get('genres', '')} {m.get('overview', '')}".strip()
            for m in live_movies
        ]
        vecs = _l2_normalize_rows(
            np.asarray(self._model.encode([vibe_prompt] + docs, convert_to_numpy=True), dtype="float32")
        )

        q_vec = vecs[0]
        scored: list[dict[str, Any]] = []
        for movie, m_vec in zip(live_movies, vecs[1:]):
            l2_dist = float(np.linalg.norm(q_vec - m_vec))
            movie_copy = dict(movie)
            movie_copy["match_score"] = self.distance_to_match_score(l2_dist)
            scored.append({"movie": movie_copy, "distance": l2_dist})
        return scored

    def append_movies_mutex(self, movies: list[dict[str, Any]]) -> int:
        """Safely embed and persist unseen movies under INDEX_MUTEX when FAISS is active."""
        if not self.is_faiss_active:
            return 0

        to_add: list[tuple[str, dict[str, Any], str]] = []
        with self._mutex:
            for movie_obj in movies:
                if not isinstance(movie_obj, dict) or not movie_obj.get("id"):
                    continue
                m_id_str = str(movie_obj["id"])
                if m_id_str in self._known_ids:
                    continue
                clean_obj = dict(movie_obj)
                clean_obj.pop("vibe_reason", None)
                clean_obj.pop("match_score", None)
                doc = f"{clean_obj.get('title', '')} {clean_obj.get('genres', '')} {clean_obj.get('overview', '')}".strip()
                to_add.append((m_id_str, clean_obj, doc))

        if not to_add:
            return 0

        docs = [item[2] for item in to_add]
        vecs = _l2_normalize_rows(
            np.asarray(self._model.encode(docs, convert_to_numpy=True), dtype="float32")
        )

        added_count = 0
        with self._mutex:
            for i, (m_id_str, clean_obj, _) in enumerate(to_add):
                if m_id_str in self._known_ids:
                    continue
                new_faiss_id = self._index.ntotal
                self._index.add(vecs[i : i + 1])
                self._metadata[str(new_faiss_id)] = clean_obj
                self._known_ids.add(m_id_str)
                added_count += 1

            if added_count > 0:
                self._atomic_persist_unlocked()

        return added_count

    def _atomic_persist_unlocked(self) -> None:
        """Persist FAISS index and JSON metadata atomically (caller must hold _mutex)."""
        if faiss is None or self._index is None:
            return
        try:
            idx_tmp = f"{self._settings.index_file}.tmp"
            meta_tmp = f"{self._settings.metadata_file}.tmp"
            faiss.write_index(self._index, idx_tmp)
            with open(meta_tmp, "w", encoding="utf-8") as f:
                json.dump(self._metadata, f, indent=2)
            os.replace(idx_tmp, self._settings.index_file)
            os.replace(meta_tmp, self._settings.metadata_file)
        except Exception:
            pass
