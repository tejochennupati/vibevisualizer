import type {
  AuthUser,
  DiscoverRequest,
  DiscoverResponse,
  MovieDetailResponse,
  MovieItem,
  SearchMode,
  UserMemory,
} from "../types/cinema";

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

export async function discoverMovies(
  payload: DiscoverRequest
): Promise<DiscoverResponse> {
  const res = await fetch(`${API_BASE}/api/discover`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function fetchMovieDetail(
  movieId: number,
  language = "All Languages",
  industry = "🌟 All Cinema Regions"
): Promise<MovieDetailResponse> {
  const params = new URLSearchParams({ language, industry });
  const res = await fetch(`${API_BASE}/api/movie/${movieId}?${params.toString()}`);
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
