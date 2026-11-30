"""Async TMDb API client with in-memory TTL caching and movie normalization."""

import asyncio
import re
import time
from typing import Any, Optional

import httpx

from .config import Settings

LANG_NAMES: dict[str, str] = {
    "te": "Telugu",
    "hi": "Hindi",
    "ta": "Tamil",
    "ml": "Malayalam",
    "kn": "Kannada",
    "en": "English",
    "ko": "Korean",
    "ja": "Japanese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}


def clean_movie_title(raw_title: str) -> str:
    """Remove release years like (2016), quotes, and extra whitespace from titles."""
    if not raw_title:
        return ""
    cleaned = re.sub(r"[\"\']", "", raw_title)
    cleaned = re.sub(r"\(\s*\d{4}\s*\)", "", cleaned)
    return cleaned.strip()


class _TTLCache:
    """Lightweight thread-safe/async-safe TTL cache for external API responses."""

    def __init__(self, max_size: int = 1024) -> None:
        self._store: dict[str, tuple[float, Any]] = {}
        self._max_size = max_size

    def get(self, key: str) -> Any:
        entry = self._store.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if len(self._store) >= self._max_size:
            oldest_key = next(iter(self._store))
            self._store.pop(oldest_key, None)
        self._store[key] = (time.monotonic() + ttl_seconds, value)


class TMDBService:
    """Async TMDb service backed by a shared httpx.AsyncClient."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._cache = _TTLCache(max_size=2048)
        self._genre_map: dict[int, str] = {}
        self._genre_expires_at: float = 0.0

    async def get_genre_map(self) -> dict[int, str]:
        """Fetch and cache TMDb genre ID -> name mapping for 24 hours."""
        if self._genre_map and time.monotonic() < self._genre_expires_at:
            return self._genre_map
        if not self._settings.tmdb_api_key:
            return {}
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/genre/movie/list",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=5.0,
            )
            if res.status_code == 200:
                genres = res.json().get("genres", [])
                self._genre_map = {int(g["id"]): g["name"] for g in genres if "id" in g and "name" in g}
                self._genre_expires_at = time.monotonic() + 86400
        except Exception:
            pass
        return self._genre_map

    def format_movie_item(
        self,
        item: dict[str, Any],
        genre_map: dict[int, str],
        target_language: str = "All Languages",
        include_dub_label: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Normalize raw TMDb movie payload into standard MovieItem dictionary."""
        if not item or not isinstance(item, dict) or not item.get("id"):
            return None

        poster_path = item.get("poster_path")
        if not poster_path:
            return None

        orig_lang = (item.get("original_language") or "").lower()
        movie_id = int(item["id"])
        release_year = (item.get("release_date") or "")[:4] or "N/A"

        # Support both `genre_ids` (search/trending) and `genres` (movie detail endpoint)
        if "genre_ids" in item and isinstance(item["genre_ids"], list):
            genre_names = [genre_map.get(gid) for gid in item["genre_ids"] if gid in genre_map][:2]
        elif "genres" in item and isinstance(item["genres"], list):
            genre_names = [g.get("name") for g in item["genres"] if isinstance(g, dict) and g.get("name")][:2]
        else:
            genre_names = []

        genres_str = " • ".join(genre_names) if genre_names else "Drama • Action"

        lang_label = LANG_NAMES.get(orig_lang, orig_lang.upper() if orig_lang else "Unknown")
        audio_str = f"{lang_label} (Original)"
        if include_dub_label and target_language != "All Languages" and target_language.lower() not in audio_str.lower():
            audio_str += f", {target_language} Dub"

        overview_text = (item.get("overview") or "").strip()
        if len(overview_text) < 10:
            overview_text = "A dramatic cinematic feature."

        title_name = item.get("title") or item.get("original_title") or "Untitled"

        return {
            "id": movie_id,
            "title": title_name,
            "year": release_year,
            "rating": round(float(item.get("vote_average") or 0.0), 1),
            "poster": f"{self._settings.tmdb_img_base_url}{poster_path}",
            "overview": overview_text,
            "audio": audio_str,
            "subtitles": "English, Multi-Sub",
            "genres": genres_str,
            "orig_lang": orig_lang,
            "popularity": float(item.get("popularity") or 0.0),
            "vibe_reason": "",
        }

    async def fetch_single_movie(
        self, title: str, target_language: str = "All Languages"
    ) -> Optional[dict[str, Any]]:
        """Search TMDb by title and return the best matching normalized movie."""
        clean_q = clean_movie_title(title)
        if not self._settings.tmdb_api_key or not clean_q:
            return None

        cache_key = f"single:{clean_q.lower()}:{target_language}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        genre_map = await self.get_genre_map()
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/search/movie",
                params={
                    "api_key": self._settings.tmdb_api_key,
                    "query": clean_q,
                    "include_adult": False,
                },
                timeout=5.0,
            )
            if res.status_code == 200:
                results = res.json().get("results", [])
                if results:
                    q_lower = clean_q.lower()
                    exact = next(
                        (
                            m
                            for m in results
                            if (m.get("title") or "").lower() == q_lower
                            or (m.get("original_title") or "").lower() == q_lower
                        ),
                        None,
                    )
                    chosen = exact if exact else max(results[:3], key=lambda x: x.get("popularity", 0))
                    formatted = self.format_movie_item(chosen, genre_map, target_language)
                    if formatted:
                        self._cache.set(cache_key, formatted, ttl_seconds=86400)
                        return dict(formatted)
        except Exception:
            pass
        return None

    async def fetch_movie_by_id(
        self, movie_id: int, target_language: str = "All Languages"
    ) -> Optional[dict[str, Any]]:
        """Fetch full movie details directly by TMDB movie ID."""
        if not self._settings.tmdb_api_key or not movie_id:
            return None

        cache_key = f"id:{movie_id}:{target_language}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        genre_map = await self.get_genre_map()
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/movie/{movie_id}",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=5.0,
            )
            if res.status_code == 200:
                formatted = self.format_movie_item(res.json(), genre_map, target_language)
                if formatted:
                    self._cache.set(cache_key, formatted, ttl_seconds=86400)
                    return dict(formatted)
        except Exception:
            pass
        return None

    async def fetch_trailer_url(self, movie_id: int) -> Optional[str]:
        """Resolve official YouTube trailer, teaser, or clip URL for a TMDB movie ID."""
        if not self._settings.tmdb_api_key or not movie_id:
            return None

        cache_key = f"trailer:{movie_id}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached or None

        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/movie/{movie_id}/videos",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=5.0,
            )
            if res.status_code == 200:
                videos = res.json().get("results", [])
                for v in videos:
                    if v.get("site") == "YouTube" and v.get("type") == "Trailer" and v.get("key"):
                        url = f"https://www.youtube.com/watch?v={v['key']}"
                        self._cache.set(cache_key, url, ttl_seconds=86400)
                        return url
                for v in videos:
                    if v.get("site") == "YouTube" and v.get("type") in {"Teaser", "Clip", "Featurette"} and v.get("key"):
                        url = f"https://www.youtube.com/watch?v={v['key']}"
                        self._cache.set(cache_key, url, ttl_seconds=86400)
                        return url
                for v in videos:
                    if v.get("site") == "YouTube" and v.get("key"):
                        url = f"https://www.youtube.com/watch?v={v['key']}"
                        self._cache.set(cache_key, url, ttl_seconds=86400)
                        return url
        except Exception:
            pass
        self._cache.set(cache_key, "", ttl_seconds=3600)
        return None

    async def fetch_direct_recommendations(
        self, movie_id: int, target_language: str = "All Languages"
    ) -> list[dict[str, Any]]:
        """Fetch TMDB /recommendations and /similar concurrently."""
        if not self._settings.tmdb_api_key or not movie_id:
            return []

        cache_key = f"recs:{movie_id}:{target_language}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return [dict(m) for m in cached]

        genre_map = await self.get_genre_map()
        recs: list[dict[str, Any]] = []
        try:
            res_rec, res_sim = await asyncio.gather(
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/{movie_id}/recommendations",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=5.0,
                ),
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/{movie_id}/similar",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=5.0,
                ),
                return_exceptions=True,
            )
            raw_rec = res_rec.json().get("results", []) if isinstance(res_rec, httpx.Response) and res_rec.status_code == 200 else []
            raw_sim = res_sim.json().get("results", []) if isinstance(res_sim, httpx.Response) and res_sim.status_code == 200 else []

            for item in raw_rec + raw_sim:
                formatted = self.format_movie_item(item, genre_map, target_language)
                if formatted:
                    recs.append(formatted)

            self._cache.set(cache_key, recs, ttl_seconds=86400)
        except Exception:
            pass
        return [dict(m) for m in recs]

    async def fetch_now_playing(
        self, existing_ids: set[str], target_language: str = "All Languages"
    ) -> list[dict[str, Any]]:
        """Fetch fresh /movie/now_playing items not already in the local vector index."""
        if not self._settings.tmdb_api_key:
            return []

        cache_key = "now_playing"
        raw_items = self._cache.get(cache_key)
        if raw_items is None:
            try:
                res = await self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/now_playing",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=4.0,
                )
                raw_items = res.json().get("results", []) if res.status_code == 200 else []
                self._cache.set(cache_key, raw_items, ttl_seconds=1800)
            except Exception:
                raw_items = []

        genre_map = await self.get_genre_map()
        fresh: list[dict[str, Any]] = []
        for item in raw_items:
            if str(item.get("id")) not in existing_ids:
                fmt = self.format_movie_item(item, genre_map, target_language)
                if fmt:
                    fresh.append(fmt)
        return fresh

    async def fetch_trending(self, target_language: str = "All Languages") -> list[dict[str, Any]]:
        """Fetch weekly trending movies from TMDb (cached 1h)."""
        if not self._settings.tmdb_api_key:
            return []

        cache_key = f"trending:{target_language}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return [dict(m) for m in cached]

        genre_map = await self.get_genre_map()
        formatted_list: list[dict[str, Any]] = []
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/trending/movie/week",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=5.0,
            )
            if res.status_code == 200:
                for item in res.json().get("results", []):
                    formatted = self.format_movie_item(item, genre_map, target_language)
                    if formatted:
                        formatted_list.append(formatted)
                self._cache.set(cache_key, formatted_list, ttl_seconds=3600)
        except Exception:
            pass
        return [dict(m) for m in formatted_list]

