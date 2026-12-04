import type {
  AuthUser,
  DiscoverRequest,
  DiscoverResponse,
  MovieDetailResponse,
  MovieItem,
  SearchMode,
  UserMemory,
} from "../types/cinema";
import { curateMovieFeed } from "./curate";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .trim()
  .replace(/\/+$/, "");

const TRENDING_CACHE_KEY = "vibevisualizer_trending_cache_v1";

export class BackendConnectionError extends Error {
  constructor(
    message = "Unable to reach the VibeVisualizer API server. Please check that the backend is running."
  ) {
    super(message);
    this.name = "BackendConnectionError";
  }
}

export function isBackendConnectionError(err: unknown): boolean {
  if (err instanceof BackendConnectionError) return true;
  if (!(err instanceof Error)) return false;
  const msg = err.message.toLowerCase();
  return (
    msg.includes("failed to fetch") ||
    msg.includes("networkerror") ||
    msg.includes("load failed") ||
    msg.includes("unable to reach the vibevisualizer api")
  );
}

function getCandidateApiBases(): string[] {
  const bases = [API_BASE];
  if (typeof window !== "undefined") {
    const host = window.location.hostname;
    if (host === "127.0.0.1" && API_BASE.includes("localhost")) {
      bases.push(API_BASE.replace("localhost", "127.0.0.1"));
    } else if (host === "localhost" && API_BASE.includes("127.0.0.1")) {
      bases.push(API_BASE.replace("127.0.0.1", "localhost"));
    }
  }
  return Array.from(new Set(bases));
}

async function fetchApi(
  path: string,
  init: RequestInit = {},
  options?: { timeoutMs?: number; retries?: number; timeoutMessage?: string }
): Promise<Response> {
  const timeoutMs = options?.timeoutMs ?? 12000;
  const retries = options?.retries ?? (init.method && init.method !== "GET" ? 0 : 1);
  const bases = getCandidateApiBases();

  for (let attempt = 0; attempt <= retries; attempt++) {
    for (const base of bases) {
      const controller = new AbortController();
      let timedOut = false;
      const timer = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, timeoutMs);

      const externalSignal = init.signal;
      const onExternalAbort = () => controller.abort();
      if (externalSignal) {
        if (externalSignal.aborted) {
          clearTimeout(timer);
          controller.abort();
        } else {
          externalSignal.addEventListener("abort", onExternalAbort, { once: true });
        }
      }

      try {
        const res = await fetch(`${base}${path}`, {
          ...init,
          signal: controller.signal,
        });
        if (
          (res.status === 502 || res.status === 503 || res.status === 504) &&
          attempt < retries
        ) {
          continue;
        }
        return res;
      } catch (err) {
        if (externalSignal?.aborted) {
          throw err;
        }
        if (timedOut) {
          if (attempt === retries) {
            throw new BackendConnectionError(
              options?.timeoutMessage ||
                "The VibeVisualizer API took too long to respond. Please try again."
            );
          }
          continue;
        }
        // Network / connection refused -> try alternate loopback or retry briefly
      } finally {
        clearTimeout(timer);
        externalSignal?.removeEventListener("abort", onExternalAbort);
      }
    }

    if (attempt < retries) {
      await new Promise((resolve) => setTimeout(resolve, 1200));
    }
  }

  throw new BackendConnectionError();
}

export async function warmUpBackend(): Promise<void> {
  try {
    await fetchApi(
      "/api/health",
      { cache: "no-store" },
      { timeoutMs: 45000, retries: 1 }
    );
  } catch {
    // non-blocking background warmup
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (typeof body?.message === "string") return body.message;
  } catch {
    // ignore JSON parse fallback
  }
  return `Request failed with status ${res.status}`;
}

function authHeaders(user: AuthUser): HeadersInit {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${user.idToken}`,
    "X-Firebase-Uid": user.localId,
  };
}

function readCachedTrending(): MovieItem[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = localStorage.getItem(TRENDING_CACHE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as MovieItem[]) : [];
  } catch {
    return [];
  }
}

function writeCachedTrending(movies: MovieItem[]): void {
  if (typeof window === "undefined" || movies.length === 0) return;
  try {
    localStorage.setItem(TRENDING_CACHE_KEY, JSON.stringify(movies.slice(0, 32)));
  } catch {
    // ignore storage quota failures
  }
}

function nextRefreshSeed(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
}

function rotateMoviesWeighted(movies: MovieItem[]): MovieItem[] {
  if (movies.length <= 2) return movies;
  const spotlight = movies
    .slice(0, 8)
    .map((m, idx) => ({ m, key: idx + (Math.random() - 0.5) * 6 }))
    .sort((a, b) => a.key - b.key)
    .map((entry) => entry.m);
  const rising = [...movies.slice(8, 22)];
  for (let i = rising.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [rising[i], rising[j]] = [rising[j], rising[i]];
  }
  const discovery = [...movies.slice(22)];
  for (let i = discovery.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [discovery[i], discovery[j]] = [discovery[j], discovery[i]];
  }
  return [
    ...spotlight.slice(0, 3),
    ...rising.slice(0, 2),
    ...spotlight.slice(3),
    ...rising.slice(2),
    ...discovery,
  ];
}

export async function fetchLocalCatalogFallback(options?: {
  language?: string;
  query?: string;
  mode?: SearchMode;
  limit?: number;
}): Promise<MovieItem[]> {
  try {
    const params = new URLSearchParams();
    if (options?.language) params.set("language", options.language);
    if (options?.query) params.set("q", options.query);
    if (options?.mode) params.set("mode", options.mode);
    if (options?.limit) params.set("limit", String(options.limit));
    if (!options?.query) params.set("seed", nextRefreshSeed());
    const res = await fetch(`/api/local-trending?${params.toString()}`, {
      cache: "no-store",
    });
    if (!res.ok) return [];
    const data = await res.json();
    return Array.isArray(data) ? (data as MovieItem[]) : [];
  } catch {
    return [];
  }
}

export async function fetchTrendingMovies(
  language = "All Languages",
  seed = nextRefreshSeed()
): Promise<MovieItem[]> {
  const params = new URLSearchParams({ language, seed });
  const res = await fetchApi(
    `/api/trending?${params.toString()}`,
    { cache: "no-store" },
    {
      timeoutMs: 12000,
      retries: 1,
    }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function fetchTrendingFeedWithFallback(
  language = "All Languages",
  limit = 28
): Promise<{ movies: MovieItem[]; isFallback: boolean }> {
  try {
    const raw = await fetchTrendingMovies(language, nextRefreshSeed());
    const curated = curateMovieFeed(raw, {
      limit,
      isUserSearch: false,
      preserveOrder: true,
    }).map((movie) => ({
      ...movie,
      match_score: null,
    }));
    if (curated.length > 0) {
      writeCachedTrending(curated);
      return { movies: curated, isFallback: false };
    }
  } catch (err) {
    if (!isBackendConnectionError(err)) {
      // Non-network errors still fall back cleanly if local/cached trending exists
    }
  }

  const localRaw = await fetchLocalCatalogFallback({ language, limit });
  const localCurated = curateMovieFeed(localRaw, {
    limit,
    isUserSearch: false,
    preserveOrder: true,
  }).map((movie) => ({
    ...movie,
    match_score: null,
  }));
  if (localCurated.length > 0) {
    return { movies: localCurated, isFallback: true };
  }

  const cached = curateMovieFeed(rotateMoviesWeighted(readCachedTrending()), {
    limit,
    isUserSearch: false,
    preserveOrder: true,
  });
  if (cached.length > 0) {
    return { movies: cached, isFallback: true };
  }

  throw new BackendConnectionError();
}

/**
 * Fetch the initial "Trending Now" cinema feed directly from /api/trending,
 * filtering invalid posters/metadata while preserving current trending order.
 */
export async function fetchTrendingFeed(
  language = "All Languages",
  limit = 28
): Promise<MovieItem[]> {
  const { movies } = await fetchTrendingFeedWithFallback(language, limit);
  return movies;
}

export async function discoverMovies(
  payload: DiscoverRequest,
  options?: { signal?: AbortSignal; timeoutMs?: number; user?: AuthUser | null }
): Promise<DiscoverResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.user?.idToken && options?.user?.localId) {
    headers.Authorization = `Bearer ${options.user.idToken}`;
    headers["X-Firebase-Uid"] = options.user.localId;
  }

  const res = await fetchApi(
    "/api/discover",
    {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal: options?.signal,
    },
    {
      timeoutMs: options?.timeoutMs ?? 55000,
      retries: 1,
      timeoutMessage: "Discovery search timed out. Please try again.",
    }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function fetchMovieDetail(
  movieId: number,
  language = "All Languages",
  industry = "🌟 All Cinema Regions",
  user?: AuthUser | null
): Promise<MovieDetailResponse> {
  const params = new URLSearchParams({ language, industry });
  const headers: Record<string, string> = {};
  if (user?.idToken && user?.localId) {
    headers.Authorization = `Bearer ${user.idToken}`;
    headers["X-Firebase-Uid"] = user.localId;
  }
  const res = await fetchApi(`/api/movie/${movieId}?${params.toString()}`, {
    headers,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function loginWithEmail(
  email: string,
  password: string
): Promise<AuthUser> {
  const res = await fetchApi(
    "/api/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function signupWithEmail(
  email: string,
  password: string
): Promise<AuthUser> {
  const res = await fetchApi(
    "/api/auth/signup",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function refreshAuthSession(refreshToken: string): Promise<AuthUser> {
  const res = await fetchApi(
    "/api/auth/refresh",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function fetchUserMemory(user: AuthUser): Promise<UserMemory> {
  const res = await fetchApi("/api/user/memory", {
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function saveUserFavorite(
  user: AuthUser,
  movie: MovieItem
): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/favorites",
    {
      method: "POST",
      headers: authHeaders(user),
      body: JSON.stringify({ movie }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function removeUserFavorite(
  user: AuthUser,
  movieId: number
): Promise<UserMemory> {
  const res = await fetchApi(
    `/api/user/favorites/${movieId}`,
    {
      method: "DELETE",
      headers: authHeaders(user),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function toggleUserFavorite(
  user: AuthUser,
  movie: MovieItem
): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/favorites/toggle",
    {
      method: "POST",
      headers: authHeaders(user),
      body: JSON.stringify({ movie }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function clearUserFavorites(user: AuthUser): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/favorites",
    {
      method: "DELETE",
      headers: authHeaders(user),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function addUserHistory(
  user: AuthUser,
  query: string,
  mode: SearchMode = "vibe"
): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/history",
    {
      method: "POST",
      headers: authHeaders(user),
      body: JSON.stringify({ query, mode }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function deleteUserHistoryItem(
  user: AuthUser,
  index: number
): Promise<UserMemory> {
  const res = await fetchApi(
    `/api/user/history/${index}`,
    {
      method: "DELETE",
      headers: authHeaders(user),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function clearUserHistory(user: AuthUser): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/history",
    {
      method: "DELETE",
      headers: authHeaders(user),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function updateUserPreference(
  user: AuthUser,
  vibe_preference: string
): Promise<UserMemory> {
  const res = await fetchApi(
    "/api/user/preference",
    {
      method: "PUT",
      headers: authHeaders(user),
      body: JSON.stringify({ vibe_preference }),
    },
    { retries: 0 }
  );
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}
