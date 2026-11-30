# 🎬 VibeVisualizer — Full-Stack AI Cinema Discovery Platform

**VibeVisualizer v2.0** decouples the original Streamlit monolith into a production-grade **FastAPI + LangGraph** backend paired with a modular **Next.js (App Router) + Tailwind CSS** dark-cinema frontend.

---

## ✨ Architecture Overview

- **Frontend (`frontend/`):** Next.js 16 + React 19 + Tailwind CSS v4 with modular components:
  - `Navbar` (top-left user profile auth gate, Favorites/History counters, Vibe Memory trigger)
  - `HeroVibeStage` (modular `#hero-3d-canvas-slot`, dual Vibe vs. Specific Movie Name switcher, Language & Region filters, live LangGraph trace pills)
  - `MoodPills` (one-click mood presets)
  - `TargetHeroBanner` (target film showcase + embedded YouTube trailer)
  - `MovieCard` & `MovieDetailModal` (TMDb metadata, Groq `vibe_reason`, trailers, deduplicated *More Movies Like This*)
  - `VibeMemoryDrawer` (per-user Favorites, Search History, and Global Preferred Vibe synced to Firebase RTDB)
  - `AuthGateModal` (Firebase Identity Toolkit v1 login/signup)
- **Backend (`backend/`):** FastAPI + LangGraph `StateGraph`:
  - `router` → `parallel_retrieve` (thread-safe FAISS `all-MiniLM-L6-v2` + batch-encoded TMDb `/now_playing` + TMDb direct recs) → `critic_edge` (checks `DISTANCE_THRESHOLD = 0.35` and filter coverage) → `web_fallback` (Google CSE + Groq title extraction + TMDb hydration) → `reasoning` (Groq `llama-3.3-70b-versatile` / `llama-3.1-8b-instant` with tool calling & background mutex FAISS persistence).

---

## 🚀 Running Locally

### 1. Environment Configuration
Copy `.env.example` to `.env` in the repository root and populate your API keys (`GROQ_API_KEY`, `TMDB_API_KEY`, `GOOGLE_SEARCH_API_KEY`, `GOOGLE_CSE_ID`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`).

### 2. Backend (FastAPI + LangGraph)
```powershell
uv venv backend\.venv --python 3.12
uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

### 3. Frontend (Next.js)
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

## ☁️ Production Deployment Guide
- **Backend (Render / Google Cloud Run):**
  - Build from `backend/Dockerfile` (`uvicorn app.main:app --host 0.0.0.0 --port 8000`).
  - Mount persistent storage or bundle `movie_index.faiss` & `movie_metadata.json` and set `FAISS_INDEX_PATH` / `MOVIE_METADATA_PATH` + `CORS_ORIGINS` to your Vercel domain.
- **Frontend (Vercel):**
  - Set Root Directory to `frontend`.
  - Set Environment Variable `NEXT_PUBLIC_API_URL` to your deployed FastAPI URL.
