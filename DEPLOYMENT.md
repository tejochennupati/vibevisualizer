# Production Deployment Guide — VibeVisualizer (Default URLs → Custom Domain)

This guide covers deploying **VibeVisualizer** cleanly in two phases:
1. **Phase 1 (Before Purchasing a Domain):** Publish directly on **Render / Cloud Run** (`*.onrender.com` / `*.run.app`) + **Vercel** (`*.vercel.app`).
2. **Phase 2 (Once Portfolio Domain Is Ready):** Attach your custom domain with zero downtime.

---

## Phase 1: First Publish on Default Hosting URLs (No Custom Domain Needed)

### 1. Deploy Backend (`backend/`) on Render or Cloud Run
1. Push your latest `main` branch to GitHub (`tejochennupati/vibevisualizer`).
2. **Render (`render.yaml` Blueprint):**
   - In Render Dashboard → **New +** → **Blueprint** → select `tejochennupati/vibevisualizer`.
   - Set secret environment variables (`GROQ_API_KEY`, `TMDB_API_KEY`, `GOOGLE_SEARCH_API_KEY`, `GOOGLE_CSE_ID`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`).
   - Temporarily set `ALLOWED_ORIGINS=http://localhost:3000` (we will add your `.vercel.app` URL right after step 2).
   - Verify `https://<your-service>.onrender.com/api/health` returns `{"status": "ok", ...}`.
   *(Optional Cloud Run alternative: `gcloud builds submit --config cloudbuild.yaml`.)*

### 2. Deploy Frontend (`frontend/`) on Vercel (`*.vercel.app`)
1. In Vercel → **Add New Project** → import `tejochennupati/vibevisualizer`.
2. Set **Root Directory** to `frontend`.
3. Add **Environment Variable** *(must be set before build, since `NEXT_PUBLIC_*` is inlined at build time)*:
   ```env
   NEXT_PUBLIC_API_URL=https://<your-service>.onrender.com
   ```
4. Click **Deploy** and note your live Vercel URL (`https://<your-project>.vercel.app`).

### 3. Connect CORS + Firebase Authorized Domains for `*.vercel.app`
1. In Render / Cloud Run → **Environment Variables**, update `ALLOWED_ORIGINS` (keep comma-separated, no trailing slashes):
   ```env
   ALLOWED_ORIGINS=https://<your-project>.vercel.app,http://localhost:3000
   ```
   *(Optional: also set `CORS_ORIGIN_REGEX=^https://<your-project>(-[a-z0-9-]+)?\.vercel\.app$` so Vercel git preview URLs work automatically.)*
2. In **Firebase Console → Authentication → Settings → Authorized domains**, add `<your-project>.vercel.app` (and keep `localhost`).
3. Verify login/signup, **Trending Now**, `"RRR"` / `"KGF"` title search, Vibe search, trailers, and **Vibe Memory** end-to-end on `https://<your-project>.vercel.app`.

---

## Phase 2: Switch to Your Custom Portfolio Domain Later

1. **Vercel Custom Domain:** In **Vercel → Project Settings → Domains**, attach `yourdomain.com` and `www.yourdomain.com` (using DNS `A @ -> 76.76.21.21` and `CNAME www -> cname.vercel-dns.com`).
2. *(Optional)* **Backend Subdomain:** Attach `api.yourdomain.com` in Render / Cloud Run, point CNAME `api` to `<your-service>.onrender.com`, update `NEXT_PUBLIC_API_URL=https://api.yourdomain.com` in Vercel, and **Redeploy** the Vercel frontend so the new build uses `https://api.yourdomain.com`.
3. **Update Backend CORS (`ALLOWED_ORIGINS`):** Add your portfolio domains alongside your `.vercel.app` URL:
   ```env
   ALLOWED_ORIGINS=https://yourdomain.com,https://www.yourdomain.com,https://<your-project>.vercel.app,http://localhost:3000
   ```
4. **Update Firebase Authorized Domains:** In **Firebase Console → Authentication → Settings → Authorized domains**, add `yourdomain.com` and `www.yourdomain.com`.

### Firebase Realtime Database Security Rules (`/users/{localId}/...`)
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

## Concurrency & Caching Summary
- **Shared `httpx.AsyncClient`:** `max_connections=200`, `max_keepalive_connections=50`.
- **In-memory `cachetools.TTLCache`:**
  - `/api/trending`: `5 minutes` (`300s` curated pool cache with per-request rotation)
  - `/api/movie/{id}` & YouTube trailers: `24 hours` (`86400s`)
  - `/api/discover` identical queries: `15 minutes` (`900s`)
- **Configurable Uvicorn Workers:** Defaults to `WEB_CONCURRENCY=1` for 512MB containers (lazy-loading CPU-only embeddings once), scalable via `WEB_CONCURRENCY` on multi-vCPU instances.

