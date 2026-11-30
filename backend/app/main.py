"""FastAPI entrypoint exposing VibeVisualizer discovery, auth, and user memory APIs."""

from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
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
    UserMemoryResponse,
    VibePreferenceRequest,
)
from .retrieval import VectorStoreManager
from .tmdb_service import TMDBService


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize singletons once at startup (FAISS, MiniLM, HTTP pool, LangGraph)."""
    limits = httpx.Limits(max_connections=100, max_keepalive_connections=30)
    headers = {
        "User-Agent": "VibeVisualizer/2.0",
        "Accept": "application/json",
    }
    http_client = httpx.AsyncClient(limits=limits, headers=headers)
    tmdb_service = TMDBService(http_client, settings)
    vector_store = VectorStoreManager(settings)
    firebase_service = FirebaseService(http_client, settings)
    groq_client = AsyncGroq(api_key=settings.groq_api_key) if settings.groq_api_key else None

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

    try:
        yield
    finally:
        await http_client.aclose()


app = FastAPI(
    title="VibeVisualizer API",
    version="2.0.0",
    description="High-concurrency FastAPI + LangGraph AI Cinema Discovery Backend",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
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


@app.get("/api/health")
async def health_check():
    """Service health and loaded vector index diagnostics."""
    vs: VectorStoreManager = app.state.vector_store
    return {
        "status": "ok",
        "vector_engine_ready": vs.is_vector_ready,
        "vector_degraded_reason": vs.unavailable_reason,
        "indexed_unique_movies": len(vs.known_ids),
        "tmdb_configured": bool(settings.tmdb_api_key),
        "groq_configured": bool(settings.groq_api_key),
        "google_cse_configured": bool(settings.google_search_api_key and settings.google_cse_id),
        "firebase_configured": bool(settings.firebase_api_key and settings.firebase_database_url),
    }


@app.get("/api/trending", response_model=list[MovieItem])
async def get_trending(language: str = Query(default="All Languages")):
    """Public guest endpoint returning weekly trending movies from TMDb (with catalog fallback)."""
    tmdb: TMDBService = app.state.tmdb_service
    vs: VectorStoreManager = app.state.vector_store
    movies = await tmdb.fetch_trending(language)
    if not movies:
        movies = vs.get_popular_movies(limit=16, language=language)
    for m in movies:
        if not m.get("vibe_reason"):
            m["vibe_reason"] = m.get("overview", "")
    return movies


@app.post("/api/discover", response_model=DiscoverResponse)
async def discover_movies(payload: DiscoverRequest):
    """Run the LangGraph discovery pipeline for Vibe or Specific Movie Name queries."""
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
            "target_trailer_url": None,
            "candidates": [],
            "best_distance": 999.0,
            "fallback_triggered": False,
            "retry_count": 0,
            "recommendations": [],
            "pipeline_steps": [],
        }
    )

    return DiscoverResponse(
        mode=payload.mode,
        query=payload.query,
        target_movie=result.get("target_movie"),
        target_trailer_url=result.get("target_trailer_url"),
        recommendations=result.get("recommendations", []),
        fallback_triggered=result.get("fallback_triggered", False),
        best_distance=round(float(result.get("best_distance", 999.0)), 4),
        pipeline_steps=result.get("pipeline_steps", []),
    )


@app.get("/api/movie/{movie_id}", response_model=MovieDetailResponse)
async def get_movie_detail(
    movie_id: int,
    language: str = Query(default="All Languages"),
    industry: str = Query(default="🌟 All Cinema Regions"),
):
    """Fetch movie metadata, YouTube trailer URL, and deduplicated 'More Like This' list."""
    tmdb: TMDBService = app.state.tmdb_service
    vs: VectorStoreManager = app.state.vector_store
    graph = app.state.discover_graph

    movie = await tmdb.fetch_movie_by_id(movie_id, language)
    if not movie:
        movie = vs.get_movie_from_store(movie_id)
    if not movie:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Movie not found.")

    trailer_url = await tmdb.fetch_trailer_url(movie_id)
    rec_state = await graph.ainvoke(
        {
            "query": f"{movie['title']} {movie.get('genres', '')}",
            "mode": "vibe",
            "language": language,
            "industry": industry,
            "vibe_preference": "All Vibes",
            "limit": 8,
            "effective_prompt": f"{movie['title']} {movie.get('genres', '')} {movie.get('overview', '')[:120]}",
            "target_movie": movie,
            "target_trailer_url": trailer_url,
            "candidates": [],
            "best_distance": 999.0,
            "fallback_triggered": False,
            "retry_count": 0,
            "recommendations": [],
            "pipeline_steps": [],
        }
    )

    similar = _dedupe_movies(rec_state.get("recommendations", []), exclude_movie=movie)[:8]
    return MovieDetailResponse(movie=movie, trailer_url=trailer_url, similar_movies=similar)


@app.post("/api/auth/login", response_model=AuthResponse)
async def auth_login(payload: AuthRequest):
    fb: FirebaseService = app.state.firebase_service
    return await fb.login(payload.email, payload.password)


@app.post("/api/auth/signup", response_model=AuthResponse)
async def auth_signup(payload: AuthRequest):
    fb: FirebaseService = app.state.firebase_service
    return await fb.signup(payload.email, payload.password)


@app.get("/api/user/memory", response_model=UserMemoryResponse)
async def get_user_memory(auth: tuple[str, str] = Depends(_extract_auth_headers)):
    uid, token = auth
    fb: FirebaseService = app.state.firebase_service
    return await fb.get_user_memory(uid, token)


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
    return await fb.add_history(uid, token, payload.query)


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

