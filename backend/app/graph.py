"""LangGraph orchestration for VibeVisualizer discovery, critic fallback, and Groq reasoning."""

import asyncio
import json
from typing import Any, Literal, Optional, TypedDict

import httpx
from groq import AsyncGroq
from langgraph.graph import END, StateGraph

from .config import Settings
from .retrieval import VectorStoreManager
from .tmdb_service import TMDBService
from .tools import (
    TOOLS_SCHEMA,
    execute_tool_call,
    filter_candidates_by_filters,
    google_cse_search,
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
    target_trailer_url: Optional[str]
    target_embed_url: Optional[str]
    target_video_id: Optional[str]
    candidates: list[dict[str, Any]]
    best_distance: float
    fallback_triggered: bool
    retry_count: int
    recommendations: list[dict[str, Any]]
    pipeline_steps: list[str]


def _dedupe_movies(
    items: list[dict[str, Any]],
    exclude_movie: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Deduplicate movie dicts by TMDB ID and normalized title."""
    seen_ids: set[int] = set()
    seen_titles: set[str] = set()
    if exclude_movie and exclude_movie.get("id"):
        seen_ids.add(int(exclude_movie["id"]))
        seen_titles.add(str(exclude_movie.get("title", "")).strip().lower())

    unique: list[dict[str, Any]] = []
    for item in items:
        if not item or not isinstance(item, dict) or not item.get("id"):
            continue
        m_id = int(item["id"])
        norm_title = str(item.get("title", "")).strip().lower()
        if m_id not in seen_ids and norm_title not in seen_titles:
            seen_ids.add(m_id)
            seen_titles.add(norm_title)
            unique.append(item)
    return unique


def build_discover_graph(
    settings: Settings,
    http_client: httpx.AsyncClient,
    tmdb_service: TMDBService,
    vector_store: VectorStoreManager,
    groq_client: Optional[AsyncGroq],
):
    """Compile the LangGraph StateGraph for dual-mode vibe/movie discovery."""

    async def router_node(state: AgentState) -> dict[str, Any]:
        query = state["query"].strip()
        mode = state["mode"]
        language = state["language"]
        vibe_pref = state["vibe_preference"]
        steps = list(state.get("pipeline_steps", []))

        target_movie = state.get("target_movie")
        target_trailer = state.get("target_trailer_url")
        target_embed = state.get("target_embed_url")
        target_vid = state.get("target_video_id")

        if mode == "title":
            steps.append(f"Router: Locating target film '{query}' via TMDb")
            target_movie = await tmdb_service.fetch_single_movie(query, language)
            if not target_movie:
                target_movie = vector_store.find_movie_by_title(query)
            if target_movie:
                trailer_info = await tmdb_service.fetch_trailer_info(
                    int(target_movie["id"]),
                    title=target_movie.get("title", ""),
                    year=target_movie.get("year", ""),
                )
                target_trailer = trailer_info.get("trailer_url")
                target_embed = trailer_info.get("youtube_embed_url")
                target_vid = trailer_info.get("video_id")
                effective_prompt = (
                    f"{target_movie['title']} {target_movie['genres']} "
                    f"{target_movie.get('overview', '')[:140]}"
                ).strip()
            else:
                effective_prompt = f"{query} epic cinema"
        else:
            pref_suffix = f" ({vibe_pref} tone)" if vibe_pref and vibe_pref != "All Vibes" else ""
            effective_prompt = state.get("effective_prompt") or f"{query}{pref_suffix}"
            if pref_suffix and pref_suffix not in effective_prompt:
                effective_prompt = f"{effective_prompt}{pref_suffix}"
            steps.append(f"Router: Encoding natural-language vibe prompt{pref_suffix}")

        return {
            "effective_prompt": effective_prompt,
            "target_movie": target_movie,
            "target_trailer_url": target_trailer,
            "target_embed_url": target_embed,
            "target_video_id": target_vid,
            "pipeline_steps": steps,
        }

    async def parallel_retrieve_node(state: AgentState) -> dict[str, Any]:
        effective_prompt = state["effective_prompt"]
        target_movie = state.get("target_movie")
        language = state["language"]
        industry = state["industry"]
        steps = list(state.get("pipeline_steps", []))

        tasks: list[Any] = [
            asyncio.to_thread(vector_store.query_local, effective_prompt, 24),
            tmdb_service.fetch_now_playing(vector_store.known_ids, language),
        ]
        if target_movie and target_movie.get("id"):
            tasks.append(tmdb_service.fetch_direct_recommendations(int(target_movie["id"]), language))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        local_scored = results[0] if isinstance(results[0], list) else []
        live_raw = results[1] if isinstance(results[1], list) else []
        tmdb_recs = results[2] if len(results) > 2 and isinstance(results[2], list) else []

        live_scored = (
            await asyncio.to_thread(vector_store.score_live_movies, effective_prompt, live_raw)
            if live_raw
            else []
        )

        best_distance = 999.0
        merged_movies: list[dict[str, Any]] = []
        if tmdb_recs:
            merged_movies.extend(tmdb_recs)

        for entry in local_scored + live_scored:
            dist = float(entry.get("distance", 999.0))
            if dist < best_distance:
                best_distance = dist
            merged_movies.append(entry["movie"])

        deduped = _dedupe_movies(merged_movies, exclude_movie=target_movie)
        filtered = filter_candidates_by_filters(deduped, language, industry)

        steps.append(
            f"FAISS + Live Stream: {len(deduped)} candidates retrieved "
            f"(min L2 distance {best_distance:.2f}; {len(filtered)} match region/language filter)"
        )

        # Prefer filter-matched candidates if enough exist, else keep filtered on top
        active_candidates = filtered if len(filtered) >= 4 else _dedupe_movies(filtered + deduped, exclude_movie=target_movie)

        return {
            "candidates": active_candidates,
            "best_distance": best_distance,
            "pipeline_steps": steps,
        }

    def critic_edge(state: AgentState) -> Literal["web_fallback", "reasoning"]:
        """Evaluator node checking L2 distance confidence and filter coverage."""
        best_dist = state.get("best_distance", 999.0)
        candidates = state.get("candidates", [])
        retry_count = state.get("retry_count", 0)
        filtered = filter_candidates_by_filters(candidates, state["language"], state["industry"])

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
            f'Return output strictly in JSON. Provide 12 real, well-known movies matching vibe: "{prompt}".\n'
            f"Language: {language} | Industry: {industry} | {industry_instruction}\n"
            f'Format: {{"movies": ["Title 1", "Title 2"]}}'
        )
        for model_name in ("openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.1-8b-instant"):
            try:
                resp = await groq_client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "system", "content": sys_p}],
                    temperature=0.3,
                    max_tokens=800,
                    response_format={"type": "json_object"},
                )
                titles = safe_parse_groq_json(resp.choices[0].message.content or "")
                if titles:
                    return titles
            except Exception:
                continue
        return []

    async def web_fallback_node(state: AgentState) -> dict[str, Any]:
        """Google CSE + Groq title extraction + concurrent TMDb hydration cascade."""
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
        combined_titles = list(dict.fromkeys(cse_titles + groq_titles))[:16]

        hydrated: list[dict[str, Any]] = []
        if combined_titles:
            fetched = await asyncio.gather(
                *(tmdb_service.fetch_single_movie(t, language) for t in combined_titles),
                return_exceptions=True,
            )
            hydrated = [m for m in fetched if isinstance(m, dict)]

        merged = _dedupe_movies(hydrated + state.get("candidates", []), exclude_movie=target_movie)
        if not merged:
            trending = await tmdb_service.fetch_trending(language)
            merged = _dedupe_movies(trending, exclude_movie=target_movie)

        filtered = filter_candidates_by_filters(merged, language, industry)
        final_pool = filtered if len(filtered) >= 4 else _dedupe_movies(filtered + merged, exclude_movie=target_movie)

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

        context_str = "\n".join(
            f"- ID: {m['id']} | Title: {m['title']} ({m.get('year', 'N/A')}) | "
            f"Lang: {m.get('orig_lang', '?')} | Rating: {m.get('rating', 'N/A')} | "
            f"Genres: {m.get('genres', '')} | Overview: {m.get('overview', '')[:140]}"
            for m in candidate_pool
        )
        sys_prompt = (
            "You are VibeVisualizer, an expert film curator AI.\n"
            f'User Query / Vibe: "{state["query"]}"\n'
            f'Mode: {state["mode"]} | Preferred Tone: {state["vibe_preference"]} | '
            f'Language: {state["language"]} | Region: {state["industry"]}\n\n'
            f"CANDIDATE MOVIES:\n{context_str}\n\n"
            "TASK:\n"
            "1. If the user explicitly asks for rating/year constraints (e.g., rating > 7.5, after 2015), call `filter_movies_by_criteria`.\n"
            f"2. Rank and select up to {state['limit']} best-matching movies from the candidates.\n"
            '3. Write a sharp, evocative 1-2 sentence "vibe_reason" explaining why each movie fits the requested mood/aesthetic.\n\n'
            "Return strictly valid JSON:\n"
            '{"recommendations": [{"id": 12345, "title": "Movie Title", "vibe_reason": "Why it fits..."}]}'
        )

        messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
        models_to_try = (
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        )

        for model_name in models_to_try:
            try:
                resp = await groq_client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    tools=TOOLS_SCHEMA,
                    tool_choice="auto",
                    temperature=0.25,
                    max_tokens=1200,
                )
                msg = resp.choices[0].message

                if getattr(msg, "tool_calls", None):
                    # Append assistant message ONCE before tool results
                    messages.append(msg.model_dump(exclude_none=True))
                    for tool_call in msg.tool_calls:
                        fn_args = json.loads(tool_call.function.arguments or "{}")
                        tool_res = await execute_tool_call(
                            tool_call.function.name, fn_args, candidate_pool, tmdb_service
                        )
                        if tool_call.function.name == "filter_movies_by_criteria" and tool_res.get("filtered_candidates"):
                            candidate_pool = tool_res["filtered_candidates"]
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": json.dumps(tool_res),
                            }
                        )

                    second_resp = await groq_client.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        temperature=0.25,
                        max_tokens=1200,
                        response_format={"type": "json_object"},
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

        return candidate_pool[: state["limit"]]

    async def reasoning_node(state: AgentState) -> dict[str, Any]:
        steps = list(state.get("pipeline_steps", []))
        target_movie = state.get("target_movie")
        candidate_pool = _dedupe_movies(
            state.get("candidates", []), exclude_movie=target_movie
        )[: max(state["limit"], 14)]

        final_recs = await _run_groq_reasoning(state, candidate_pool)
        final_recs = _dedupe_movies(final_recs, exclude_movie=target_movie)[: state["limit"]]

        # Ensure every card has display audio tag + fallback vibe_reason
        lang = state["language"]
        for m in final_recs:
            if not m.get("vibe_reason"):
                m["vibe_reason"] = m.get("overview", "")
            if lang != "All Languages" and lang.lower() not in (m.get("audio") or "").lower():
                m["audio"] = f"{m.get('audio', 'Unknown')}, {lang} Dub"

        steps.append(f"Groq Reasoning: Ranked {len(final_recs)} recommendations with vibe explanations")

        if final_recs:
            asyncio.create_task(
                asyncio.to_thread(vector_store.append_movies_mutex, final_recs)
            )

        return {
            "recommendations": final_recs,
            "pipeline_steps": steps,
        }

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
