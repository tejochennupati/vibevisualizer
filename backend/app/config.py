"""Environment configuration, CPU thread optimization, and settings loader."""

import os

# Pre-import CPU & HuggingFace thread optimization (must run before torch/transformers)
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "0")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent

# Load .env from project root or backend directory
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _load_streamlit_secrets() -> dict[str, Any]:
    """Optional fallback reader for .streamlit/secrets.toml without importing streamlit."""
    secrets_path = ROOT_DIR / ".streamlit" / "secrets.toml"
    if not secrets_path.exists():
        return {}
    try:
        with secrets_path.open("rb") as f:
            return tomllib.load(f)
    except Exception:
        return {}


_TOML_SECRETS = _load_streamlit_secrets()


def get_secret(key: str, default: str = "") -> str:
    """Resolve configuration from environment variables first, then .streamlit/secrets.toml."""
    val = os.getenv(key)
    if val:
        return val.strip()
    toml_val = _TOML_SECRETS.get(key)
    if isinstance(toml_val, str) and toml_val.strip():
        return toml_val.strip()
    return default


def _resolve_asset_path(env_key: str, default_filename: str) -> Path:
    custom = os.getenv(env_key)
    if custom:
        return Path(custom)
    root_candidate = ROOT_DIR / default_filename
    if root_candidate.exists():
        return root_candidate
    return BACKEND_DIR / default_filename


@dataclass(frozen=True)
class Settings:
    """Application settings loaded once at startup."""

    groq_api_key: str = field(default_factory=lambda: get_secret("GROQ_API_KEY"))
    tmdb_api_key: str = field(default_factory=lambda: get_secret("TMDB_API_KEY"))
    google_search_api_key: str = field(default_factory=lambda: get_secret("GOOGLE_SEARCH_API_KEY"))
    google_cse_id: str = field(default_factory=lambda: get_secret("GOOGLE_CSE_ID"))
    firebase_api_key: str = field(default_factory=lambda: get_secret("FIREBASE_API_KEY"))
    firebase_database_url: str = field(
        default_factory=lambda: get_secret("FIREBASE_DATABASE_URL").rstrip("/")
    )

    tmdb_base_url: str = "https://api.themoviedb.org/3"
    tmdb_img_base_url: str = "https://image.tmdb.org/t/p/w500"
    distance_threshold: float = 0.35

    index_file: Path = field(
        default_factory=lambda: _resolve_asset_path("FAISS_INDEX_PATH", "movie_index.faiss")
    )
    metadata_file: Path = field(
        default_factory=lambda: _resolve_asset_path("MOVIE_METADATA_PATH", "movie_metadata.json")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in (
                os.getenv("ALLOWED_ORIGINS")
                or os.getenv(
                    "CORS_ORIGINS",
                    "http://localhost:3000,http://127.0.0.1:3000,https://yourdomain.com,https://www.yourdomain.com",
                )
            ).split(",")
            if origin.strip()
        ]
    )
    cors_origin_regex: Optional[str] = field(
        default_factory=lambda: os.getenv("CORS_ORIGIN_REGEX", "").strip() or None
    )


settings = Settings()

