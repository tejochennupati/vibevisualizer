"""Unit tests for VibeVisualizer backend services, filters, and LangGraph routing."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings
from app.firebase_service import _normalize_favorites_map, _normalize_history_list
from app.models import DiscoverRequest, MovieItem
from app.tmdb_service import TMDBService, _build_trailer_payload, clean_movie_title
from app.tools import (
    _clean_cse_tmdb_title,
    execute_tool_call,
    extract_youtube_video_id,
    filter_candidates_by_filters,
    safe_parse_groq_json,
)


class TestConfigAndModels(unittest.TestCase):
    def test_settings_loaded_keys(self):
        self.assertTrue(bool(settings.tmdb_api_key))
        self.assertTrue(bool(settings.groq_api_key))
        self.assertTrue(bool(settings.firebase_api_key))
        self.assertTrue(settings.index_file.name == "movie_index.faiss")
        self.assertTrue(settings.metadata_file.name == "movie_metadata.json")
        self.assertAlmostEqual(settings.distance_threshold, 0.35)

    def test_discover_request_validation(self):
        req = DiscoverRequest(query="neon noir", mode="vibe")
        self.assertEqual(req.limit, 12)
        self.assertEqual(req.language, "All Languages")


class TestToolsAndFiltering(unittest.TestCase):
    def test_clean_cse_tmdb_title_preserves_hyphens(self):
        self.assertEqual(
            _clean_cse_tmdb_title("Spider-Man: Across the Spider-Verse (2023) — The Movie Database (TMDB)"),
            "Spider-Man: Across the Spider-Verse",
        )
        self.assertEqual(
            _clean_cse_tmdb_title("Mission: Impossible - Fallout - The Movie Database (TMDB)"),
            "Mission: Impossible - Fallout",
        )

    def test_clean_movie_title(self):
        self.assertEqual(clean_movie_title('"Inception" (2010)'), "Inception")

    def test_safe_parse_groq_json(self):
        self.assertEqual(safe_parse_groq_json('{"movies": ["RRR", "Kantara"]}'), ["RRR", "Kantara"])
        self.assertEqual(safe_parse_groq_json('Here you go: {"movies": ["Inception"]}'), ["Inception"])

    def test_filter_candidates_by_language_and_industry(self):
        pool = [
            {"id": 1, "title": "RRR", "orig_lang": "te", "rating": 8.0, "year": "2022"},
            {"id": 2, "title": "Inception", "orig_lang": "en", "rating": 8.8, "year": "2010"},
            {"id": 3, "title": "Parasite", "orig_lang": "ko", "rating": 8.5, "year": "2019"},
        ]
        south_indian = filter_candidates_by_filters(pool, "All Languages", "🔥 South Indian Cinema")
        self.assertEqual([m["id"] for m in south_indian], [1])

        english = filter_candidates_by_filters(pool, "English", "🌟 All Cinema Regions")
        self.assertEqual([m["id"] for m in english], [2])

    def test_execute_tool_call_filter_criteria(self):
        pool = [
            {"id": 1, "title": "Old Low", "rating": 6.2, "year": "2005"},
            {"id": 2, "title": "New High", "rating": 8.3, "year": "2022"},
        ]
        tmdb_mock = MagicMock(spec=TMDBService)
        res = asyncio.run(
            execute_tool_call(
                "filter_movies_by_criteria",
                {"min_rating": 7.5, "min_year": 2015},
                pool,
                tmdb_mock,
            )
        )
        self.assertEqual([m["id"] for m in res["filtered_candidates"]], [2])


class TestTMDBFormatting(unittest.TestCase):
    def test_format_movie_item(self):
        async def _run():
            async with httpx.AsyncClient() as client:
                svc = TMDBService(client, settings)
                item = svc.format_movie_item(
                    {
                        "id": 27205,
                        "title": "Inception",
                        "release_date": "2010-07-16",
                        "vote_average": 8.4,
                        "poster_path": "/abc.jpg",
                        "overview": "Dream heist inside the subconscious.",
                        "genre_ids": [28, 878],
                        "original_language": "en",
                        "popularity": 60.0,
                    },
                    {28: "Action", 878: "Science Fiction"},
                    target_language="Telugu",
                    include_dub_label=False,
                )
                self.assertIsNotNone(item)
                validated = MovieItem(**item)
                self.assertEqual(validated.id, 27205)
                self.assertEqual(validated.genres, "Action • Science Fiction")
                self.assertEqual(validated.audio, "English (Original)")

        asyncio.run(_run())


class TestTrailersAndFirebaseNormalization(unittest.TestCase):
    def test_extract_youtube_video_id_and_payload(self):
        self.assertEqual(
            extract_youtube_video_id("https://www.youtube.com/watch?v=YoHD9XEInc0"),
            "YoHD9XEInc0",
        )
        self.assertEqual(
            extract_youtube_video_id("https://youtu.be/YoHD9XEInc0?si=123"),
            "YoHD9XEInc0",
        )
        payload = _build_trailer_payload("YoHD9XEInc0")
        self.assertEqual(payload["trailer_url"], "https://www.youtube.com/watch?v=YoHD9XEInc0")
        self.assertEqual(
            payload["youtube_embed_url"],
            "https://www.youtube-nocookie.com/embed/YoHD9XEInc0?autoplay=1&rel=0",
        )

    def test_firebase_normalization(self):
        favs = _normalize_favorites_map(
            {
                "1": {"id": 1, "title": "Older", "savedAt": "2026-01-01T00:00:00Z"},
                "2": {"id": 2, "title": "Newer", "savedAt": "2026-02-01T00:00:00Z"},
            }
        )
        self.assertEqual([m["id"] for m in favs], [2, 1])
        hist = _normalize_history_list(["dark noir", {"query": "RRR", "mode": "title", "timestamp": "2026-02-01"}])
        self.assertEqual(len(hist), 2)
        self.assertEqual(hist[1]["mode"], "title")


if __name__ == "__main__":
    unittest.main(verbosity=2)
