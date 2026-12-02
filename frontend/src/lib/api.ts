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

export async function fetchTrendingMovies(
  language = "All Languages"
): Promise<MovieItem[]> {
  const params = new URLSearchParams({ language });
  const res = await fetch(`${API_BASE}/api/trending?${params.toString()}`);
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

/**
 * Fetch the initial "Trending Now" cinema feed directly from /api/trending,
 * filtering invalid posters/metadata while preserving current trending order.
 */
export async function fetchTrendingFeed(
  language = "All Languages",
  limit = 28
): Promise<MovieItem[]> {
  const raw = await fetchTrendingMovies(language);
  return curateMovieFeed(raw, {
    limit,
    isUserSearch: false,
    preserveOrder: true,
  }).map((movie) => ({
    ...movie,
    match_score: null,
  }));
}

export async function discoverMovies(
  payload: DiscoverRequest,
  options?: { signal?: AbortSignal; timeoutMs?: number; user?: AuthUser | null }
): Promise<DiscoverResponse> {
  const controller = new AbortController();
  const timeoutMs = options?.timeoutMs ?? 25000;
  let timedOut = false;

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (options?.signal) {
    if (options.signal.aborted) {
      clearTimeout(timer);
      controller.abort();
    } else {
      options.signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.user?.idToken && options?.user?.localId) {
    headers.Authorization = `Bearer ${options.user.idToken}`;
    headers["X-Firebase-Uid"] = options.user.localId;
  }

  try {
    const res = await fetch(`${API_BASE}/api/discover`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(await parseError(res));
    return res.json();
  } catch (err) {
    if (timedOut) {
      throw new Error("Discovery search timed out. Please try again.");
    }
    throw err;
  } finally {
    clearTimeout(timer);
    options?.signal?.removeEventListener("abort", onExternalAbort);
  }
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
  const res = await fetch(`${API_BASE}/api/movie/${movieId}?${params.toString()}`, {
    headers,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function loginWithEmail(
  email: string,
  password: string
): Promise<AuthUser> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function signupWithEmail(
  email: string,
  password: string
): Promise<AuthUser> {
  const res = await fetch(`${API_BASE}/api/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function refreshAuthSession(refreshToken: string): Promise<AuthUser> {
  const res = await fetch(`${API_BASE}/api/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function fetchUserMemory(user: AuthUser): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/memory`, {
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function saveUserFavorite(
  user: AuthUser,
  movie: MovieItem
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/favorites`, {
    method: "POST",
    headers: authHeaders(user),
    body: JSON.stringify({ movie }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function removeUserFavorite(
  user: AuthUser,
  movieId: number
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/favorites/${movieId}`, {
    method: "DELETE",
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function toggleUserFavorite(
  user: AuthUser,
  movie: MovieItem
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/favorites/toggle`, {
    method: "POST",
    headers: authHeaders(user),
    body: JSON.stringify({ movie }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function clearUserFavorites(user: AuthUser): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/favorites`, {
    method: "DELETE",
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function addUserHistory(
  user: AuthUser,
  query: string,
  mode: SearchMode = "vibe"
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/history`, {
    method: "POST",
    headers: authHeaders(user),
    body: JSON.stringify({ query, mode }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function deleteUserHistoryItem(
  user: AuthUser,
  index: number
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/history/${index}`, {
    method: "DELETE",
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function clearUserHistory(user: AuthUser): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/history`, {
    method: "DELETE",
    headers: authHeaders(user),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function updateUserPreference(
  user: AuthUser,
  vibe_preference: string
): Promise<UserMemory> {
  const res = await fetch(`${API_BASE}/api/user/preference`, {
    method: "PUT",
    headers: authHeaders(user),
    body: JSON.stringify({ vibe_preference }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}
