# Architecture Decision Record (ADR) — VibeVisualizer v2.0

## ADR-001: Decoupling Streamlit Monolith into FastAPI + LangGraph + Next.js
- **Status:** Accepted
- **Context:** The original `app.py` (1,273 lines) coupled Streamlit UI rendering, `@st.cache_resource` singletons, raw `requests` HTTP calls, FAISS vector search, and Groq tool-calling in a single script, capping concurrency and causing duplicate index loads into RAM.
- **Decision:** Split the system into:
  - `backend/`: Async **FastAPI** service with lifespan-managed singletons (`VectorStoreManager`, `TMDBService`, `FirebaseService`, `httpx.AsyncClient`) and a compiled **LangGraph** `StateGraph` (`router` → `parallel_retrieve` → `critic_edge` → `web_fallback` → `reasoning`).
  - `frontend/`: Modular **Next.js (App Router) + TypeScript + Tailwind CSS** SPA styled for dark-cinema discovery (`Navbar`, `HeroVibeStage`, `MoodPills`, `TargetHeroBanner`, `MovieCard`, `MovieDetailModal`, `VibeMemoryDrawer`, `AuthGateModal`).

## ADR-002: Thread-Safe FAISS Vector Store & Deduplication Fix
- **Status:** Accepted
- **Context:** Original `append_to_vector_db_mutex()` checked `str(id) in VECTOR_METADATA.values()` (a collection of dicts), causing 242 duplicate vectors out of 406 entries, and reads were unguarded by `INDEX_MUTEX`.
- **Decision:** Guard both `query_local()` reads and `append_movies_mutex()` writes under `threading.Lock()`, track unique IDs in `_known_ids`, deduplicate search results by TMDB `id`, align FAISS `IndexFlatL2` (`sqrt`) with live `np.linalg.norm` Euclidean distances, and persist index/metadata atomically via `.tmp` + `os.replace`.

## ADR-003: Per-User Firebase RTDB Memory Isolation
- **Status:** Accepted
- **Context:** Original `user_vibe_memory.json` stored a single global query list, and favorites lived only in ephemeral `st.session_state`.
- **Decision:** Key favorites, search history, and preferred vibe in Firebase Realtime Database under `/users/{localId}` verified against Firebase Identity Toolkit `accounts:lookup`.

