# Production Deployment Guide — VibeVisualizer (1,000–10,000+ Users & Custom Domain)

This guide covers deploying **VibeVisualizer** with a **Vercel** Next.js frontend and a multi-worker **FastAPI + LangGraph** Linux container on **Render**, **Railway**, or **Google Cloud Run** (where `faiss-cpu` and `sentence-transformers` execute natively without Windows DLL restrictions).

---

## 1. Backend Deployment (Render / Railway / Google Cloud Run)

### Option A: Render (`render.yaml` Blueprint)
1. Push the repository to GitHub (`main` branch).
2. In Render Dashboard → **New +** → **Blueprint**, select `tejochennupati/vibevisualizer`.
3. Render reads [render.yaml](render.yaml), builds [backend/Dockerfile](backend/Dockerfile) (`--workers 4`), and monitors `/api/health`.
4. Populate the secret environment variables in Render (`GROQ_API_KEY`, `TMDB_API_KEY`, `GOOGLE_SEARCH_API_KEY`, `GOOGLE_CSE_ID`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`) and set:
   ```env
   ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com,http://localhost:3000
   ```
5. (Recommended) Attach a persistent disk mounted at `/app/data` containing `movie_index.faiss` and `movie_metadata.json`, and set `FAISS_INDEX_PATH=/app/data/movie_index.faiss` and `MOVIE_METADATA_PATH=/app/data/movie_metadata.json`.

### Option B: Google Cloud Run (`cloudbuild.yaml`)
```bash
gcloud builds submit --config cloudbuild.yaml
```
Configure secrets via Cloud Run **Variables & Secrets** (`2Gi` RAM, `2` vCPU, `min-instances=1` to eliminate cold starts, `concurrency=80`, `max-instances=20`).

### Backend Custom Subdomain (`api.yourdomain.com`)
1. In Render / Cloud Run custom domains, add `api.yourdomain.com`.
2. At your DNS provider, add the **CNAME** record provided by Render/Cloud Run:
   - **Type:** `CNAME`
   - **Name:** `api`
   - **Value:** `<your-service>.onrender.com` (or `ghs.googlehosted.com` for Cloud Run)
3. Wait for automatic TLS/SSL provisioning and verify `https://api.yourdomain.com/api/health`.

---

## 2. Frontend Deployment (Vercel + Custom Domain DNS)

1. In Vercel → **Add New Project** → import `tejochennupati/vibevisualizer`.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variable:
   ```env
   NEXT_PUBLIC_API_URL=https://api.yourdomain.com
   ```
4. Deploy and open **Project Settings → Domains** to attach `yourdomain.com` and `www.yourdomain.com`.
5. Configure DNS records at your domain registrar:
   - **Apex domain (`yourdomain.com`):** `A` record `@` → `76.76.21.21`
   - **Subdomain (`www.yourdomain.com`):** `CNAME` record `www` → `cname.vercel-dns.com`
6. Vercel automatically issues Let's Encrypt SSL certificates and redirects `www` ↔ apex.

---

## 3. Firebase Console Checklist (Auth + Realtime Database)

### A. Authorized Domains (Required for Production Login/Signup)
In **Firebase Console → Authentication → Settings → Authorized domains**, add:
- `localhost`
- `yourdomain.com`
- `www.yourdomain.com`
- Your Vercel preview domain (`*.vercel.app`)

### B. Realtime Database Security Rules (`/users/{localId}/...`)
In **Firebase Console → Realtime Database → Rules**, ensure each authenticated user can read and write only their own UID subtree:
```json
{
  "rules": {
    "users": {
      "$uid": {
        ".read": "auth != null && auth.uid == $uid",
        ".write": "auth != null && auth.uid == $uid"
      }
    }
  }
}
```

---

## 4. Concurrency & Caching Summary
- **Shared `httpx.AsyncClient`:** `max_connections=200`, `max_keepalive_connections=50`.
- **In-memory `cachetools.TTLCache`:**
  - `/api/trending`: `1 hour` (`3600s`)
  - `/api/movie/{id}` & YouTube trailers: `24 hours` (`86400s`)
  - `/api/discover` identical queries: `15 minutes` (`900s`)
- **Multi-worker Uvicorn:** `4` worker processes (`--workers 4`) with `asyncio.to_thread` offloading CPU vector inference.

