"use client";

import {
  ArrowLeft,
  ExternalLink,
  Heart,
  Loader2,
  Play,
  Star,
  X,
} from "lucide-react";
import {
  getYouTubeEmbedUrl,
  getYouTubeSearchFallbackUrl,
  getYouTubeWatchUrl,
} from "../lib/youtube";
import type { MovieDetailResponse, MovieItem } from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface MovieDetailModalProps {
  historyStack: MovieItem[];
  isLoading: boolean;
  detail: MovieDetailResponse | null;
  savedIds: Set<number>;
  onBack: () => void;
  onClose: () => void;
  onPushMovie: (movie: MovieItem) => void;
  onToggleSave: (movie: MovieItem) => void;
}

export function MovieDetailModal({
  historyStack,
  isLoading,
  detail,
  savedIds,
  onBack,
  onClose,
  onPushMovie,
  onToggleSave,
}: MovieDetailModalProps) {
  if (historyStack.length === 0) return null;

  const currentStackMovie = historyStack[historyStack.length - 1];
  const previousMovie =
    historyStack.length > 1 ? historyStack[historyStack.length - 2] : null;
  const activeMovie = detail?.movie || currentStackMovie;

  const embedUrl = getYouTubeEmbedUrl(
    detail?.trailer_url,
    detail?.youtube_embed_url,
    detail?.video_id,
    true
  );
  const directWatchUrl = getYouTubeWatchUrl(detail?.trailer_url, detail?.video_id);
  const fallbackWatchUrl =
    directWatchUrl ||
    getYouTubeSearchFallbackUrl(activeMovie.title, activeMovie.year);
  const similarMovies = detail?.similar_movies || [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3 backdrop-blur-md sm:p-6"
      role="dialog"
      aria-modal="true"
    >
      <div className="relative max-h-[92vh] w-full max-w-5xl overflow-y-auto rounded-3xl border border-white/10 bg-[#131520] p-5 shadow-2xl sm:p-8">
        {/* Top Modal Header: Multi-Level History Back Arrow + Close to Results */}
        <div className="sticky top-0 z-20 mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-[#0d0f18]/90 px-4 py-2.5 backdrop-blur-md">
          <div className="flex items-center gap-2.5">
            {previousMovie ? (
              <button
                type="button"
                onClick={onBack}
                className="inline-flex items-center gap-2 rounded-xl border border-indigo-400/35 bg-[#6366f1]/20 px-3.5 py-1.5 text-xs font-semibold text-indigo-100 transition hover:border-[#6366f1] hover:bg-[#6366f1]/35"
              >
                <ArrowLeft className="h-4 w-4" />
                Back to &ldquo;{previousMovie.title}&rdquo;
              </button>
            ) : (
              <span className="rounded-lg bg-white/5 px-2.5 py-1 text-xs font-semibold text-slate-300">
                🎬 Movie Details
              </span>
            )}
            {historyStack.length > 1 && (
              <span className="hidden text-[11px] text-slate-400 sm:inline">
                Depth: {historyStack.length}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close to Results"
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-black/50 px-3 py-1.5 text-xs font-semibold text-slate-300 transition hover:border-[#6366f1] hover:text-white"
          >
            <X className="h-4 w-4" />
            Close to Results
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-[240px_1fr]">
          <PosterImage
            src={activeMovie.poster}
            alt={activeMovie.title}
            year={activeMovie.year}
            loading="eager"
            className="h-84 w-full rounded-2xl border border-white/10 object-cover shadow-xl"
          />

          <div className="flex flex-col gap-3.5">
            <div>
              <h2 className="text-2xl font-extrabold text-white sm:text-3xl">
                {activeMovie.title}{" "}
                <span className="font-medium text-slate-400">
                  ({activeMovie.year})
                </span>
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 rounded-lg bg-black/50 px-2.5 py-1 font-bold text-amber-400">
                <Star className="h-3.5 w-3.5 fill-amber-400" />
                {activeMovie.rating.toFixed(1)} / 10
              </span>
              <span className="rounded-lg bg-[#6366f1]/20 px-2.5 py-1 font-semibold text-indigo-200">
                {activeMovie.genres}
              </span>
              <span className="rounded-lg bg-white/5 px-2.5 py-1 text-slate-300">
                🗣️ {activeMovie.audio}
              </span>
              <span className="rounded-lg bg-white/5 px-2.5 py-1 text-slate-300">
                💬 {activeMovie.subtitles}
              </span>
            </div>

            <p className="text-sm leading-relaxed text-slate-300">
              {activeMovie.overview}
            </p>

            <div>
              <button
                type="button"
                onClick={() => onToggleSave(activeMovie)}
                className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2 text-xs font-semibold transition ${
                  savedIds.has(activeMovie.id)
                    ? "border-rose-500/50 bg-rose-500/15 text-rose-200"
                    : "border-white/10 bg-white/5 text-white hover:border-[#6366f1]"
                }`}
              >
                <Heart
                  className={`h-4 w-4 ${
                    savedIds.has(activeMovie.id)
                      ? "fill-rose-500 text-rose-500"
                      : ""
                  }`}
                />
                {savedIds.has(activeMovie.id)
                  ? "Saved in Favorites"
                  : "Save to Favorites"}
              </button>
            </div>

            {/* Direct Embedded YouTube Trailer */}
            <div className="mt-2">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                  🍿 Official Trailer
                </h3>
                {directWatchUrl && (
                  <a
                    href={directWatchUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-semibold text-indigo-300 transition hover:border-[#6366f1] hover:text-white"
                  >
                    <Play className="h-3 w-3" />
                    Watch on YouTube
                    <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              {isLoading && !detail ? (
                <div className="flex h-48 items-center justify-center rounded-xl border border-white/10 bg-black/40 text-xs text-slate-400">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-indigo-400" />
                  Loading official trailer &amp; similar films...
                </div>
              ) : embedUrl ? (
                <div className="aspect-video w-full overflow-hidden rounded-xl border border-white/10 bg-black shadow-lg">
                  <iframe
                    src={embedUrl}
                    title={`${activeMovie.title} Official Trailer`}
                    allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                    allowFullScreen
                    className="h-full w-full"
                  />
                </div>
              ) : (
                <a
                  href={fallbackWatchUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-xs font-semibold text-indigo-300 transition hover:border-[#6366f1] hover:text-white"
                >
                  <Play className="h-3.5 w-3.5" />
                  Watch on YouTube
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
          </div>
        </div>

        {/* More Movies Like This (Strictly Deduplicated & Pushable to Stack) */}
        <div className="mt-8 border-t border-white/10 pt-6">
          <h3 className="mb-4 text-lg font-bold text-white">
            🔥 More Movies Like &lsquo;{activeMovie.title}&rsquo;
          </h3>

          {isLoading && similarMovies.length === 0 ? (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {[0, 1, 2, 3].map((idx) => (
                <div
                  key={idx}
                  className="h-60 animate-pulse rounded-xl border border-white/10 bg-white/5"
                />
              ))}
            </div>
          ) : similarMovies.length > 0 ? (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {similarMovies.map((sim) => (
                <div
                  key={sim.id}
                  className="flex flex-col overflow-hidden rounded-xl border border-white/10 bg-[#0d0f18] transition hover:border-[#6366f1]/60"
                >
                  <PosterImage
                    src={sim.poster}
                    alt={sim.title}
                    year={sim.year}
                    className="h-44 w-full object-cover"
                  />
                  <div className="flex flex-1 flex-col p-3">
                    <div className="mb-1 line-clamp-1 text-xs font-bold text-white">
                      {sim.title} ({sim.year})
                    </div>
                    <div className="mb-2 text-[11px] text-amber-400">
                      ⭐ {sim.rating.toFixed(1)} / 10
                    </div>
                    <p className="mb-3 line-clamp-3 flex-1 text-[11px] leading-snug text-slate-400">
                      {sim.vibe_reason || sim.overview}
                    </p>
                    <button
                      type="button"
                      onClick={() => onPushMovie(sim)}
                      className="w-full rounded-lg border border-white/10 bg-[#171a29] py-1.5 text-[11px] font-semibold text-indigo-200 transition hover:border-[#6366f1] hover:bg-[#6366f1]/25"
                    >
                      Watch Details ▶
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400">
              No additional similar titles found for the active filters.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
