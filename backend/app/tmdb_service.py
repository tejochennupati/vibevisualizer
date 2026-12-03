"""Async TMDb API client with cachetools TTL caching and direct YouTube trailer resolution."""

import asyncio
from datetime import datetime, timezone
import logging
import re
import time
from typing import Any, Optional
import urllib.parse

import httpx
from cachetools import TTLCache

from .config import Settings
from .tools import (
    build_title_query_variants,
    extract_installment_order,
    is_exact_title_match,
    is_franchise_or_subtitle_match,
    normalize_title_text,
    resolve_youtube_trailer_fallback,
)

logger = logging.getLogger(__name__)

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

LANGUAGE_NAME_TO_CODE: dict[str, str] = {v.lower(): k for k, v in LANG_NAMES.items()}

INDUSTRY_PREFERRED_CODES: dict[str, set[str]] = {
    "hollywood": {"en"},
    "indian": {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa"},
    "bollywood": {"hi"},
    "south indian": {"te", "ta", "ml", "kn"},
    "east asian": {"ko", "ja", "zh", "cn"},
}


def clean_movie_title(raw_title: str) -> str:
    """Remove release years like (2016), quotes, and extra whitespace from titles."""
    if not raw_title:
        return ""
    cleaned = re.sub(r"[\"\']", "", raw_title)
    cleaned = re.sub(r"\(\s*\d{4}\s*\)", "", cleaned)
    return cleaned.strip()


def _build_trailer_payload(video_id: Optional[str]) -> dict[str, Optional[str]]:
    if not video_id:
        return {"video_id": None, "trailer_url": None, "youtube_embed_url": None}
    return {
        "video_id": video_id,
        "trailer_url": f"https://www.youtube.com/watch?v={video_id}",
        "youtube_embed_url": f"https://www.youtube-nocookie.com/embed/{video_id}?autoplay=1&rel=0",
    }


_INVALID_POSTER_MARKERS = ("placeholder", "no-poster", "no_poster", "no-image", "default.")


def is_valid_poster_url(url: Any) -> bool:
    """Verify that a poster URL is non-empty, HTTP(S), and not a placeholder."""
    if not isinstance(url, str):
        return False
    cleaned = url.strip()
    if not cleaned.startswith(("https://", "http://")):
        return False
    lowered = cleaned.lower()
    if any(marker in lowered for marker in _INVALID_POSTER_MARKERS):
        return False
    if lowered.endswith(("/", "/null", "/none", "/undefined")):
        return False
    return True


class TMDBService:
    """Async TMDb service backed by a shared httpx.AsyncClient and TTLCache."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._genre_cache: TTLCache[str, dict[int, str]] = TTLCache(maxsize=4, ttl=86400)
        self._movie_cache: TTLCache[str, dict[str, Any]] = TTLCache(maxsize=2048, ttl=86400)
        self._trailer_cache: TTLCache[str, dict[str, Optional[str]]] = TTLCache(maxsize=2048, ttl=86400)
        self._recs_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(maxsize=1024, ttl=86400)
        self._trending_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(maxsize=32, ttl=600)
        self._now_playing_cache: TTLCache[str, list[dict[str, Any]]] = TTLCache(maxsize=4, ttl=600)
        self._poster_valid_cache: TTLCache[str, bool] = TTLCache(maxsize=4096, ttl=86400)
        self.last_error: Optional[str] = None
        self._network_offline_until: float = 0.0

    @property
    def is_offline(self) -> bool:
        """True during brief cooldown after TMDB network/DNS failures."""
        return time.monotonic() < self._network_offline_until

    def _mark_offline(self, cooldown_seconds: float = 30.0) -> None:
        self._network_offline_until = time.monotonic() + cooldown_seconds
        self.last_error = "network_unavailable"

    def _clear_offline(self) -> None:
        self._network_offline_until = 0.0

    async def filter_valid_posters(
        self, movies: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Drop movies with missing, placeholder, or 404/broken poster URLs (24h cached)."""
        candidates = [
            m
            for m in movies
            if isinstance(m, dict) and is_valid_poster_url(m.get("poster"))
        ]
        if not candidates:
            return []

        urls_to_check: list[str] = []
        seen_urls: set[str] = set()
        for m in candidates:
            url = str(m["poster"]).strip()
            if url not in self._poster_valid_cache and url not in seen_urls:
                seen_urls.add(url)
                urls_to_check.append(url)

        if urls_to_check:
            sem = asyncio.Semaphore(16)

            async def check_one(url: str) -> None:
                async with sem:
                    try:
                        res = await self._client.head(url, timeout=1.5, follow_redirects=True)
                        if res.status_code == 200:
                            ctype = (res.headers.get("content-type") or "").lower()
                            is_ok = (not ctype) or ctype.startswith("image/")
                            self._poster_valid_cache[url] = is_ok
                        elif res.status_code in {400, 403, 404, 410}:
                            self._poster_valid_cache[url] = False
                    except Exception:
                        # Do not permanently blacklist on transient network timeout
                        pass

            await asyncio.gather(*(check_one(u) for u in urls_to_check))

        return [
            m
            for m in candidates
            if self._poster_valid_cache.get(str(m["poster"]).strip(), True)
        ]

    async def get_genre_map(self) -> dict[int, str]:
        """Fetch and cache TMDb genre ID -> name mapping for 24 hours."""
        cached = self._genre_cache.get("genres")
        if cached is not None:
            return cached
        if not self._settings.tmdb_api_key or self.is_offline:
            return {}
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/genre/movie/list",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=3.0,
            )
            if res.status_code == 200:
                self._clear_offline()
                genres = res.json().get("genres", [])
                mapping = {int(g["id"]): g["name"] for g in genres if "id" in g and "name" in g}
                self._genre_cache["genres"] = mapping
                return mapping
        except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException):
            self._mark_offline()
        except Exception:
            pass
        return {}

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
        if not poster_path or str(poster_path).strip().lower() in {"null", "none", "undefined"}:
            return None

        orig_lang = (item.get("original_language") or "").lower()
        movie_id = int(item["id"])
        release_year = (item.get("release_date") or "")[:4] or "N/A"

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

    async def fetch_matching_movies_by_title(
        self,
        title: str,
        target_language: str = "All Languages",
        preferred_industry: str = "All Cinema Regions",
    ) -> tuple[list[dict[str, Any]], str]:
        """Search TMDb across sanitized query variants and return all valid-poster title matches."""
        self.last_error = None
        variants = build_title_query_variants(title)
        if not variants:
            return [], ""
        if not self._settings.tmdb_api_key:
            self.last_error = "TMDB API key is not configured"
            return [], variants[0]
        if self.is_offline:
            self.last_error = "network_unavailable"
            return [], variants[0]

        preferred_codes: set[str] = set()
        if target_language and target_language != "All Languages":
            code = LANGUAGE_NAME_TO_CODE.get(target_language.strip().lower())
            if code:
                preferred_codes.add(code)
        ind_lower = (preferred_industry or "").lower()
        for key, codes in INDUSTRY_PREFERRED_CODES.items():
            if key in ind_lower:
                preferred_codes |= codes

        genre_map: Optional[dict[int, str]] = self._genre_cache.get("genres")
        partial_fallback: list[dict[str, Any]] = []
        partial_label = variants[0]

        for variant in variants:
            cache_key = f"matches:{variant.lower()}:{target_language}:{preferred_industry}"
            cached = self._recs_cache.get(cache_key)
            if cached is not None:
                return [dict(m) for m in cached], variant

            try:
                res = await self._client.get(
                    f"{self._settings.tmdb_base_url}/search/movie",
                    params={
                        "api_key": self._settings.tmdb_api_key,
                        "query": variant,
                        "include_adult": False,
                        "page": 1,
                    },
                    timeout=3.5,
                )
                if res.status_code != 200:
                    self.last_error = f"http_{res.status_code}"
                    logger.warning("TMDB /search/movie failed for %r: HTTP %s", variant, res.status_code)
                    continue

                self._clear_offline()
                raw_results = res.json().get("results", [])
                if not raw_results:
                    continue

                if genre_map is None:
                    genre_map = await self.get_genre_map()

                formatted_candidates: list[dict[str, Any]] = []
                for item in raw_results:
                    fmt = self.format_movie_item(item, genre_map, target_language)
                    if fmt:
                        formatted_candidates.append(fmt)

                valid_candidates = await self.filter_valid_posters(formatted_candidates)
                if not valid_candidates:
                    continue

                v_norm = normalize_title_text(variant)

                def rank_key(m: dict[str, Any]) -> tuple[int, int, float, float]:
                    t_norm = normalize_title_text(m.get("title") or "")
                    is_prefix = int(t_norm.startswith(v_norm))
                    lang_hit = int(
                        bool(preferred_codes)
                        and (m.get("orig_lang") or "").lower() in preferred_codes
                    )
                    return (
                        lang_hit,
                        is_prefix,
                        float(m.get("popularity") or 0.0),
                        float(m.get("rating") or 0.0),
                    )

                exact_matches = [
                    m
                    for m in valid_candidates
                    if is_exact_title_match(m.get("title") or "", variant)
                ]
                if exact_matches:
                    exact_matches.sort(key=rank_key, reverse=True)
                    self._recs_cache[cache_key] = [dict(m) for m in exact_matches]
                    return exact_matches, variant

                franchise_matches = [
                    m
                    for m in valid_candidates
                    if is_franchise_or_subtitle_match(m.get("title") or "", variant)
                ]
                if franchise_matches:
                    rated_theatrical = [
                        m
                        for m in franchise_matches
                        if m.get("year") not in (None, "", "N/A")
                        and (float(m.get("rating") or 0.0) > 0.0 or float(m.get("popularity") or 0.0) >= 2.0)
                    ]
                    active_franchise = rated_theatrical or franchise_matches
                    active_franchise.sort(
                        key=lambda m: extract_installment_order(m.get("title") or "", m.get("year"))
                    )
                    self._recs_cache[cache_key] = [dict(m) for m in active_franchise]
                    return active_franchise, variant

                if not partial_fallback:
                    valid_candidates.sort(key=rank_key, reverse=True)
                    partial_fallback = valid_candidates[:1]
                    partial_label = variant
            except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException) as exc:
                self._mark_offline()
                logger.warning("TMDB /search/movie network error for %r: %r", variant, exc)
                break
            except Exception as exc:
                self.last_error = f"unexpected_{type(exc).__name__}"
                logger.warning("TMDB /search/movie error for %r: %r", variant, exc)

        return partial_fallback, partial_label

    async def fetch_public_movies_by_title(
        self,
        title: str,
        target_language: str = "All Languages",
        preferred_industry: str = "All Cinema Regions",
    ) -> tuple[list[dict[str, Any]], str]:
        """Resilient public film-index fallback when live api.themoviedb.org is unreachable."""
        variants = build_title_query_variants(title)
        if not variants:
            return [], ""

        current_year = datetime.now(timezone.utc).year
        for variant in variants:
            cache_key = f"public_matches:{variant.lower()}:{target_language}:{preferred_industry}"
            cached = self._recs_cache.get(cache_key)
            if cached is not None:
                return [dict(m) for m in cached], variant

            slug = variant.strip().lower()
            first_ch = next((ch for ch in slug if ch.isalnum()), "")
            if not first_ch:
                continue

            url = (
                f"https://v3.sg.media-imdb.com/suggestion/{first_ch}/"
                f"{urllib.parse.quote(slug)}.json"
            )
            try:
                res = await self._client.get(url, timeout=2.5)
                if res.status_code != 200:
                    continue
                raw_items = res.json().get("d", [])
            except Exception:
                continue

            candidates: list[dict[str, Any]] = []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                qid = str(item.get("qid") or "").lower()
                qtype = str(item.get("q") or "").lower()
                if qid != "movie" and qtype not in {"feature", "tv movie"}:
                    continue
                raw_id = str(item.get("id") or "")
                if not raw_id.startswith("tt") or not raw_id[2:].isdigit():
                    continue
                year_val = item.get("y")
                if not isinstance(year_val, int):
                    continue
                title_name = str(item.get("l") or "").strip()
                raw_img = str((item.get("i") or {}).get("imageUrl") or "").strip()
                if not title_name or not is_valid_poster_url(raw_img):
                    continue

                poster_url = re.sub(
                    r"\._V1_\.(jpg|jpeg|png)$",
                    r"._V1_SX500.\1",
                    raw_img,
                    flags=re.IGNORECASE,
                )
                stars = str(item.get("s") or "").strip()
                overview = (
                    f"{title_name} ({year_val}) theatrical feature starring {stars}."
                    if stars
                    else f"{title_name} ({year_val}) theatrical cinema feature."
                )
                synth_id = 1_000_000_000 + int(raw_id[2:])
                rank_val = float(item.get("rank") or 99999)
                popularity = round(max(1.0, 200.0 - min(rank_val, 199000.0) / 1000.0), 2)
                movie_obj: dict[str, Any] = {
                    "id": synth_id,
                    "title": title_name,
                    "year": str(year_val),
                    "rating": 0.0,
                    "poster": poster_url,
                    "overview": overview,
                    "audio": "Original Audio",
                    "subtitles": "English, Multi-Sub",
                    "genres": "Feature Film",
                    "orig_lang": "",
                    "popularity": popularity,
                    "vibe_reason": "",
                }
                candidates.append(movie_obj)

            if not candidates:
                continue

            released = [m for m in candidates if int(m["year"]) <= current_year]
            active = released if released else candidates

            valid_candidates = await self.filter_valid_posters(active)
            if not valid_candidates:
                continue

            exact_matches = [
                m
                for m in valid_candidates
                if is_exact_title_match(m.get("title") or "", variant)
            ]
            if exact_matches:
                exact_matches.sort(
                    key=lambda m: float(m.get("popularity") or 0.0),
                    reverse=True,
                )
                top_pop = float(exact_matches[0].get("popularity") or 0.0)
                if top_pop >= 150.0:
                    prominent = [m for m in exact_matches if float(m.get("popularity") or 0.0) >= 50.0]
                    if prominent:
                        exact_matches = prominent
                exact_matches = exact_matches[:4]
                for m in exact_matches:
                    self._movie_cache[f"id:{m['id']}:All Languages"] = dict(m)
                self._recs_cache[cache_key] = [dict(m) for m in exact_matches]
                return exact_matches, variant

            franchise_matches = [
                m
                for m in valid_candidates
                if is_franchise_or_subtitle_match(m.get("title") or "", variant)
            ]
            if franchise_matches:
                top_f_pop = max(float(m.get("popularity") or 0.0) for m in franchise_matches)
                if top_f_pop >= 150.0:
                    prominent_f = [m for m in franchise_matches if float(m.get("popularity") or 0.0) >= 50.0]
                    if prominent_f:
                        franchise_matches = prominent_f
                franchise_matches.sort(
                    key=lambda m: extract_installment_order(m.get("title") or "", m.get("year"))
                )
                for m in franchise_matches:
                    self._movie_cache[f"id:{m['id']}:All Languages"] = dict(m)
                self._recs_cache[cache_key] = [dict(m) for m in franchise_matches]
                return franchise_matches, variant

        return [], variants[0]

    async def fetch_wikipedia_summary(
        self, title: str, year: str = "", overview_hint: str = ""
    ) -> str:
        """Fetch a 1-2 sentence film premise from Wikipedia to anchor LLM curation."""
        if not title:
            return ""
        cache_key = f"wiki:{title.lower()}:{year}"
        cached = self._movie_cache.get(cache_key)
        if isinstance(cached, dict) and "summary" in cached:
            return str(cached["summary"])

        star_hint = ""
        m = re.search(r"starring\s+([^.,;]+)", overview_hint or "", re.IGNORECASE)
        if m:
            star_hint = m.group(1).strip()
        year_part = year if year and year != "N/A" else ""
        q = f'"{title}" {year_part} {star_hint} film'.strip()
        try:
            res = await self._client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": q,
                    "gsrlimit": 2,
                    "prop": "extracts",
                    "exintro": 1,
                    "explaintext": 1,
                    "exsentences": 2,
                    "format": "json",
                },
                headers={"User-Agent": "VibeVisualizer/2.1 (cinema-discovery)"},
                timeout=2.2,
            )
            if res.status_code == 200:
                pages = list((res.json().get("query") or {}).get("pages", {}).values())
                for page in pages:
                    extract = str(page.get("extract") or "").strip()
                    lowered = extract.lower()
                    head = lowered[:140]
                    if (
                        len(extract) >= 30
                        and "this is a list of" not in lowered
                        and "may refer to:" not in lowered
                        and ("film" in head or "movie" in head or "series" in head)
                        and "(born " not in head
                    ):
                        clean_extract = re.sub(r"\s+", " ", extract)[:260]
                        self._movie_cache[cache_key] = {"summary": clean_extract}
                        return clean_extract
        except Exception:
            pass
        return ""

    async def fetch_public_single_movie(
        self,
        title: str,
        target_language: str = "All Languages",
        preferred_industry: str = "All Cinema Regions",
    ) -> Optional[dict[str, Any]]:
        """Resolve a single film via the public fallback catalog (preferring most popular match)."""
        matches, _ = await self.fetch_public_movies_by_title(
            title, target_language, preferred_industry
        )
        if not matches:
            return None
        best = max(matches, key=lambda m: float(m.get("popularity") or 0.0))
        return dict(best)

    async def fetch_single_movie(
        self,
        title: str,
        target_language: str = "All Languages",
        preferred_industry: str = "All Cinema Regions",
    ) -> Optional[dict[str, Any]]:
        """Search TMDb by title cleanly across languages and return the best valid-poster match."""
        matches, _ = await self.fetch_matching_movies_by_title(
            title, target_language, preferred_industry
        )
        return dict(matches[0]) if matches else None

    async def fetch_movie_by_id(
        self, movie_id: int, target_language: str = "All Languages"
    ) -> Optional[dict[str, Any]]:
        """Fetch full movie details directly by TMDB movie ID."""
        if not movie_id:
            return None

        cache_key = f"id:{movie_id}:{target_language}"
        cached = self._movie_cache.get(cache_key) or self._movie_cache.get(
            f"id:{movie_id}:All Languages"
        )
        if cached is not None:
            return dict(cached)
        if not self._settings.tmdb_api_key or self.is_offline:
            return None

        genre_map = await self.get_genre_map()
        try:
            res = await self._client.get(
                f"{self._settings.tmdb_base_url}/movie/{movie_id}",
                params={"api_key": self._settings.tmdb_api_key},
                timeout=3.5,
            )
            if res.status_code == 200:
                self._clear_offline()
                formatted = self.format_movie_item(res.json(), genre_map, target_language)
                if formatted:
                    self._movie_cache[cache_key] = formatted
                    return dict(formatted)
        except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException):
            self._mark_offline()
        except Exception:
            pass
        return None

    async def fetch_trailer_info(
        self, movie_id: int, title: str = "", year: str = ""
    ) -> dict[str, Optional[str]]:
        """Resolve exact YouTube trailer video_id, watch URL, and nocookie embed URL."""
        cache_key = f"trailer:{movie_id}:{title.lower()}:{year}"
        cached = self._trailer_cache.get(cache_key)
        if cached is not None:
            return dict(cached)

        video_id: Optional[str] = None

        # Priority 1: TMDb /movie/{id}/videos strict cascade
        if self._settings.tmdb_api_key and movie_id and not self.is_offline:
            try:
                res = await self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/{movie_id}/videos",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.5,
                )
                if res.status_code == 200:
                    self._clear_offline()
                    videos = res.json().get("results", [])
                    yt_videos = [v for v in videos if v.get("site") == "YouTube" and v.get("key")]
                    video_id = (
                        next((v["key"] for v in yt_videos if v.get("type") == "Trailer" and v.get("official")), None)
                        or next((v["key"] for v in yt_videos if v.get("type") == "Trailer"), None)
                        or next((v["key"] for v in yt_videos if v.get("type") == "Teaser"), None)
                        or next((v["key"] for v in yt_videos if v.get("type") in {"Clip", "Featurette"}), None)
                        or (yt_videos[0]["key"] if yt_videos else None)
                    )
            except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException):
                self._mark_offline()
            except Exception:
                pass

        # Priority 2: Fallback YouTube video resolver (Google CSE site:youtube.com/watch -> YouTube search)
        if not video_id and title:
            video_id = await resolve_youtube_trailer_fallback(
                self._client, self._settings, title=title, year=year
            )

        payload = _build_trailer_payload(video_id)
        if video_id:
            self._trailer_cache[cache_key] = payload
        return dict(payload)

    async def fetch_trailer_url(
        self, movie_id: int, title: str = "", year: str = ""
    ) -> Optional[str]:
        """Return direct https://www.youtube.com/watch?v={VIDEO_ID} URL."""
        info = await self.fetch_trailer_info(movie_id, title=title, year=year)
        return info.get("trailer_url")

    async def fetch_direct_recommendations(
        self, movie_id: int, target_language: str = "All Languages"
    ) -> list[dict[str, Any]]:
        """Fetch TMDB /recommendations and /similar concurrently."""
        if not self._settings.tmdb_api_key or not movie_id:
            return []

        cache_key = f"recs:{movie_id}:{target_language}"
        cached = self._recs_cache.get(cache_key)
        if cached is not None:
            return [dict(m) for m in cached]
        if self.is_offline:
            return []

        genre_map = await self.get_genre_map()
        recs: list[dict[str, Any]] = []
        try:
            res_rec, res_sim = await asyncio.gather(
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/{movie_id}/recommendations",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.5,
                ),
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/{movie_id}/similar",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.5,
                ),
                return_exceptions=True,
            )
            if isinstance(res_rec, (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException)) and isinstance(
                res_sim, (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException)
            ):
                self._mark_offline()
                return []
            raw_rec = res_rec.json().get("results", []) if isinstance(res_rec, httpx.Response) and res_rec.status_code == 200 else []
            raw_sim = res_sim.json().get("results", []) if isinstance(res_sim, httpx.Response) and res_sim.status_code == 200 else []

            for item in raw_rec + raw_sim:
                formatted = self.format_movie_item(item, genre_map, target_language)
                if formatted:
                    recs.append(formatted)

            if recs:
                self._recs_cache[cache_key] = recs
        except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException) as exc:
            self._mark_offline()
            logger.warning("TMDB /recommendations error for movie %s: %r", movie_id, exc)
        except Exception as exc:
            logger.warning("TMDB /recommendations error for movie %s: %r", movie_id, exc)
        return [dict(m) for m in recs]

    async def fetch_now_playing(
        self, existing_ids: set[str], target_language: str = "All Languages"
    ) -> list[dict[str, Any]]:
        """Fetch fresh /movie/now_playing items not already in the local vector index."""
        if not self._settings.tmdb_api_key or self.is_offline:
            return []

        raw_items = self._now_playing_cache.get("now_playing")
        if raw_items is None:
            try:
                res = await self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/now_playing",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.0,
                )
                raw_items = res.json().get("results", []) if res.status_code == 200 else []
                if raw_items:
                    self._clear_offline()
                    self._now_playing_cache["now_playing"] = raw_items
            except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException) as exc:
                self._mark_offline()
                logger.warning("TMDB /now_playing error: %r", exc)
                raw_items = []
            except Exception as exc:
                logger.warning("TMDB /now_playing error: %r", exc)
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
        """Fetch weekly trending and now-playing movies from TMDb, prioritizing recent releases (1h cached)."""
        if not self._settings.tmdb_api_key or self.is_offline:
            return []

        cache_key = f"trending:{target_language}"
        cached = self._trending_cache.get(cache_key)
        if cached is not None:
            return [dict(m) for m in cached]

        genre_map = await self.get_genre_map()
        formatted_list: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        current_year = datetime.now(timezone.utc).year
        try:
            res_day, res_week, res_now, res_now_p2 = await asyncio.gather(
                self._client.get(
                    f"{self._settings.tmdb_base_url}/trending/movie/day",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.5,
                ),
                self._client.get(
                    f"{self._settings.tmdb_base_url}/trending/movie/week",
                    params={"api_key": self._settings.tmdb_api_key},
                    timeout=3.5,
                ),
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/now_playing",
                    params={"api_key": self._settings.tmdb_api_key, "page": 1},
                    timeout=3.5,
                ),
                self._client.get(
                    f"{self._settings.tmdb_base_url}/movie/now_playing",
                    params={"api_key": self._settings.tmdb_api_key, "page": 2},
                    timeout=3.5,
                ),
                return_exceptions=True,
            )
            raw_items: list[dict[str, Any]] = []
            for res_item in (res_day, res_week, res_now, res_now_p2):
                if isinstance(res_item, httpx.Response) and res_item.status_code == 200:
                    self._clear_offline()
                    raw_items.extend(res_item.json().get("results", []))
            if not raw_items and all(
                isinstance(r, (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException))
                for r in (res_day, res_week, res_now)
            ):
                self._mark_offline()
                return []

            for item in raw_items:
                formatted = self.format_movie_item(item, genre_map, target_language)
                if formatted and int(formatted["id"]) not in seen_ids:
                    seen_ids.add(int(formatted["id"]))
                    formatted_list.append(formatted)

            def _trending_recency_key(m: dict[str, Any]) -> tuple[int, int, float]:
                y_str = str(m.get("year") or "").strip()
                y_num = int(y_str) if y_str.isdigit() else 0
                is_recent = int(y_num >= current_year - 1)
                return (is_recent, y_num, float(m.get("popularity") or 0.0))

            formatted_list.sort(key=_trending_recency_key, reverse=True)
            if formatted_list:
                self._trending_cache[cache_key] = formatted_list
        except (httpx.ConnectError, httpx.RequestError, httpx.TimeoutException):
            self._mark_offline()
        except Exception:
            pass
        return [dict(m) for m in formatted_list]
