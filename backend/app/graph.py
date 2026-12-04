"""LangGraph orchestration for VibeVisualizer discovery, critic fallback, and Groq reasoning."""

import asyncio
import json
import logging
import re
from typing import Any, Literal, Optional, TypedDict

logger = logging.getLogger(__name__)

import httpx
from groq import AsyncGroq

try:
    from langgraph.graph import END, StateGraph
except (ImportError, OSError) as exc:
    END = "__end__"  # type: ignore
    StateGraph = None  # type: ignore
    logger.warning("LangGraph StateGraph unavailable (%s). Using native async graph runner.", exc)

from .config import Settings
from .retrieval import VectorStoreManager
from .tmdb_service import TMDBService
from .tools import (
    TOOLS_SCHEMA,
    execute_tool_call,
    extract_installment_order,
    filter_candidates_by_filters,
    google_cse_search,
    is_exact_title_match,
    safe_parse_groq_json,
)


class AgentState(TypedDict):
    """Shared state passed across LangGraph discovery nodes."""

    query: str
    mode: Literal["vibe", "title"]
    language: str
    industry: str
    vibe_preference: str
    limit: int
    effective_prompt: str
    target_movie: Optional[dict[str, Any]]
    matched_movies: list[dict[str, Any]]
    target_trailer_url: Optional[str]
    target_embed_url: Optional[str]
    target_video_id: Optional[str]
    candidates: list[dict[str, Any]]
    best_distance: float
    fallback_triggered: bool
    pre_ranked_candidates: bool
    retry_count: int
    recommendations: list[dict[str, Any]]
    pipeline_steps: list[str]
    status_note: Optional[str]


def _dedupe_movies(
    items: list[dict[str, Any]],
    exclude_movie: Optional[dict[str, Any]] = None,
    exclude_movies: Optional[list[dict[str, Any]]] = None,
) -> list[dict[str, Any]]:
    """Deduplicate movie dicts by TMDB ID and normalized (title, year)."""
    seen_ids: set[int] = set()
    seen_title_years: set[str] = set()
    to_exclude: list[dict[str, Any]] = []
    if exclude_movie:
        to_exclude.append(exclude_movie)
    if exclude_movies:
        to_exclude.extend(exclude_movies)

    for ex in to_exclude:
        if ex and ex.get("id"):
            seen_ids.add(int(ex["id"]))
            t = str(ex.get("title", "")).strip().lower()
            y = str(ex.get("year", "")).strip()
            if t:
                seen_title_years.add(f"{t}::{y}")

    unique: list[dict[str, Any]] = []
    for item in items:
        if not item or not isinstance(item, dict) or not item.get("id"):
            continue
        m_id = int(item["id"])
        norm_title = str(item.get("title", "")).strip().lower()
        year = str(item.get("year", "")).strip()
        key = f"{norm_title}::{year}"
        if m_id not in seen_ids and key not in seen_title_years:
            seen_ids.add(m_id)
            seen_title_years.add(key)
            unique.append(item)
    return unique


def _groq_reasoning_kwargs(model_name: str) -> dict[str, Any]:
    """Keep reasoning models fast and within TPM limits by capping internal reasoning tokens."""
    if model_name == "qwen/qwen3.8-27b":
        return {"reasoning_effort": "none"}
    if model_name.startswith("openai/gpt-oss-"):
        return {"reasoning_effort": "low"}
    return {}


def _groq_max_tokens(model_name: str, qwen_cap: int = 640, oss_cap: int = 1400) -> int:
    """Respect qwen's 1000 OTPM ceiling while giving gpt-oss room for reasoning tokens."""
    if model_name == "qwen/qwen3.8-27b":
        return qwen_cap
    return oss_cap


_NOVELTY_BACKFILL_PATTERN = re.compile(
    r"\b(minions|despicable me|toy story|moana|coyote vs\.? acme|thundermans|megamind|smurfs|paw patrol|peppa|trolls|boss baby|epic)\b",
    re.IGNORECASE,
)
_FAMILY_QUERY_PATTERN = re.compile(
    r"\b(animation|animated|cartoon|kids|family|pixar|disney|minions|toy story|moana)\b",
    re.IGNORECASE,
)
_INDIAN_LANGS = {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa"}


def build_discover_graph(
    settings: Settings,
    http_client: httpx.AsyncClient,
    tmdb_service: TMDBService,
    vector_store: VectorStoreManager,
    groq_client: Optional[AsyncGroq],
):
    """Compile the LangGraph StateGraph for dual-mode vibe/movie discovery."""

    async def _groq_title_vibe_bridge(
        raw_title: str,
        language: str,
        industry: str,
        context_hint: str = "",
    ) -> tuple[str, list[tuple[str, str, str, str]], dict[str, Any]]:
        """Derive movie-specific vibe keywords, 22 closely related films, and metadata via Groq."""
        if not groq_client:
            return f"{raw_title} action drama thriller cinema", [], {}

        sys_p = (
            "You are an expert film curator covering Hollywood, Bollywood, South Indian, East Asian, and World cinema.\n"
            "Given a target movie (use Context cast/year when provided to disambiguate titles like 'HIT' or 'Animal'), return strictly valid JSON:\n"
            '- "vibe_query": concise 10-14 word query capturing the movie\'s exact story, tone, subgenre, era, and cinema language/tradition.\n'
            '- "genres": 2-3 accurate genres separated by " • " (e.g. "Crime • Drama").\n'
            '- "overview": crisp 1-2 sentence premise of the target movie.\n'
            '- "rating": IMDb/TMDB vote score out of 10 (number).\n'
            '- "orig_lang": ISO 639-1 2-letter language code (e.g. "en", "hi", "te", "kn", "ta", "ml").\n'
            '- "related": array of 18 distinct real feature films MOST closely aligned to THIS specific movie\'s story, themes, tone, and cinema tradition '
            '(sequels/franchise entries first, then direct thematic/tonal/regional peers; NEVER routine unrelated blockbusters). '
            'Each item MUST be a compact pipe string: "Exact Title | Genre1 • Genre2 | 2-letter-lang | 3-5 word connection".'
        )
        hint_part = f" | Context: {context_hint}" if context_hint else ""
        user_p = f'Target movie: "{raw_title}"{hint_part} | Language filter: {language} | Region filter: {industry}'
        for model_name in ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"):
            try:
                resp = await groq_client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": sys_p},
                        {"role": "user", "content": user_p},
                    ],
                    temperature=0.2,
                    max_tokens=_groq_max_tokens(model_name, qwen_cap=640, oss_cap=1400),
                    timeout=5.0,
                    response_format={"type": "json_object"},
                    **_groq_reasoning_kwargs(model_name),
                )
                content = resp.choices[0].message.content or "{}"
                parsed = json.loads(content)
                vibe_q = str(parsed.get("vibe_query") or "").strip()
                raw_related = parsed.get("related") or parsed.get("related_titles") or []
                related_entries: list[tuple[str, str, str, str]] = []
                for entry in raw_related:
                    text = str(entry or "").strip()
                    if not text:
                        continue
                    parts = [p.strip() for p in text.split("|")]
                    r_title = parts[0] if parts else ""
                    r_genres = parts[1] if len(parts) >= 2 and parts[1] else ""
                    r_lang = ""
                    r_reason = ""
                    if len(parts) >= 4:
                        cand_lang = parts[2].lower()
                        if len(cand_lang) == 2 and cand_lang.isalpha():
                            r_lang = cand_lang
                        r_reason = parts[3]
                    elif len(parts) == 3:
                        r_reason = parts[2]
                    if r_title:
                        related_entries.append((r_title, r_genres, r_lang, r_reason))
                meta = {
                    "genres": str(parsed.get("genres") or "").strip(),
                    "overview": str(parsed.get("overview") or "").strip(),
                    "rating": parsed.get("rating"),
                    "orig_lang": str(parsed.get("orig_lang") or "").strip().lower(),
                }
                if vibe_q or related_entries:
                    return (
                        vibe_q or f"{raw_title} action drama thriller cinema",
                        related_entries,
                        meta,
                    )
            except Exception as exc:
                logger.warning("Groq bridge failed on %s: %r", model_name, exc)
                continue
        return "", [], {}

    async def _hydrate_related_titles(
        entries: list[tuple[str, str, str, str]],
        language: str,
        exclude_movies: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Resolve Groq-curated related titles concurrently while preserving rank order and reasons."""
        if not entries:
            return []

        capped = entries[:22]
        resolved: list[Optional[dict[str, Any]]] = [None] * len(capped)
        missing_indices: list[int] = []

        for idx, (s_title, r_genres, r_lang, r_reason) in enumerate(capped):
            found = vector_store.find_movie_by_title(s_title, language)
            if found:
                item = dict(found)
                if r_genres and item.get("genres") in ("", "Feature Film", "Action • Drama"):
                    item["genres"] = r_genres
                if r_lang and not item.get("orig_lang"):
                    item["orig_lang"] = r_lang
                if r_reason:
                    item["vibe_reason"] = r_reason
                resolved[idx] = item
            else:
                missing_indices.append(idx)

        if missing_indices:
            fetched = await asyncio.gather(
                *(
                    tmdb_service.fetch_public_single_movie(capped[idx][0], language)
                    for idx in missing_indices
                ),
                return_exceptions=True,
            )
            for idx, hit in zip(missing_indices, fetched):
                if isinstance(hit, dict):
                    item = dict(hit)
                    _, r_genres, r_lang, r_reason = capped[idx]
                    if r_genres:
                        item["genres"] = r_genres
                    if r_lang and not item.get("orig_lang"):
                        item["orig_lang"] = r_lang
                    if r_reason:
                        item["vibe_reason"] = r_reason
                        if "theatrical feature" in str(item.get("overview") or "").lower():
                            item["overview"] = f"{r_reason}. {item.get('overview', '')}".strip()
                    resolved[idx] = item

        ordered = [m for m in resolved if isinstance(m, dict)]
        return _dedupe_movies(ordered, exclude_movies=exclude_movies)

    async def router_node(state: AgentState) -> dict[str, Any]:
        query = state["query"].strip()
        mode = state["mode"]
        language = state["language"]
        vibe_pref = state["vibe_preference"]
        steps = list(state.get("pipeline_steps", []))

        target_movie = state.get("target_movie")
        matched_movies: list[dict[str, Any]] = list(state.get("matched_movies") or [])
        state_candidates: list[dict[str, Any]] = []
        target_trailer = state.get("target_trailer_url")
        target_embed = state.get("target_embed_url")
        target_vid = state.get("target_video_id")
        status_note: Optional[str] = None

        pre_ranked_candidates = False
        if mode == "title":
            steps.append(f"Router: Locating film(s) matching '{query}' via TMDb")
            tmdb_matches: list[dict[str, Any]] = []
            used_public_fallback = False
            if target_movie:
                all_matches = [target_movie]
                matched_label = target_movie.get("title", query)
            else:
                tmdb_matches, tmdb_label = await tmdb_service.fetch_matching_movies_by_title(
                    query, language, preferred_industry=state["industry"]
                )
                local_matches, local_label = vector_store.find_movies_by_title(query, language)
                all_matches = _dedupe_movies(tmdb_matches + local_matches)
                matched_label = tmdb_label or local_label or query

                needs_public_check = (not all_matches) or (
                    not tmdb_matches
                    and (
                        len(all_matches) == 1
                        and not is_exact_title_match(
                            all_matches[0].get("title", ""), matched_label
                        )
                    )
                )
                if needs_public_check:
                    public_matches, public_label = await tmdb_service.fetch_public_movies_by_title(
                        query, language, preferred_industry=state["industry"]
                    )
                    if public_matches:
                        all_matches = _dedupe_movies(all_matches + public_matches)
                        matched_label = matched_label or public_label
                        used_public_fallback = True
                        exact_only = [
                            m
                            for m in all_matches
                            if is_exact_title_match(m.get("title", ""), matched_label)
                        ]
                        if exact_only:
                            all_matches = exact_only
                        elif len(all_matches) > 1:
                            all_matches.sort(
                                key=lambda m: extract_installment_order(
                                    m.get("title", ""), m.get("year")
                                )
                            )

            if len(all_matches) == 1:
                target_movie = dict(all_matches[0])
                matched_movies = [target_movie]
                trailer_coro = tmdb_service.fetch_trailer_info(
                    int(target_movie["id"]),
                    title=target_movie.get("title", ""),
                    year=target_movie.get("year", ""),
                )
                if not tmdb_matches:
                    trailer_task = asyncio.create_task(trailer_coro)
                    wiki_summary = ""
                    if used_public_fallback or "theatrical feature" in str(target_movie.get("overview") or "").lower():
                        wiki_summary = await tmdb_service.fetch_wikipedia_summary(
                            target_movie.get("title", query),
                            year=target_movie.get("year", ""),
                            overview_hint=target_movie.get("overview", ""),
                        )
                    hint_text = wiki_summary or str(target_movie.get("overview") or "")[:160]
                    hint = f"{target_movie.get('title')} ({target_movie.get('year', '')}) - {hint_text}"
                    trailer_info, (vibe_q, suggested_titles, target_meta) = await asyncio.gather(
                        trailer_task,
                        _groq_title_vibe_bridge(
                            target_movie.get("title", query), language, state["industry"], context_hint=hint
                        ),
                    )
                    if used_public_fallback:
                        if wiki_summary:
                            target_movie["overview"] = wiki_summary
                            lowered_wiki = wiki_summary.lower()
                            for lang_word, code in (
                                ("hindi-language", "hi"),
                                ("telugu-language", "te"),
                                ("kannada-language", "kn"),
                                ("tamil-language", "ta"),
                                ("malayalam-language", "ml"),
                                ("korean-language", "ko"),
                                ("japanese-language", "ja"),
                            ):
                                if lang_word in lowered_wiki and not target_movie.get("orig_lang"):
                                    target_movie["orig_lang"] = code
                                    break
                        if target_meta:
                            if target_meta.get("genres"):
                                target_movie["genres"] = target_meta["genres"]
                            if not wiki_summary and len(str(target_meta.get("overview") or "")) > len(str(target_movie.get("overview") or "")):
                                target_movie["overview"] = target_meta["overview"]
                            if not float(target_movie.get("rating") or 0.0):
                                try:
                                    r_val = float(target_meta.get("rating") or 0.0)
                                    if 1.0 <= r_val <= 10.0:
                                        target_movie["rating"] = round(r_val, 1)
                                except (TypeError, ValueError):
                                    pass
                            if not target_movie.get("orig_lang") and len(str(target_meta.get("orig_lang") or "")) == 2:
                                target_movie["orig_lang"] = target_meta["orig_lang"]
                    state_candidates = await _hydrate_related_titles(
                        suggested_titles, language, exclude_movies=[target_movie]
                    )
                    pre_ranked_candidates = len(state_candidates) >= 10
                    effective_prompt = vibe_q or (
                        f"{target_movie.get('genres', '')} {target_movie.get('overview', '')[:180]}"
                    ).strip() or target_movie["title"]
                else:
                    trailer_info = await trailer_coro
                    effective_prompt = (
                        f"{target_movie.get('genres', '')} "
                        f"{target_movie.get('overview', '')[:180]}"
                    ).strip() or target_movie["title"]

                target_trailer = trailer_info.get("trailer_url")
                target_embed = trailer_info.get("youtube_embed_url")
                target_vid = trailer_info.get("video_id")
                matched_movies = [target_movie]
                tmdb_service._movie_cache[f"id:{target_movie['id']}:All Languages"] = dict(target_movie)
                steps.append(
                    f"Router: Single title match '{target_movie.get('title')}' ({target_movie.get('year', 'N/A')})"
                )
            elif len(all_matches) > 1:
                target_movie = None
                target_trailer = None
                target_embed = None
                target_vid = None
                matched_movies = [dict(m) for m in all_matches]
                lead = matched_movies[0]
                if not tmdb_matches:
                    wiki_summary = ""
                    if used_public_fallback or "theatrical feature" in str(lead.get("overview") or "").lower():
                        wiki_summary = await tmdb_service.fetch_wikipedia_summary(
                            lead.get("title", query),
                            year=lead.get("year", ""),
                            overview_hint=lead.get("overview", ""),
                        )
                    hint_text = wiki_summary or str(lead.get("overview") or "")[:160]
                    hint = f"{lead.get('title')} ({lead.get('year', '')}) - {hint_text}"
                    vibe_q, suggested_titles, target_meta = await _groq_title_vibe_bridge(
                        lead.get("title", query), language, state["industry"], context_hint=hint
                    )
                    if used_public_fallback:
                        inferred_lang = ""
                        if wiki_summary:
                            lead["overview"] = wiki_summary
                            lowered_wiki = wiki_summary.lower()
                            for lang_word, code in (
                                ("hindi-language", "hi"),
                                ("telugu-language", "te"),
                                ("kannada-language", "kn"),
                                ("tamil-language", "ta"),
                                ("malayalam-language", "ml"),
                            ):
                                if lang_word in lowered_wiki:
                                    inferred_lang = code
                                    break
                        for m in matched_movies:
                            if inferred_lang and not m.get("orig_lang"):
                                m["orig_lang"] = inferred_lang
                            if target_meta:
                                if target_meta.get("genres"):
                                    m["genres"] = target_meta["genres"]
                                if not float(m.get("rating") or 0.0):
                                    try:
                                        r_val = float(target_meta.get("rating") or 0.0)
                                        if 1.0 <= r_val <= 10.0:
                                            m["rating"] = round(r_val, 1)
                                    except (TypeError, ValueError):
                                        pass
                                if not m.get("orig_lang") and len(str(target_meta.get("orig_lang") or "")) == 2:
                                    m["orig_lang"] = target_meta["orig_lang"]
                            tmdb_service._movie_cache[f"id:{m['id']}:All Languages"] = dict(m)
                    state_candidates = await _hydrate_related_titles(
                        suggested_titles, language, exclude_movies=matched_movies
                    )
                    pre_ranked_candidates = len(state_candidates) >= 10
                    effective_prompt = vibe_q or (
                        f"{lead.get('genres', '')} {lead.get('overview', '')[:180]}"
                    ).strip() or lead["title"]
                else:
                    effective_prompt = (
                        f"{lead.get('genres', '')} "
                        f"{lead.get('overview', '')[:180]}"
                    ).strip() or lead["title"]
                steps.append(
                    f"Router: Multi-match ({len(matched_movies)} distinct films named '{matched_label}'); omitting single-target trailer banner"
                )
            else:
                target_movie = None
                matched_movies = []
                tmdb_failed = bool(tmdb_service.last_error)

                # Local catalog/vector fallback + Groq title-to-vibe bridge when all direct lookups miss
                vibe_q, suggested_titles, _ = await _groq_title_vibe_bridge(
                    query, language, state["industry"]
                )
                effective_prompt = vibe_q or f"{query} drama action thriller cinema"
                state_candidates = await _hydrate_related_titles(
                    suggested_titles, language, exclude_movies=[]
                )
                pre_ranked_candidates = len(state_candidates) >= 10

                if tmdb_failed and not state_candidates:
                    status_note = (
                        "Live TMDB lookup is temporarily unavailable on this network — "
                        "showing closest matches from the local cinema catalog."
                    )
                elif not state_candidates:
                    status_note = (
                        f"No exact title match for '{query}' — "
                        "showing closest matches from the cinema catalog."
                    )

                steps.append(
                    f"Router: Fallback via Groq + catalog ({len(state_candidates)} related hits; tmdb_error={tmdb_service.last_error})"
                )
        else:
            pref_suffix = f" ({vibe_pref} tone)" if vibe_pref and vibe_pref != "All Vibes" else ""
            effective_prompt = state.get("effective_prompt") or f"{query}{pref_suffix}"
            if pref_suffix and pref_suffix not in effective_prompt:
                effective_prompt = f"{effective_prompt}{pref_suffix}"
            steps.append(f"Router: Encoding natural-language vibe prompt{pref_suffix}")

        return {
            "effective_prompt": effective_prompt,
            "target_movie": target_movie,
            "matched_movies": matched_movies,
            "candidates": state_candidates,
            "target_trailer_url": target_trailer,
            "target_embed_url": target_embed,
            "target_video_id": target_vid,
            "pre_ranked_candidates": pre_ranked_candidates,
            "pipeline_steps": steps,
            "status_note": status_note,
        }

    async def parallel_retrieve_node(state: AgentState) -> dict[str, Any]:
        effective_prompt = state["effective_prompt"]
        target_movie = state.get("target_movie")
        matched_movies = list(state.get("matched_movies") or [])
        seed_candidates = list(state.get("candidates") or [])
        if target_movie and not matched_movies:
            matched_movies = [target_movie]
        language = state["language"]
        industry = state["industry"]
        steps = list(state.get("pipeline_steps", []))

        if state["mode"] == "title" and not matched_movies and not effective_prompt:
            return {
                "candidates": [],
                "best_distance": 999.0,
                "pipeline_steps": steps,
            }

        skip_live_tmdb = (
            state["mode"] == "title"
            and not matched_movies
            and tmdb_service.last_error == "network_unavailable"
        )

        tasks: list[Any] = [
            asyncio.to_thread(vector_store.query_local, effective_prompt, 40),
        ]
        if not skip_live_tmdb:
            tasks.append(tmdb_service.fetch_now_playing(vector_store.known_ids, language))
            for seed in matched_movies[:2]:
                if seed.get("id"):
                    tasks.append(tmdb_service.fetch_direct_recommendations(int(seed["id"]), language))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        local_scored = results[0] if isinstance(results[0], list) else []
        live_raw = results[1] if len(results) > 1 and isinstance(results[1], list) else []
        tmdb_recs: list[dict[str, Any]] = []
        for rec_res in results[2:]:
            if isinstance(rec_res, list):
                tmdb_recs.extend(rec_res)

        live_scored = (
            await asyncio.to_thread(vector_store.score_live_movies, effective_prompt, live_raw)
            if live_raw
            else []
        )

        best_distance = 999.0
        merged_movies: list[dict[str, Any]] = []
        if seed_candidates:
            merged_movies.extend(seed_candidates)
        if tmdb_recs:
            merged_movies.extend(tmdb_recs)

        allow_novelty = bool(_FAMILY_QUERY_PATTERN.search(f"{state['query']} {effective_prompt}"))
        lead_lang = ""
        if matched_movies:
            lead_lang = str(matched_movies[0].get("orig_lang") or "").lower()
        target_is_indian = lead_lang in _INDIAN_LANGS

        backfill_ranked: list[tuple[float, dict[str, Any]]] = []
        stub_backfill: list[dict[str, Any]] = []
        for entry in local_scored + live_scored:
            dist = float(entry.get("distance", 999.0))
            if dist < best_distance:
                best_distance = dist
            if state["mode"] == "title" and len(seed_candidates) + len(tmdb_recs) >= 22 and dist > 0.92:
                continue
            cand = entry["movie"]
            if not allow_novelty and _NOVELTY_BACKFILL_PATTERN.search(str(cand.get("title") or "")):
                continue
            is_stub = (
                float(cand.get("rating") or 0.0) <= 0.0
                or str(cand.get("overview") or "").strip() == "A dramatic cinematic feature."
            )
            if is_stub:
                stub_backfill.append(cand)
                continue
            adj_dist = dist
            cand_lang = str(cand.get("orig_lang") or "").lower()
            if lead_lang:
                if cand_lang == lead_lang:
                    adj_dist -= 0.28
                elif target_is_indian and cand_lang in _INDIAN_LANGS:
                    adj_dist -= 0.22
                elif target_is_indian and cand_lang not in _INDIAN_LANGS:
                    adj_dist += 0.15
            backfill_ranked.append((adj_dist, cand))

        backfill_ranked.sort(key=lambda pair: pair[0])
        merged_movies.extend(cand for _, cand in backfill_ranked)
        if len(merged_movies) < 24:
            merged_movies.extend(stub_backfill)

        valid_movies = await tmdb_service.filter_valid_posters(merged_movies)
        deduped = _dedupe_movies(
            valid_movies, exclude_movie=target_movie, exclude_movies=matched_movies
        )
        filtered = filter_candidates_by_filters(deduped, language, industry)

        if state["mode"] == "title" and (
            len(tmdb_recs) >= 4
            or len(seed_candidates) >= 8
            or (matched_movies and len(deduped) >= 12)
        ):
            best_distance = min(best_distance, 0.25)

        steps.append(
            f"FAISS + Live Stream: {len(deduped)} candidates retrieved "
            f"(min L2 distance {best_distance:.2f}; {len(filtered)} match region/language filter)"
        )

        # Prefer filter-matched candidates first, then unknown-language hydrated items before other-language backfill
        min_pool = 8 if state["mode"] == "title" else 4
        unknown_lang = [m for m in deduped if not str(m.get("orig_lang") or "").strip()]
        active_candidates = (
            filtered
            if len(filtered) >= min_pool
            else _dedupe_movies(
                filtered + unknown_lang + deduped,
                exclude_movie=target_movie,
                exclude_movies=matched_movies,
            )
        )

        return {
            "candidates": active_candidates,
            "best_distance": best_distance,
            "pipeline_steps": steps,
        }

    def critic_edge(state: AgentState) -> Literal["web_fallback", "reasoning"]:
        """Evaluator node checking L2 distance confidence and filter coverage."""
        if state["mode"] == "title" and not state.get("target_movie") and not state.get("matched_movies"):
            return "reasoning"

        best_dist = state.get("best_distance", 999.0)
        candidates = state.get("candidates", [])
        retry_count = state.get("retry_count", 0)
        filtered = filter_candidates_by_filters(candidates, state["language"], state["industry"])

        if (tmdb_service.is_offline or tmdb_service.last_error == "network_unavailable") and len(candidates) >= 8:
            return "reasoning"

        if not vector_store.local_embeddings_enabled and len(candidates) >= 10 and len(filtered) >= 4:
            return "reasoning"

        if retry_count < 1 and (
            best_dist > settings.distance_threshold
            or len(filtered) < 4
            or len(candidates) < 4
        ):
            return "web_fallback"
        return "reasoning"

    async def _groq_extract_titles(
        prompt: str, language: str, industry: str
    ) -> list[str]:
        if not groq_client:
            return []

        industry_instruction = ""
        if "Hollywood" in industry:
            industry_instruction = "CRITICAL MANDATE: Only return Western/American Cinema (Hollywood)."
        elif "Bollywood" in industry:
            industry_instruction = "CRITICAL MANDATE: Only return Hindi-language Bollywood movies."
        elif "South Indian" in industry:
            industry_instruction = "CRITICAL MANDATE: Only return South Indian movies (Telugu, Tamil, Malayalam, Kannada)."
        elif "Indian" in industry:
            industry_instruction = "CRITICAL MANDATE: Only return Indian cinema movies."
        elif "East Asian" in industry:
            industry_instruction = "CRITICAL MANDATE: Only return East Asian movies (Korean, Japanese, Chinese)."

        sys_p = (
            f'Return output strictly in JSON. Provide 20 real, well-known movies matching the requested vibe.\n'
            f"Language: {language} | Industry: {industry} | {industry_instruction}\n"
            f'Format: {{"movies": ["Title 1", "Title 2"]}}'
        )
        for model_name in ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            try:
                resp = await groq_client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": sys_p},
                        {"role": "user", "content": f'Find 20 movies matching vibe: "{prompt}"'},
                    ],
                    temperature=0.3,
                    max_tokens=450,
                    timeout=5.0,
                    response_format={"type": "json_object"},
                    **_groq_reasoning_kwargs(model_name),
                )
                titles = safe_parse_groq_json(resp.choices[0].message.content or "")
                if titles:
                    return titles
            except Exception:
                continue
        return []

    async def web_fallback_node(state: AgentState) -> dict[str, Any]:
        """Google CSE + Groq title extraction + concurrent TMDb/local hydration cascade."""
        query = state["effective_prompt"]
        language = state["language"]
        industry = state["industry"]
        target_movie = state.get("target_movie")
        steps = list(state.get("pipeline_steps", []))

        steps.append(
            f"Critic Gate: Triggered Web Fallback Cascade (distance {state['best_distance']:.2f} > {settings.distance_threshold:.2f})"
        )

        cse_titles, groq_titles = await asyncio.gather(
            google_cse_search(http_client, settings, query, language, industry),
            _groq_extract_titles(query, language, industry),
        )
        combined_titles = list(dict.fromkeys(cse_titles + groq_titles))[:32]

        hydrated: list[dict[str, Any]] = []
        if combined_titles:
            if tmdb_service.last_error != "network_unavailable":
                fetched = await asyncio.gather(
                    *(tmdb_service.fetch_single_movie(t, language) for t in combined_titles),
                    return_exceptions=True,
                )
                hydrated = [m for m in fetched if isinstance(m, dict)]

            # Always supplement from local catalog matches for Groq/CSE titles
            local_hydrated = [
                m
                for m in (vector_store.find_movie_by_title(t, language) for t in combined_titles)
                if isinstance(m, dict)
            ]
            hydrated = _dedupe_movies(hydrated + local_hydrated, exclude_movie=target_movie)

        merged = _dedupe_movies(
            await tmdb_service.filter_valid_posters(hydrated + state.get("candidates", [])),
            exclude_movie=target_movie,
        )
        if not merged:
            trending = await tmdb_service.filter_valid_posters(
                await tmdb_service.fetch_trending(language)
            )
            merged = _dedupe_movies(trending, exclude_movie=target_movie)

        filtered = filter_candidates_by_filters(merged, language, industry)
        unknown_lang = [m for m in merged if not str(m.get("orig_lang") or "").strip()]
        final_pool = (
            filtered
            if len(filtered) >= 4
            else _dedupe_movies(filtered + unknown_lang + merged, exclude_movie=target_movie)
        )

        steps.append(f"Web Fallback: Hydrated {len(hydrated)} titles via Google CSE / Groq / TMDb")
        return {
            "candidates": final_pool,
            "fallback_triggered": True,
            "retry_count": state.get("retry_count", 0) + 1,
            "pipeline_steps": steps,
        }

    async def _run_groq_reasoning(
        state: AgentState, candidate_pool: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not groq_client or not candidate_pool:
            return candidate_pool

        prompt_candidates = candidate_pool[: max(state["limit"], 24)]
        context_str = "\n".join(
            f"- ID: {m['id']} | {m['title']} ({m.get('year', 'N/A')}) | "
            f"{m.get('orig_lang', '?')} | {m.get('rating', 'N/A')} | "
            f"{m.get('genres', '')} | {m.get('overview', '')[:85]}"
            for m in prompt_candidates
        )
        needs_filter_tool = state["mode"] == "vibe" and bool(
            re.search(
                r"\b(after|before|since|rating|score|imdb|above|below|under|over)\b|[><]=?\s*\d",
                state["query"].lower(),
            )
        )
        tool_step = (
            "1. If explicit rating/year constraints exist, call `filter_movies_by_criteria`.\n"
            if needs_filter_tool
            else ""
        )
        sys_prompt = (
            "You are VibeVisualizer, an expert film curator AI.\n"
            f'User Query / Vibe: "{state["query"]}"\n'
            f'Mode: {state["mode"]} | Preferred Tone: {state["vibe_preference"]} | '
            f'Language: {state["language"]} | Region: {state["industry"]}\n\n'
            f"CANDIDATE MOVIES:\n{context_str}\n\n"
            "TASK:\n"
            f"{tool_step}"
            f"Rank and select up to {state['limit']} best-matching movies from the candidates.\n"
            'Write a sharp 1-sentence "vibe_reason" explaining why each movie fits the mood/title.\n\n'
            "Return strictly valid JSON:\n"
            '{"recommendations": [{"id": 12345, "title": "Movie Title", "vibe_reason": "Why it fits..."}]}'
        )

        base_messages: list[dict[str, Any]] = [
            {"role": "system", "content": sys_prompt},
            {
                "role": "user",
                "content": f'Curate and explain up to {state["limit"]} best recommendations for "{state["query"]}".',
            },
        ]
        models_to_try = (
            "qwen/qwen3.8-27b",
            "openai/gpt-oss-120b",
        )

        for model_name in models_to_try:
            attempt_messages = list(base_messages)
            try:
                reasoning_kw = _groq_reasoning_kwargs(model_name)
                req_max_tok = _groq_max_tokens(model_name, qwen_cap=780, oss_cap=1400)
                if needs_filter_tool:
                    resp = await groq_client.chat.completions.create(
                        model=model_name,
                        messages=attempt_messages,
                        tools=TOOLS_SCHEMA,
                        tool_choice="auto",
                        temperature=0.25,
                        max_tokens=req_max_tok,
                        timeout=5.0,
                        **reasoning_kw,
                    )
                else:
                    resp = await groq_client.chat.completions.create(
                        model=model_name,
                        messages=attempt_messages,
                        temperature=0.25,
                        max_tokens=req_max_tok,
                        timeout=5.0,
                        response_format={"type": "json_object"},
                        **reasoning_kw,
                    )
                msg = resp.choices[0].message

                if needs_filter_tool and getattr(msg, "tool_calls", None):
                    # Append assistant message ONCE before tool results
                    attempt_messages.append(msg.model_dump(exclude_none=True))
                    for tool_call in msg.tool_calls:
                        fn_args = json.loads(tool_call.function.arguments or "{}")
                        tool_res = await execute_tool_call(
                            tool_call.function.name, fn_args, candidate_pool, tmdb_service
                        )
                        if tool_call.function.name == "filter_movies_by_criteria" and tool_res.get("filtered_candidates"):
                            candidate_pool = tool_res["filtered_candidates"]
                        attempt_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": json.dumps(tool_res),
                            }
                        )

                    second_resp = await groq_client.chat.completions.create(
                        model=model_name,
                        messages=attempt_messages,
                        temperature=0.25,
                        max_tokens=req_max_tok,
                        timeout=8.0,
                        response_format={"type": "json_object"},
                        **reasoning_kw,
                    )
                    raw_content = second_resp.choices[0].message.content or "{}"
                else:
                    raw_content = msg.content or "{}"

                parsed = _parse_recommendations_json(raw_content)
                if parsed:
                    by_id = {int(m["id"]): m for m in candidate_pool}
                    ranked: list[dict[str, Any]] = []
                    used_ids: set[int] = set()
                    for rec in parsed:
                        raw_id = rec.get("id")
                        if raw_id is None:
                            continue
                        m_id = int(raw_id)
                        if m_id in by_id and m_id not in used_ids:
                            used_ids.add(m_id)
                            movie_copy = dict(by_id[m_id])
                            reason = str(rec.get("vibe_reason") or "").strip()
                            movie_copy["vibe_reason"] = reason or movie_copy.get("overview", "")
                            ranked.append(movie_copy)

                    # Top up with remaining filtered candidates up to requested limit
                    for m in candidate_pool:
                        if len(ranked) >= state["limit"]:
                            break
                        if int(m["id"]) not in used_ids:
                            m_copy = dict(m)
                            if not m_copy.get("vibe_reason"):
                                m_copy["vibe_reason"] = m_copy.get("overview", "")
                            ranked.append(m_copy)
                    return ranked[: state["limit"]]
            except Exception:
                continue

        fallback_ranked: list[dict[str, Any]] = []
        for m in candidate_pool[: state["limit"]]:
            m_copy = dict(m)
            if not m_copy.get("vibe_reason"):
                m_copy["vibe_reason"] = m_copy.get("overview", "")
            fallback_ranked.append(m_copy)
        return fallback_ranked

    async def reasoning_node(state: AgentState) -> dict[str, Any]:
        steps = list(state.get("pipeline_steps", []))
        target_movie = state.get("target_movie")
        matched_movies = list(state.get("matched_movies") or [])
        is_multi_match = state["mode"] == "title" and target_movie is None and len(matched_movies) > 1

        if state["mode"] == "title" and not target_movie and not matched_movies and not state.get("candidates"):
            return {
                "recommendations": [],
                "pipeline_steps": steps,
                "status_note": state.get("status_note"),
            }

        valid_candidates = await tmdb_service.filter_valid_posters(
            state.get("candidates", [])
        )
        candidate_pool = _dedupe_movies(
            valid_candidates,
            exclude_movie=target_movie,
            exclude_movies=matched_movies if is_multi_match else None,
        )[: max(state["limit"] + 8, 28)]

        pre_ranked = bool(state.get("pre_ranked_candidates"))

        if is_multi_match:
            valid_matched = await tmdb_service.filter_valid_posters(matched_movies)
            related_limit = max(0, state["limit"] - len(valid_matched))
            ranked_related: list[dict[str, Any]] = []
            if related_limit > 0 and candidate_pool:
                if pre_ranked:
                    ranked_related = candidate_pool[:related_limit]
                else:
                    related_state = dict(state)
                    related_state["limit"] = related_limit
                    ranked_related = await _run_groq_reasoning(related_state, candidate_pool)  # type: ignore[arg-type]
                    ranked_related = _dedupe_movies(
                        await tmdb_service.filter_valid_posters(ranked_related),
                        exclude_movies=valid_matched,
                    )
            final_recs = _dedupe_movies(
                valid_matched + ranked_related + candidate_pool
            )[: state["limit"]]
        else:
            if pre_ranked:
                final_recs = candidate_pool[: state["limit"]]
            else:
                final_recs = await _run_groq_reasoning(state, candidate_pool)
                final_recs = _dedupe_movies(
                    await tmdb_service.filter_valid_posters(final_recs),
                    exclude_movie=target_movie,
                )
                if len(final_recs) < state["limit"]:
                    final_recs = _dedupe_movies(
                        final_recs + candidate_pool, exclude_movie=target_movie
                    )
                final_recs = final_recs[: state["limit"]]

        # Ensure every card has display audio tag + fallback vibe_reason
        lang = state["language"]
        for m in final_recs:
            if not m.get("vibe_reason"):
                m["vibe_reason"] = m.get("overview", "")
            if lang != "All Languages" and lang.lower() not in (m.get("audio") or "").lower():
                m["audio"] = f"{m.get('audio', 'Unknown')}, {lang} Dub"

        steps.append(f"Groq Reasoning: Ranked {len(final_recs)} recommendations with vibe explanations")

        to_index = ([target_movie] if target_movie else []) + matched_movies + final_recs
        if to_index:
            asyncio.create_task(
                asyncio.to_thread(vector_store.append_movies_mutex, to_index)
            )

        if not final_recs and state["mode"] == "title" and not target_movie and not matched_movies:
            note = state.get("status_note") or (
                "Live TMDB lookup is temporarily unavailable on this network, "
                "and no matching titles were found in the local catalog."
            )
            return {
                "recommendations": [],
                "pipeline_steps": steps,
                "status_note": note,
            }

        if not final_recs and state["mode"] == "vibe":
            allow_family = bool(_FAMILY_QUERY_PATTERN.search(state.get("query", "")))
            fallback_pool = await tmdb_service.filter_valid_posters(
                vector_store.get_popular_movies(limit=state["limit"] + 16, language=lang)
            )
            if not allow_family:
                fallback_pool = [
                    m for m in fallback_pool
                    if not _NOVELTY_BACKFILL_PATTERN.search(str(m.get("title") or ""))
                ]
            final_recs = fallback_pool[: state["limit"]]
            for m in final_recs:
                if not m.get("vibe_reason"):
                    m["vibe_reason"] = m.get("overview", "")
            note = state.get("status_note") or (
                "Broadened matches from the VibeVisualizer catalog to match your request."
                if final_recs
                else None
            )
            return {
                "recommendations": final_recs,
                "pipeline_steps": steps,
                "status_note": note,
            }

        return {
            "recommendations": final_recs,
            "pipeline_steps": steps,
            "status_note": state.get("status_note"),
        }

    if StateGraph is not None:
        graph = StateGraph(AgentState)
        graph.add_node("router", router_node)
        graph.add_node("parallel_retrieve", parallel_retrieve_node)
        graph.add_node("web_fallback", web_fallback_node)
        graph.add_node("reasoning", reasoning_node)

        graph.set_entry_point("router")
        graph.add_edge("router", "parallel_retrieve")
        graph.add_conditional_edges(
            "parallel_retrieve",
            critic_edge,
            {"web_fallback": "web_fallback", "reasoning": "reasoning"},
        )
        graph.add_edge("web_fallback", "reasoning")
        graph.add_edge("reasoning", END)

        return graph.compile()

    class _NativeDiscoverGraph:
        """Async fallback executing the identical router -> retrieve -> critic -> fallback -> reasoning flow."""

        async def ainvoke(self, initial_state: dict[str, Any]) -> dict[str, Any]:
            state: dict[str, Any] = dict(initial_state)
            state.update(await router_node(state))  # type: ignore[arg-type]
            state.update(await parallel_retrieve_node(state))  # type: ignore[arg-type]
            if critic_edge(state) == "web_fallback":  # type: ignore[arg-type]
                state.update(await web_fallback_node(state))  # type: ignore[arg-type]
            state.update(await reasoning_node(state))  # type: ignore[arg-type]
            return state

    return _NativeDiscoverGraph()


def _parse_recommendations_json(raw_text: str) -> list[dict[str, Any]]:
    """Extract JSON recommendations list even if wrapped in markdown fences."""
    if not raw_text:
        return []
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict) and isinstance(data.get("recommendations"), list):
            return [r for r in data["recommendations"] if isinstance(r, dict)]
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(cleaned[start : end + 1])
            if isinstance(data, dict) and isinstance(data.get("recommendations"), list):
                return [r for r in data["recommendations"] if isinstance(r, dict)]
        except Exception:
            pass
    return []
