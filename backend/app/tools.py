"""Tools schema, region/language filtering, Google CSE search, and Groq JSON helpers."""

import json
import re
import urllib.parse
from typing import Any

import httpx

from .config import Settings
from .tmdb_service import TMDBService

LANGUAGE_TO_CODES: dict[str, set[str]] = {
    "Telugu": {"te"},
    "Hindi": {"hi"},
    "Tamil": {"ta"},
    "Malayalam": {"ml"},
    "Kannada": {"kn"},
    "English": {"en"},
    "Korean": {"ko"},
    "Japanese": {"ja"},
}

INDUSTRY_TO_LANGS: dict[str, set[str]] = {
    "Hollywood": {"en"},
    "Indian Cinema": {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa"},
    "Bollywood": {"hi"},
    "South Indian": {"te", "ta", "ml", "kn"},
    "East Asian": {"ko", "ja", "zh", "cn"},
}

TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_movie_trailer",
            "description": "Fetch official YouTube trailer URL for a movie title or TMDB movie ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "movie_id": {
                        "type": "integer",
                        "description": "The TMDB numerical ID of the movie.",
                    },
                    "movie_title": {
                        "type": "string",
                        "description": "The title of the movie.",
                    },
                },
                "required": ["movie_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "filter_movies_by_criteria",
            "description": "Filter candidate movies strictly by minimum rating or release year cutoff.",
            "parameters": {
                "type": "object",
                "properties": {
                    "min_rating": {
                        "type": "number",
                        "description": "Minimum TMDB vote rating out of 10 (e.g. 7.5).",
                    },
                    "min_year": {
                        "type": "integer",
                        "description": "Minimum release year cutoff (e.g. 2010).",
                    },
                },
            },
        },
    },
]


def filter_candidates_by_filters(
    candidates: list[dict[str, Any]],
    language: str,
    industry: str,
) -> list[dict[str, Any]]:
    """Apply language and cinema-region filtering, keeping candidates aligned with UI filters."""
    allowed_langs: set[str] | None = None

    if language and language != "All Languages" and language in LANGUAGE_TO_CODES:
        allowed_langs = set(LANGUAGE_TO_CODES[language])

    for key, langs in INDUSTRY_TO_LANGS.items():
        if key.lower() in (industry or "").lower():
            allowed_langs = langs if allowed_langs is None else (allowed_langs & langs or allowed_langs)
            break

    if not allowed_langs:
        return candidates

    return [m for m in candidates if (m.get("orig_lang") or "").lower() in allowed_langs]


def safe_parse_groq_json(raw_text: str) -> list[str]:
    """Extract movie title arrays robustly from Groq LLM responses."""
    if not raw_text:
        return []
    try:
        data = json.loads(raw_text)
        if isinstance(data, dict):
            movies = data.get("movies", [])
            return [str(m) for m in movies if m]
        if isinstance(data, list):
            return [str(m) for m in data if m]
    except Exception:
        pass

    try:
        match = re.search(r'\{.*"movies"\s*:\s*(\[.*?\])\s*\}', raw_text, re.DOTALL)
        if match:
            return [str(m) for m in json.loads(match.group(1)) if m]
    except Exception:
        pass

    try:
        titles = re.findall(r'"([^"]+)"', raw_text)
        return [t for t in titles if len(t) > 2 and t.lower() != "movies"]
    except Exception:
        return []


def _clean_cse_tmdb_title(raw_title: str) -> str:
    """Clean Google CSE TMDB search result titles without breaking hyphenated movie names."""
    if not raw_title:
        return ""
    cleaned = raw_title.split("—")[0]
    cleaned = re.sub(r"\s*[-–|]\s*The Movie Database.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\(\d{4}\)\s*$", "", cleaned)
    return cleaned.replace("TMDB", "").strip()


async def google_cse_search(
    client: httpx.AsyncClient,
    settings: Settings,
    query: str,
    language: str = "All Languages",
    industry: str = "All Cinema Regions",
) -> list[str]:
    """Execute site-restricted Google CSE search against themoviedb.org/movie/."""
    if not settings.google_search_api_key or not settings.google_cse_id:
        return []

    qualifiers = [query]
    if language and language != "All Languages":
        qualifiers.append(language)
    if industry and "All" not in industry:
        clean_ind = re.sub(r"[^\w\s]", "", industry).strip()
        if clean_ind:
            qualifiers.append(clean_ind)

    search_q = f"{' '.join(qualifiers)} site:themoviedb.org/movie/"
    req_url = (
        f"https://www.googleapis.com/customsearch/v1"
        f"?key={settings.google_search_api_key}"
        f"&cx={settings.google_cse_id}"
        f"&q={urllib.parse.quote(search_q)}"
    )
    try:
        res = await client.get(req_url, timeout=5.0)
        if res.status_code == 200:
            items = res.json().get("items", [])
            titles = []
            for it in items:
                title = _clean_cse_tmdb_title(it.get("title", ""))
                if title:
                    titles.append(title)
            return titles
    except Exception:
        pass
    return []


async def execute_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    candidate_pool: list[dict[str, Any]],
    tmdb_service: TMDBService,
) -> dict[str, Any]:
    """Execute Groq-requested tool call against TMDb or candidate filters."""
    if tool_name == "get_movie_trailer":
        m_id = arguments.get("movie_id")
        trailer_url = await tmdb_service.fetch_trailer_url(int(m_id)) if m_id else None
        return {"movie_id": m_id, "trailer_url": trailer_url}

    if tool_name == "filter_movies_by_criteria":
        min_rating = float(arguments.get("min_rating") or 0.0)
        min_year = int(arguments.get("min_year") or 0)
        filtered = []
        for m in candidate_pool:
            try:
                yr = int(m.get("year") or 0)
            except Exception:
                yr = 0
            rt = float(m.get("rating") or 0.0)
            if rt >= min_rating and yr >= min_year:
                filtered.append(m)
        return {"filtered_candidates": filtered}

    return {}

