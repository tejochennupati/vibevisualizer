"""FastAPI entrypoint exposing VibeVisualizer discovery, auth, and user memory APIs."""

import asyncio
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import inspect
import random
import re
import threading
import time
from typing import Any, Optional

import httpx
from cachetools import TTLCache
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from groq import AsyncGroq

from .config import settings
from .firebase_service import FirebaseService
from .graph import _dedupe_movies, build_discover_graph
from .models import (
    AuthRequest,
    AuthResponse,
    DiscoverRequest,
    DiscoverResponse,
    FavoriteToggleRequest,
    HistorySaveRequest,
    MovieDetailResponse,
    MovieItem,
    RefreshTokenRequest,
    UserMemoryResponse,
    VibePreferenceRequest,
)
from .retrieval import VectorStoreManager
from .tmdb_service import TMDBService


class _SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter with bounded bucket eviction."""

    def __init__(self, max_requests: int, window_seconds: int = 60, max_keys: int = 4096) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: Optional[int] = None) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        effective_limit = limit if limit is not None else self.max_requests
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.max_keys:
                    expired = [
                        k for k, dq in self._buckets.items()
                        if not dq or dq[-1] <= cutoff
                    ]
                    for k in expired:
                        del self._buckets[k]
                    if len(self._buckets) >= self.max_keys:
                        oldest = next(iter(self._buckets))
                        del self._buckets[oldest]
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= effective_limit:
                return False
            bucket.append(now)
            return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize high-concurrency singletons once at startup."""
    limits = httpx.Limits(max_connections=200, max_keepalive_connections=50)
    headers = {
        "User-Agent": "VibeVisualizer/2.0",
        "Accept": "application/json",
    }
    http_client = httpx.AsyncClient(
        limits=limits,
        headers=headers,
        timeout=httpx.Timeout(4.0, connect=1.5),
    )
    tmdb_service = TMDBService(http_client, settings)
    vector_store = VectorStoreManager(settings)
    firebase_service = FirebaseService(http_client, settings)
    groq_client = (
        AsyncGroq(api_key=settings.groq_api_key, timeout=6.0, max_retries=0)
        if settings.groq_api_key
        else None
    )

    discover_graph = build_discover_graph(
        settings=settings,
        http_client=http_client,
        tmdb_service=tmdb_service,
        vector_store=vector_store,
        groq_client=groq_client,
    )

    app.state.http_client = http_client
    app.state.tmdb_service = tmdb_service
    app.state.vector_store = vector_store
    app.state.firebase_service = firebase_service
    app.state.discover_graph = discover_graph
    # Endpoint-level TTL caches for 1K–10K+ concurrency protection
    app.state.discover_cache = TTLCache(maxsize=2048, ttl=900)  # 15 min
    app.state.detail_cache = TTLCache(maxsize=2048, ttl=86400)  # 24 hr
    app.state.trending_cache = TTLCache(maxsize=32, ttl=300)  # 5 min curated pool cache
    # Sliding-window quota/abuse guards
    app.state.discover_limiter = _SlidingWindowRateLimiter(max_requests=25, window_seconds=60)
    app.state.detail_limiter = _SlidingWindowRateLimiter(max_requests=35, window_seconds=60)
    app.state.auth_limiter = _SlidingWindowRateLimiter(max_requests=15, window_seconds=60)

    try:
        yield
    finally:
        await http_client.aclose()


_app_kwargs: dict[str, Any] = {
    "title": "VibeVisualizer API",
    "version": "2.1.0",
    "description": "High-concurrency FastAPI + LangGraph AI Cinema Discovery Backend",
    "lifespan": lifespan,
}
# Prevent FastAPI >= 0.160 native telemetry from invoking incompatible OTel _logs.get_logger signatures on Render
if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
    _app_kwargs["telemetry"] = {
        "tracing": False,
        "metrics": False,
        "logs": False,
        "operation_spans": False,
    }

app = FastAPI(**_app_kwargs)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _extract_auth_headers(
    authorization: Optional[str] = Header(default=None),
    x_firebase_uid: Optional[str] = Header(default=None),
) -> tuple[str, str]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token in Authorization header.",
        )
    token = authorization.split(" ", 1)[1].strip()
    if not x_firebase_uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Firebase-Uid header.",
        )
    return x_firebase_uid.strip(), token


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_hop = forwarded.split(",", 1)[0].strip()
        if first_hop:
            return first_hop
    return request.client.host if request.client else "unknown"


async def _resolve_optional_uid(request: Request) -> Optional[str]:
    authorization = request.headers.get("authorization")
    x_firebase_uid = request.headers.get("x-firebase-uid")
    if not authorization or not authorization.lower().startswith("bearer ") or not x_firebase_uid:
        return None
    token = authorization.split(" ", 1)[1].strip()
    uid = x_firebase_uid.strip()
    if not token or not uid:
        return None
    fb: FirebaseService = app.state.firebase_service
    try:
        verified = await fb.verify_user_token(uid, token)
        if isinstance(verified, dict):
            return str(verified.get("localId") or uid)
        return str(verified or uid)
    except Exception:
        return None


async def _enforce_discovery_rate_limit(
    request: Request,
    limiter: _SlidingWindowRateLimiter,
    unauth_limit: int,
    auth_limit: int,
) -> None:
    uid = await _resolve_optional_uid(request)
    if uid:
        key = f"uid:{uid}"
        allowed = limiter.allow(key, limit=auth_limit)
    else:
        key = f"ip:{_client_ip(request)}"
        allowed = limiter.allow(key, limit=unauth_limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a moment and try again.",
        )


@app.get("/api/health")
async def health_check():
    """Service health and loaded vector index diagnostics."""
    vs: VectorStoreManager = app.state.vector_store
    return {
        "status": "ok",
        "vector_engine_ready": vs.is_vector_ready,
        "faiss_active": vs.is_faiss_active,
        "vector_degraded_reason": vs.unavailable_reason,
        "indexed_unique_movies": len(vs.known_ids),
        "tmdb_configured": bool(settings.tmdb_api_key),
        "groq_configured": bool(settings.groq_api_key),
        "google_cse_configured": bool(settings.google_search_api_key and settings.google_cse_id),
        "firebase_configured": bool(settings.firebase_api_key and settings.firebase_database_url),
    }


def _rotate_trending_pool(
    pool: list[dict[str, Any]],
    seed: Optional[str] = None,
    limit: int = 32,
) -> list[dict[str, Any]]:
    """Apply Reels-style tiered weighted rotation so recent hits lead while order stays dynamic."""
    if len(pool) <= 1:
        return [dict(m) for m in pool[:limit]]

    rng = random.Random(f"{seed}:{time.time_ns()}") if seed else random.Random()
    spotlight = [dict(m) for m in pool[:8]]
    rising = [dict(m) for m in pool[8:22]]
    discovery = [dict(m) for m in pool[22:48]]

    # Weighted spotlight shuffle keeps top recent trending titles near the front
    spotlight_scored = [
        (idx + rng.uniform(-3.5, 3.5), item) for idx, item in enumerate(spotlight)
    ]
    spotlight_scored.sort(key=lambda pair: pair[0])
    spotlight_rotated = [item for _, item in spotlight_scored]

    rng.shuffle(rising)
    rng.shuffle(discovery)

    # Blend 2 rising titles into the upper rows so first screen refreshes noticeably
    promoted = rising[:2]
    rest_rising = rising[2:]
    combined = spotlight_rotated[:3] + promoted + spotlight_rotated[3:] + rest_rising + discovery
    return _dedupe_movies(combined)[:limit]


@app.get("/api/trending", response_model=list[MovieItem])
async def get_trending(
    language: str = Query(default="All Languages"),
    seed: Optional[str] = Query(default=None),
):
    """Public guest endpoint returning fresh, dynamically rotated recent trending movies."""
    cache: TTLCache[str, list[dict[str, Any]]] = app.state.trending_cache
    cache_key = f"trending:{language}"
    pool = cache.get(cache_key)
    if pool is not None:
        return _rotate_trending_pool(pool, seed=seed, limit=32)

    tmdb: TMDBService = app.state.tmdb_service
    vs: VectorStoreManager = app.state.vector_store
    current_year = datetime.now(timezone.utc).year
    novelty_re = re.compile(
        r"\b(minions|despicable me|toy story|moana|coyote vs\.? acme|thundermans|jackass|megamind|smurfs|paw patrol|spongebob|peppa|trolls|boss baby)\b",
        re.IGNORECASE,
    )
    family_re = re.compile(r"\b(animation|family|kids|tv movie)\b", re.IGNORECASE)

    def _is_clean_trending(m: dict[str, Any], min_year: int = 0) -> bool:
        ov = str(m.get("overview") or "").strip()
        y_str = str(m.get("year") or "").strip()
        y_num = int(y_str) if y_str.isdigit() else 0
        if y_num < min_year:
            return False
        return (
            y_num > 0
            and len(ov) >= 24
            and ov != "A dramatic cinematic feature."
            and float(m.get("rating") or 0.0) > 0.0
            and not novelty_re.search(str(m.get("title") or ""))
            and not family_re.search(str(m.get("genres") or ""))
        )

    movies = await tmdb.filter_valid_posters(await tmdb.fetch_trending(language))
    clean_trending = [m for m in movies if _is_clean_trending(m, min_year=current_year - 1)]

    if len(clean_trending) < 36:
        catalog_pool = vs.get_popular_movies(limit=300, language=language)
        recent_catalog = [
            m for m in catalog_pool if _is_clean_trending(m, min_year=current_year - 1)
        ]
        recent_catalog.sort(
            key=lambda m: (
                int(str(m.get("year") or "0")),
                float(m.get("popularity") or 0.0),
            ),
            reverse=True,
        )
        if len(recent_catalog) < 36:
            broader_recent = [
                m
                for m in catalog_pool
                if _is_clean_trending(m, min_year=current_year - 2)
                and m not in recent_catalog
            ]
            broader_recent.sort(
                key=lambda m: (
                    int(str(m.get("year") or "0")),
                    float(m.get("popularity") or 0.0),
                ),
                reverse=True,
            )
            recent_catalog.extend(broader_recent)
        valid_fallback = await tmdb.filter_valid_posters(recent_catalog[:56])
        clean_trending = _dedupe_movies(clean_trending + valid_fallback)

    if len(clean_trending) < 24:
        broader_pool = vs.get_popular_movies(limit=300, language=language)
        if len(broader_pool) < 24 and language != "All Languages":
            broader_pool = _dedupe_movies(
                broader_pool + vs.get_popular_movies(limit=300, language="All Languages")
            )
        older_clean = [
            m
            for m in broader_pool
            if _is_clean_trending(m, min_year=0)
        ]
        older_clean.sort(
            key=lambda m: (
                int(str(m.get("year") or "0")) if str(m.get("year") or "").isdigit() else 0,
                float(m.get("popularity") or 0.0),
            ),
            reverse=True,
        )
        supplements = await tmdb.filter_valid_posters(older_clean[:48])
        clean_trending = _dedupe_movies(clean_trending + supplements)

    clean_pool = clean_trending[:48]
    for m in clean_pool:
        if not m.get("vibe_reason"):
            m["vibe_reason"] = str(m.get("overview") or "").strip()

    if clean_pool:
        cache[cache_key] = clean_pool
    return _rotate_trending_pool(clean_pool, seed=seed, limit=32)


@app.post("/api/discover", response_model=DiscoverResponse)
async def discover_movies(payload: DiscoverRequest, request: Request):
    """Run the LangGraph discovery pipeline with 15-min TTLCache for identical queries."""
    await _enforce_discovery_rate_limit(
        request,
        app.state.discover_limiter,
        unauth_limit=25,
        auth_limit=60,
    )
    cache: TTLCache[str, DiscoverResponse] = app.state.discover_cache
    cache_key = "|".join(
        [
            payload.mode,
            payload.query.strip().lower(),
            payload.language,
            payload.industry,
            payload.vibe_preference,
            str(payload.limit),
        ]
    )
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    graph = app.state.discover_graph
    result = await graph.ainvoke(
        {
            "query": payload.query,
            "mode": payload.mode,
            "language": payload.language,
            "industry": payload.industry,
            "vibe_preference": payload.vibe_preference,
            "limit": payload.limit,
            "effective_prompt": payload.query,
            "target_movie": None,
            "matched_movies": [],
            "target_trailer_url": None,
            "target_embed_url": None,
            "target_video_id": None,
            "candidates": [],
            "best_distance": 999.0,
            "fallback_triggered": False,
            "pre_ranked_candidates": False,
            "retry_count": 0,
            "recommendations": [],
            "pipeline_steps": [],
            "status_note": None,
        }
    )

    response = DiscoverResponse(
        mode=payload.mode,
        query=payload.query,
        target_movie=result.get("target_movie"),
        target_trailer_url=result.get("target_trailer_url"),
        target_embed_url=result.get("target_embed_url"),
        target_video_id=result.get("target_video_id"),
        recommendations=result.get("recommendations", []),
        fallback_triggered=result.get("fallback_triggered", False),
        best_distance=round(float(result.get("best_distance", 999.0)), 4),
        pipeline_steps=result.get("pipeline_steps", []),
        status_note=result.get("status_note"),
    )
    if not response.status_note and (
        payload.mode != "title" or response.target_movie is not None or len(response.recommendations) > 0
    ):
        cache[cache_key] = response
    return response


@app.get("/api/movie/{movie_id}", response_model=MovieDetailResponse)
async def get_movie_detail(
    movie_id: int,
    request: Request,
    language: str = Query(default="All Languages"),
    industry: str = Query(default="🌟 All Cinema Regions"),
):
    """Fetch movie metadata, direct YouTube trailer embed, and deduplicated 'More Like This' (24h cached)."""
    await _enforce_discovery_rate_limit(
        request,
        app.state.detail_limiter,
        unauth_limit=35,
        auth_limit=80,
    )
    cache: TTLCache[str, MovieDetailResponse] = app.state.detail_cache
    cache_key = f"{movie_id}:{language}:{industry}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    tmdb: TMDBService = app.state.tmdb_service
    vs: VectorStoreManager = app.state.vector_store
    graph = app.state.discover_graph

    movie = await tmdb.fetch_movie_by_id(movie_id, language)
    if not movie:
        movie = vs.get_movie_from_store(movie_id)
    if not movie:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found.")

    trailer_task = tmdb.fetch_trailer_info(
        movie_id, title=movie.get("title", ""), year=movie.get("year", "")
    )
    graph_task = graph.ainvoke(
        {
            "query": f"{movie['title']} {movie.get('genres', '')}",
            "mode": "vibe",
            "language": language,
            "industry": industry,
            "vibe_preference": "All Vibes",
            "limit": 12,
            "effective_prompt": f"{movie['title']} {movie.get('genres', '')} {movie.get('overview', '')[:120]}",
            "target_movie": movie,
            "matched_movies": [],
            "target_trailer_url": None,
            "target_embed_url": None,
            "target_video_id": None,
            "candidates": [],
            "best_distance": 999.0,
            "fallback_triggered": False,
            "pre_ranked_candidates": False,
            "retry_count": 0,
            "recommendations": [],
            "pipeline_steps": [],
            "status_note": None,
        }
    )

    trailer_info, rec_state = await asyncio.gather(trailer_task, graph_task)
    similar = _dedupe_movies(
        await tmdb.filter_valid_posters(rec_state.get("recommendations", [])),
        exclude_movie=movie,
    )[:8]

    response = MovieDetailResponse(
        movie=movie,
        trailer_url=trailer_info.get("trailer_url"),
        youtube_embed_url=trailer_info.get("youtube_embed_url"),
        video_id=trailer_info.get("video_id"),
        similar_movies=similar,
    )
    cache[cache_key] = response
    return response


@app.post("/api/auth/login", response_model=AuthResponse)
async def auth_login(payload: AuthRequest, request: Request):
    if not app.state.auth_limiter.allow(f"auth:{_client_ip(request)}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a moment and try again.",
        )
    fb: FirebaseService = app.state.firebase_service
    return await fb.login(payload.email, payload.password)


@app.post("/api/auth/signup", response_model=AuthResponse)
async def auth_signup(payload: AuthRequest, request: Request):
    if not app.state.auth_limiter.allow(f"auth:{_client_ip(request)}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a moment and try again.",
        )
    fb: FirebaseService = app.state.firebase_service
    return await fb.signup(payload.email, payload.password)


@app.post("/api/auth/refresh", response_model=AuthResponse)
async def auth_refresh(payload: RefreshTokenRequest, request: Request):
    if not app.state.auth_limiter.allow(f"auth:{_client_ip(request)}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a moment and try again.",
        )
    fb: FirebaseService = app.state.firebase_service
    return await fb.refresh_session(payload.refresh_token)


@app.get("/api/user/memory", response_model=UserMemoryResponse)
async def get_user_memory(auth: tuple[str, str] = Depends(_extract_auth_headers)):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.get_user_memory(uid, token)


@app.post("/api/user/favorites", response_model=UserMemoryResponse)
async def save_user_favorite(
    payload: FavoriteToggleRequest,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.save_favorite(uid, token, payload.movie.model_dump())


@app.delete("/api/user/favorites/{movie_id}", response_model=UserMemoryResponse)
async def remove_user_favorite(
    movie_id: int,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.remove_favorite(uid, token, movie_id)


@app.post("/api/user/favorites/toggle", response_model=UserMemoryResponse)
async def toggle_user_favorite(
    payload: FavoriteToggleRequest,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.toggle_favorite(uid, token, payload.movie.model_dump())


@app.delete("/api/user/favorites", response_model=UserMemoryResponse)
async def clear_user_favorites(auth: tuple[str, str] = Depends(_extract_auth_headers)):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.clear_favorites(uid, token)


@app.post("/api/user/history", response_model=UserMemoryResponse)
async def add_user_history(
    payload: HistorySaveRequest,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.add_history(uid, token, payload.query, mode=payload.mode)


@app.delete("/api/user/history/{index}", response_model=UserMemoryResponse)
async def delete_user_history_item(
    index: int,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.delete_history_item(uid, token, index)


@app.delete("/api/user/history", response_model=UserMemoryResponse)
async def clear_user_history(auth: tuple[str, str] = Depends(_extract_auth_headers)):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.clear_history(uid, token)


@app.put("/api/user/preference", response_model=UserMemoryResponse)
async def update_user_preference(
    payload: VibePreferenceRequest,
    auth: tuple[str, str] = Depends(_extract_auth_headers),
):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.set_vibe_preference(uid, token, payload.vibe_preference)
