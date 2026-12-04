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
from .tools import (
    LANGUAGE_TO_CODES,
    build_title_query_variants,
    extract_installment_order,
    is_exact_title_match,
    is_franchise_or_subtitle_match,
    normalize_title_text,
)

logger = logging.getLogger(__name__)

# Loaded lazily ONLY when ENABLE_LOCAL_EMBEDDINGS=true so 512MB free-tier hosts stay fast and lean.
faiss: Any = None
torch: Any = None
SentenceTransformer: Any = None


def _has_valid_poster(movie: dict[str, Any]) -> bool:
    """Reject catalog entries without a real HTTP(S) poster or with synthetic test fixtures."""
    if not isinstance(movie, dict):
        return False
    poster = str(movie.get("poster") or "").strip()
    if not poster.startswith(("https://", "http://")):
        return False
    lowered = poster.lower()
    if lowered.endswith(("/", "/null", "/none", "/undefined")):
        return False
    if any(bad in lowered for bad in ("placeholder", "no-poster", "no_poster", "no-image", "wr33l29b8290918392")):
        return False
    overview = str(movie.get("overview") or "").strip()
    if overview.startswith("Target movie search result for "):
        return False
    return True


def _l2_normalize_rows(arr: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return (arr / norms).astype("float32")


class VectorStoreManager:
    """Singleton manager for all-MiniLM-L6-v2 embeddings and thread-safe FAISS/NumPy search."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._mutex = threading.Lock()
        self._model_lock = threading.Lock()
        self._unavailable_reason: Optional[str] = None
        self._model: Any = None
        self._model_attempted: bool = False
        self._enable_local_embeddings: bool = os.getenv(
            "ENABLE_LOCAL_EMBEDDINGS", "false"
        ).strip().lower() in ("1", "true", "yes")
        self._index: Any = None
        self._numpy_matrix: Optional[np.ndarray] = None
        self._numpy_movies: list[dict[str, Any]] = []

        self._index, self._metadata = self._load_assets(
            settings.index_file,
            settings.metadata_file,
            load_faiss=self._enable_local_embeddings,
        )
        self._known_ids: set[str] = {
            str(m["id"])
            for m in self._metadata.values()
            if isinstance(m, dict) and "id" in m
        }

        if not self._enable_local_embeddings:
            self._unavailable_reason = (
                "Lightweight fast mode active (ENABLE_LOCAL_EMBEDDINGS=false); using TMDB + Groq + lexical catalog search."
            )

    @property
    def local_embeddings_enabled(self) -> bool:
        return self._enable_local_embeddings

    def _ensure_model(self) -> Any:
        """Opt-in lazy loader for SentenceTransformer + FAISS (only when ENABLE_LOCAL_EMBEDDINGS=true)."""
        global faiss, torch, SentenceTransformer
        if not self._enable_local_embeddings or self._model is not None or self._model_attempted:
            return self._model
        with self._model_lock:
            if not self._enable_local_embeddings or self._model is not None or self._model_attempted:
                return self._model
            self._model_attempted = True
            try:
                if torch is None or SentenceTransformer is None:
                    import torch as _torch
                    from sentence_transformers import SentenceTransformer as _ST

                    torch = _torch
                    SentenceTransformer = _ST
                if faiss is None:
                    try:
                        import faiss as _faiss  # type: ignore

                        faiss = _faiss
                    except (ImportError, OSError):
                        faiss = None
                torch.set_num_threads(1)
                self._model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
                if faiss is not None and self._index is None:
                    if self._settings.index_file.exists():
                        try:
                            self._index = faiss.read_index(str(self._settings.index_file))
                        except Exception:
                            self._index = faiss.IndexFlatL2(384)
                    else:
                        self._index = faiss.IndexFlatL2(384)
                if (faiss is None or self._index is None or self._index.ntotal == 0) and self._metadata:
                    self._build_numpy_fallback_index()
            except Exception as exc:
                self._unavailable_reason = f"Embedding model init failed: {exc}"
                logger.warning(self._unavailable_reason)
            return self._model

    @property
    def is_vector_ready(self) -> bool:
        if not self._enable_local_embeddings:
            return False
        if not self._model_attempted:
            return bool(self._metadata) or self._settings.index_file.exists()
        return self._model is not None and (
            (self._index is not None and faiss is not None)
            or self._numpy_matrix is not None
        )

    @property
    def is_faiss_active(self) -> bool:
        return (
            self._enable_local_embeddings
            and faiss is not None
            and self._index is not None
            and (self._model is not None or not self._model_attempted)
        )

    @property
    def unavailable_reason(self) -> Optional[str]:
        return self._unavailable_reason

    @staticmethod
    def _load_assets(
        index_path: Path,
        metadata_path: Path,
        load_faiss: bool = False,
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
        if load_faiss and faiss is not None:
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

    def find_movies_by_title(
        self, title: str, language: str = "All Languages"
    ) -> tuple[list[dict[str, Any]], str]:
        """Find all distinct valid-poster catalog movies matching sanitized title variants."""
        variants = build_title_query_variants(title)
        if not variants:
            return [], ""

        preferred_codes = (
            LANGUAGE_TO_CODES.get(language) if language != "All Languages" else None
        )
        with self._mutex:
            raw_items = [
                dict(m)
                for m in self._metadata.values()
                if isinstance(m, dict) and m.get("id") and _has_valid_poster(m)
            ]

        seen_ids: set[int] = set()
        items: list[dict[str, Any]] = []
        for m in raw_items:
            m_id = int(m["id"])
            if m_id not in seen_ids:
                seen_ids.add(m_id)
                items.append(m)

        def rank_key(m: dict[str, Any]) -> tuple[int, float, float]:
            lang_hit = int(
                bool(preferred_codes)
                and (m.get("orig_lang") or "").lower() in preferred_codes
            )
            return (
                lang_hit,
                float(m.get("popularity") or 0.0),
                float(m.get("rating") or 0.0),
            )

        for variant in variants:
            exact = [
                m
                for m in items
                if is_exact_title_match(m.get("title") or "", variant)
            ]
            if exact:
                exact.sort(key=rank_key, reverse=True)
                return exact, variant

        for variant in variants:
            franchise = [
                m
                for m in items
                if is_franchise_or_subtitle_match(m.get("title") or "", variant)
            ]
            if franchise:
                franchise.sort(
                    key=lambda m: extract_installment_order(m.get("title") or "", m.get("year"))
                )
                return franchise[:8], variant

        return [], variants[0]

    def find_movie_by_title(
        self, title: str, language: str = "All Languages"
    ) -> dict[str, Any] | None:
        """Find best matching valid-poster movie in local metadata by title."""
        matches, _ = self.find_movies_by_title(title, language)
        return matches[0] if matches else None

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
            if not isinstance(m, dict) or not m.get("id") or not _has_valid_poster(m):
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
        """Fast keyword/genre/title fallback over movie_metadata.json when local embeddings are off."""
        tokens = [t for t in re.findall(r"[a-z0-9]{2,}", vibe_prompt.lower()) if t not in {"the", "and", "with", "for", "like", "movie", "film", "movies"}]
        with self._mutex:
            items = list(self._metadata.values())

        seen_ids: set[int] = set()
        scored: list[tuple[float, float, float, dict[str, Any]]] = []
        for m in items:
            if not isinstance(m, dict) or not m.get("id") or not _has_valid_poster(m):
                continue
            m_id = int(m["id"])
            if m_id in seen_ids:
                continue
            seen_ids.add(m_id)
            title_l = str(m.get("title") or "").lower()
            genres_l = str(m.get("genres") or "").lower()
            overview_l = str(m.get("overview") or "").lower()
            score = 0.0
            for tok in tokens:
                if tok in title_l:
                    score += 3.0
                if tok in genres_l:
                    score += 2.0
                if tok in overview_l:
                    score += 1.0
            if score > 0:
                scored.append((score, float(m.get("rating") or 0.0), float(m.get("popularity") or 0.0), m))

        scored.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
        results: list[dict[str, Any]] = []
        for score, _, _, m in scored[:k]:
            dist = max(0.28, 0.84 - min(score, 8.0) * 0.07)
            m_copy = dict(m)
            m_copy["match_score"] = self.distance_to_match_score(dist)
            results.append({"movie": m_copy, "distance": dist})
        return results

    def query_local(self, vibe_prompt: str, k: int = 20) -> list[dict[str, Any]]:
        """Query local FAISS index (or NumPy semantic / lexical fallback)."""
        model = self._ensure_model()
        if model is None:
            return self._lexical_fallback_search(vibe_prompt, k)

        q_vec = _l2_normalize_rows(
            np.asarray(model.encode([vibe_prompt], convert_to_numpy=True), dtype="float32")
        )

        if self.is_faiss_active:
            with self._mutex:
                if self._index.ntotal > 0:
                    fetch_k = min(max(k * 2, k), self._index.ntotal)
                    distances, indices = self._index.search(q_vec, fetch_k)

                    seen_ids: set[int] = set()
                    candidates: list[dict[str, Any]] = []
                    for idx, sq_dist in zip(indices[0], distances[0]):
                        if idx == -1:
                            continue
                        m_obj = self._metadata.get(str(idx))
                        if not isinstance(m_obj, dict) or not m_obj.get("id") or not _has_valid_poster(m_obj):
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
                    if candidates:
                        return candidates

        # NumPy semantic vector search fallback when FAISS DLL is blocked
        with self._mutex:
            if self._numpy_matrix is None or not self._numpy_movies:
                return self._lexical_fallback_search(vibe_prompt, k)
            dists = np.linalg.norm(self._numpy_matrix - q_vec[0], axis=1)
            sorted_indices = np.argsort(dists)
            candidates: list[dict[str, Any]] = []
            seen_ids: set[int] = set()
            for idx in sorted_indices:
                m_obj = self._numpy_movies[int(idx)]
                if not _has_valid_poster(m_obj):
                    continue
                m_id = int(m_obj["id"])
                if m_id in seen_ids:
                    continue
                seen_ids.add(m_id)
                l2_dist = float(dists[int(idx)])
                candidates.append(
                    {
                        "movie": {
                            **dict(m_obj),
                            "match_score": self.distance_to_match_score(l2_dist),
                        },
                        "distance": l2_dist,
                    }
                )
                if len(candidates) >= k:
                    break
            return candidates

    def score_live_movies(
        self, vibe_prompt: str, live_movies: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Batch-encode live TMDb movies or return neutral scores in degraded mode."""
        if not live_movies:
            return []

        model = self._ensure_model()
        if model is None:
            tokens = [t for t in re.findall(r"[a-z0-9]{2,}", vibe_prompt.lower()) if t not in {"the", "and", "with", "for", "like", "movie", "film", "movies"}]
            lexical_scored: list[dict[str, Any]] = []
            for movie in live_movies:
                title_l = str(movie.get("title") or "").lower()
                genres_l = str(movie.get("genres") or "").lower()
                overview_l = str(movie.get("overview") or "").lower()
                hits = sum(
                    (3.0 if tok in title_l else 0.0)
                    + (2.0 if tok in genres_l else 0.0)
                    + (1.0 if tok in overview_l else 0.0)
                    for tok in tokens
                )
                dist = max(0.32, 0.72 - min(hits, 6.0) * 0.06)
                lexical_scored.append(
                    {
                        "movie": {**dict(movie), "match_score": self.distance_to_match_score(dist)},
                        "distance": dist,
                    }
                )
            return lexical_scored

        docs = [
            f"{m.get('title', '')} {m.get('genres', '')} {m.get('overview', '')}".strip()
            for m in live_movies
        ]
        vecs = _l2_normalize_rows(
            np.asarray(model.encode([vibe_prompt] + docs, convert_to_numpy=True), dtype="float32")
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
        """Safely embed and persist unseen valid-poster movies into FAISS or NumPy/metadata store."""
        to_add: list[tuple[str, dict[str, Any], str]] = []
        seen_batch: set[str] = set()
        with self._mutex:
            for movie_obj in movies:
                if not isinstance(movie_obj, dict) or not movie_obj.get("id"):
                    continue
                if not _has_valid_poster(movie_obj):
                    continue
                m_id_str = str(movie_obj["id"])
                if m_id_str in self._known_ids or m_id_str in seen_batch:
                    continue
                seen_batch.add(m_id_str)
                clean_obj = dict(movie_obj)
                clean_obj.pop("vibe_reason", None)
                clean_obj.pop("match_score", None)
                doc = f"{clean_obj.get('title', '')} {clean_obj.get('genres', '')} {clean_obj.get('overview', '')}".strip()
                to_add.append((m_id_str, clean_obj, doc))

        if not to_add:
            return 0

        vecs: Optional[np.ndarray] = None
        model = self._ensure_model()
        if model is not None:
            docs = [item[2] for item in to_add]
            vecs = _l2_normalize_rows(
                np.asarray(model.encode(docs, convert_to_numpy=True), dtype="float32")
            )

        added_count = 0
        added_vecs: list[np.ndarray] = []
        added_objs: list[dict[str, Any]] = []
        with self._mutex:
            next_meta_idx = (
                max((int(k) for k in self._metadata if str(k).isdigit()), default=-1) + 1
            )
            for i, (m_id_str, clean_obj, _) in enumerate(to_add):
                if m_id_str in self._known_ids:
                    continue
                if self.is_faiss_active and vecs is not None and self._index is not None:
                    new_idx = self._index.ntotal
                    self._index.add(vecs[i : i + 1])
                    self._metadata[str(new_idx)] = clean_obj
                else:
                    self._metadata[str(next_meta_idx)] = clean_obj
                    next_meta_idx += 1
                    added_objs.append(clean_obj)
                    if vecs is not None:
                        added_vecs.append(vecs[i : i + 1])
                self._known_ids.add(m_id_str)
                added_count += 1

            if added_objs:
                self._numpy_movies.extend(added_objs)
                if added_vecs:
                    stacked = np.vstack(added_vecs).astype("float32")
                    if self._numpy_matrix is None:
                        self._numpy_matrix = stacked
                    else:
                        self._numpy_matrix = np.vstack([self._numpy_matrix, stacked])

            if added_count > 0:
                self._atomic_persist_unlocked()

        return added_count

    def _atomic_persist_unlocked(self) -> None:
        """Persist metadata JSON (and FAISS index when active) atomically (caller holds _mutex)."""
        try:
            self._settings.index_file.parent.mkdir(parents=True, exist_ok=True)
            self._settings.metadata_file.parent.mkdir(parents=True, exist_ok=True)
            if faiss is not None and self._index is not None:
                idx_tmp = f"{self._settings.index_file}.tmp"
                faiss.write_index(self._index, idx_tmp)
                os.replace(idx_tmp, self._settings.index_file)
            meta_tmp = f"{self._settings.metadata_file}.tmp"
            with open(meta_tmp, "w", encoding="utf-8") as f:
                json.dump(self._metadata, f, indent=2)
            os.replace(meta_tmp, self._settings.metadata_file)
        except Exception as exc:
            logger.warning("Failed to persist vector metadata: %r", exc)
