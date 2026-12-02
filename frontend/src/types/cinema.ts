export type SearchMode = "vibe" | "title";

export interface MovieItem {
  id: number;
  title: string;
  year: string;
  rating: number;
  poster: string;
  overview: string;
  audio: string;
  subtitles: string;
  genres: string;
  orig_lang: string;
  popularity: number;
  vibe_reason?: string;
  match_score?: number | null;
  savedAt?: string | null;
}

export interface DiscoverRequest {
  query: string;
  mode: SearchMode;
  language: string;
  industry: string;
  vibe_preference: string;
  limit?: number;
}

export interface DiscoverResponse {
  mode: SearchMode;
  query: string;
  target_movie: MovieItem | null;
  target_trailer_url: string | null;
  target_embed_url: string | null;
  target_video_id: string | null;
  recommendations: MovieItem[];
  fallback_triggered: boolean;
  best_distance: number;
  pipeline_steps: string[];
  status_note?: string | null;
}

export interface MovieDetailResponse {
  movie: MovieItem;
  trailer_url: string | null;
  youtube_embed_url: string | null;
  video_id: string | null;
  similar_movies: MovieItem[];
}

export interface AuthUser {
  email: string;
  localId: string;
  idToken: string;
  refreshToken?: string;
  expiresIn?: string;
}

export interface HistoryItem {
  query: string;
  mode: SearchMode;
  timestamp: string;
}

export interface UserMemory {
  favorites: MovieItem[];
  history: HistoryItem[];
  vibe_preference: string;
}

export const LANGUAGE_OPTIONS = [
  "All Languages",
  "Telugu",
  "Hindi",
  "Tamil",
  "Malayalam",
  "Kannada",
  "English",
  "Korean",
  "Japanese",
] as const;

export const INDUSTRY_OPTIONS = [
  "🌟 All Cinema Regions",
  "🎬 Hollywood (Western Cinema)",
  "🇮🇳 Indian Cinema (All Regional)",
  "💥 Bollywood (Hindi Cinema)",
  "🔥 South Indian Cinema",
  "🌏 East Asian Cinema",
  "🌐 World Cinema",
] as const;

export const VIBE_PREFERENCE_OPTIONS = [
  "All Vibes",
  "Dark & Moody",
  "Cyberpunk / Synthwave",
  "Action & Thriller",
  "Feel Good / Cozy",
] as const;
