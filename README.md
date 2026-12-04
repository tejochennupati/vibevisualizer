# 🎬 VibeVisualizer — Full-Stack AI Cinema Discovery Platform

**VibeVisualizer v2.1** pairs a high-concurrency **FastAPI + LangGraph** backend with a **Next.js (App Router) + Tailwind CSS** dark-cinema frontend for mood-based and specific-movie cinema discovery.

---

## ✨ Architecture Overview

- **Frontend (`frontend/`):** Next.js 16 + React 19 + Tailwind CSS v4 with modular components:
  - `Navbar` (top-left user profile auth gate, Favorites/History counters, Vibe Memory trigger)
  - `HeroVibeStage` (pill search bar with `AnimatedBorder`, dual **Vibe / Mood** vs. **Specific Movie Name** switcher, Language & Region filters)
  - `MoodPills` (one-click mood presets) & dynamically rotated **Trending Now** landing grid (daily/weekly/`now_playing` recent releases with weighted Reels-style rotation and silent `/api/local-trending` fallback, up to 20 verified-poster cards in a 5×4 grid)
  - `TargetHeroBanner` (single-title match showcase + embedded YouTube trailer)
  - `MovieCard` / `MovieCard3D` & `MovieDetailModal` (TMDb/public metadata, Groq `vibe_reason`, YouTube trailers, deduplicated *More Movies Like This*, strict poster curation in `frontend/src/lib/curate.ts`)
  - `VibeMemoryDrawer` (per-user Favorites, Search History, and Global Preferred Vibe synced to Firebase RTDB)
  - `AuthGateModal` & `/auth` route (Firebase Identity Toolkit v1 login/signup + automatic refresh-token session recovery)
- **Backend (`backend/`):** FastAPI + LangGraph `StateGraph` (with native async graph & NumPy/lexical fallbacks when compiled extensions are unavailable):
  - `router` → `parallel_retrieve` (thread-safe FAISS / in-memory NumPy `all-MiniLM-L6-v2` retrieval + TMDb `/now_playing`, `/recommendations`, `/similar` + public IMDb/Wikipedia/Groq title bridge) → `critic_edge` (checks `DISTANCE_THRESHOLD = 0.35` and filter coverage) → `web_fallback` (Google CSE + Groq title extraction + TMDb/local hydration) → `reasoning` (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b` via Groq with tool calling & mutex-protected FAISS persistence).
  - **Security & Reliability Controls:** Sliding-window per-IP/UID rate limiters on `/api/discover`, `/api/movie/{movie_id}`, and auth endpoints (`POST /api/auth/login`, `/api/auth/signup`, `/api/auth/refresh`), `http://`/`https://` validation on poster and external trailer URLs, sanitized Firebase error responses, and locked local JSON fallback storage.

---

## 🚀 Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the repository root and populate your API keys (`GROQ_API_KEY`, `TMDB_API_KEY`, `GOOGLE_SEARCH_API_KEY`, `GOOGLE_CSE_ID`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`). Never commit `.env`, `.streamlit/secrets.toml`, or `frontend/.env.local`.

### 2. One-Command Local Startup (Windows PowerShell)
```powershell
.\start-dev.ps1
```
Starts the FastAPI backend (`http://127.0.0.1:8000`) and Next.js frontend (`http://localhost:3000`) together cleanly.

### 3. Manual Backend & Frontend Startup
```powershell
uv venv backend\.venv --python 3.12
uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
uv run --python backend\.venv\Scripts\python.exe uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

```powershell
cd frontend
npm install
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000"
npm run dev
```
Open `http://localhost:3000`.

---

## 🐳 Docker Compose (Recommended for Linux Containers)
```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API & Docs: `http://localhost:8000/docs`

---

## ☁️ Production Deployment Checklist
- **Backend (Render / Google Cloud Run):**
  - Build from `backend/Dockerfile` (`uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}`).
  - Configure all secret environment variables (`GROQ_API_KEY`, `TMDB_API_KEY`, `GOOGLE_SEARCH_API_KEY`, `GOOGLE_CSE_ID`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`) directly in your hosting dashboard.
  - Mount persistent storage or bundle `movie_index.faiss` & `movie_metadata.json`, and set `FAISS_INDEX_PATH` / `MOVIE_METADATA_PATH` + `ALLOWED_ORIGINS` (or `CORS_ORIGINS`) to your deployed frontend domain.
- **Frontend (Vercel):**
  - Set Root Directory to `frontend`.
  - Set Environment Variable `NEXT_PUBLIC_API_URL` (plus any public `NEXT_PUBLIC_FIREBASE_*` keys if used) to your deployed FastAPI URL.
- **Firebase Console:**
  - Add your production domain(s) (e.g., Vercel URL / custom domain) under **Authentication → Settings → Authorized domains**.
