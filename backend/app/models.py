"""Pydantic request and response models for VibeVisualizer API."""

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class MovieItem(BaseModel):
    """Normalized movie card payload shared across retrieval, LLM, and UI."""

    id: int
    title: str
    year: str = "N/A"
    rating: float = 0.0
    poster: str
    overview: str = ""
    audio: str = "Unknown"
    subtitles: str = "English, Multi-Sub"
    genres: str = "Drama • Action"
    orig_lang: str = ""
    popularity: float = 0.0
    vibe_reason: str = ""
    match_score: Optional[int] = None
    savedAt: Optional[str] = None

    @field_validator("poster")
    @classmethod
    def _validate_poster_scheme(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned.startswith(("https://", "http://")):
            raise ValueError("Poster URL must start with http:// or https://")
        return cleaned


class DiscoverRequest(BaseModel):
    """Payload for POST /api/discover."""

    query: str = Field(..., min_length=1, max_length=500)
    mode: Literal["vibe", "title"] = "vibe"
    language: str = "All Languages"
    industry: str = "🌟 All Cinema Regions"
    vibe_preference: str = "All Vibes"
    limit: int = Field(default=20, ge=4, le=30)


class DiscoverResponse(BaseModel):
    """Response for POST /api/discover."""

    mode: Literal["vibe", "title"]
    query: str
    target_movie: Optional[MovieItem] = None
    target_trailer_url: Optional[str] = None
    target_embed_url: Optional[str] = None
    target_video_id: Optional[str] = None
    recommendations: list[MovieItem] = Field(default_factory=list)
    fallback_triggered: bool = False
    best_distance: float = 999.0
    pipeline_steps: list[str] = Field(default_factory=list)
    status_note: Optional[str] = None


class MovieDetailResponse(BaseModel):
    """Response for GET /api/movie/{movie_id}."""

    movie: MovieItem
    trailer_url: Optional[str] = None
    youtube_embed_url: Optional[str] = None
    video_id: Optional[str] = None
    similar_movies: list[MovieItem] = Field(default_factory=list)


class AuthRequest(BaseModel):
    """Email/password credentials for Firebase Identity Toolkit v1."""

    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)


class RefreshTokenRequest(BaseModel):
    """Firebase refresh token exchange payload."""

    refresh_token: str = Field(..., min_length=10)


class AuthResponse(BaseModel):
    """Authenticated user session data returned to the frontend."""

    email: str
    localId: str
    idToken: str
    refreshToken: str = ""
    expiresIn: str = "3600"


class HistoryItem(BaseModel):
    """Timestamped user search query stored in Firebase RTDB."""

    query: str
    mode: Literal["vibe", "title"] = "vibe"
    timestamp: str = ""


class UserMemoryResponse(BaseModel):
    """Per-user Vibe Memory snapshot stored in Firebase RTDB."""

    favorites: list[MovieItem] = Field(default_factory=list)
    history: list[HistoryItem] = Field(default_factory=list)
    vibe_preference: str = "All Vibes"


class FavoriteToggleRequest(BaseModel):
    movie: MovieItem


class HistorySaveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    mode: Literal["vibe", "title"] = "vibe"


class VibePreferenceRequest(BaseModel):
    vibe_preference: str = "All Vibes"
