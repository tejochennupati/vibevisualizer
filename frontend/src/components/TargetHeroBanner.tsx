"use client";

import { ExternalLink, Heart, Play, Star } from "lucide-react";
import {
  getYouTubeEmbedUrl,
  getYouTubeSearchFallbackUrl,
  getYouTubeWatchUrl,
} from "../lib/youtube";
import type { MovieItem } from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface TargetHeroBannerProps {
  movie: MovieItem;
  trailerUrl: string | null;
  embedUrl?: string | null;
  videoId?: string | null;
  isSaved: boolean;
  onToggleSave: (movie: MovieItem) => void;
}

export function TargetHeroBanner({
  movie,
  trailerUrl,
  embedUrl: explicitEmbedUrl,
  videoId,
  isSaved,
  onToggleSave,
}: TargetHeroBannerProps) {
  const embedUrl = getYouTubeEmbedUrl(trailerUrl, explicitEmbedUrl, videoId, false);
  const watchUrl =
    getYouTubeWatchUrl(trailerUrl, videoId) ||
    getYouTubeSearchFallbackUrl(movie.title, movie.year);

  return (
    <section className="mb-8 rounded-2xl border border-indigo-400/25 bg-[#131520]/90 p-5 shadow-2xl sm:p-7">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="rounded-lg bg-indigo-500/20 px-2.5 py-1 text-xs font-bold text-indigo-300">
            🎯 Target Film Match
          </span>
          <h2 className="text-xl font-extrabold text-white sm:text-2xl">
            {movie.title} ({movie.year})
          </h2>
        </div>
        <button
          type="button"
          onClick={() => onToggleSave(movie)}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
            isSaved
              ? "border-rose-500/50 bg-rose-500/15 text-rose-200"
              : "border-white/10 bg-white/5 text-slate-200 hover:border-[#6366f1]"
          }`}
        >
          <Heart className={`h-4 w-4 ${isSaved ? "fill-rose-500 text-rose-500" : ""}`} />
          {isSaved ? "Saved" : "Save"}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-[220px_1fr]">
        <PosterImage
          src={movie.poster}
          alt={movie.title}
          year={movie.year}
          loading="eager"
          className="h-80 w-full rounded-xl border border-white/10 object-cover shadow-lg"
        />

        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1 rounded-lg bg-black/50 px-2.5 py-1 font-bold text-amber-400">
              <Star className="h-3.5 w-3.5 fill-amber-400" />
              {movie.rating.toFixed(1)} / 10
            </span>
            <span className="rounded-lg bg-indigo-500/15 px-2.5 py-1 font-semibold text-indigo-200">
              {movie.genres}
            </span>
            <span className="rounded-lg bg-white/5 px-2.5 py-1 text-slate-300">
              🗣️ {movie.audio}
            </span>
            <span className="rounded-lg bg-white/5 px-2.5 py-1 text-slate-300">
              💬 {movie.subtitles}
            </span>
          </div>

          <p className="text-sm leading-relaxed text-slate-300">
            {movie.overview}
          </p>

          <div className="mt-1">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
                🍿 Official Trailer
              </h3>
              <a
                href={watchUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1 text-xs font-semibold text-indigo-300 transition hover:border-[#6366f1] hover:text-white"
              >
                <Play className="h-3 w-3" />
                Watch on YouTube
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
            {embedUrl ? (
              <div className="aspect-video w-full max-w-xl overflow-hidden rounded-xl border border-white/10 bg-black">
                <iframe
                  src={embedUrl}
                  title={`${movie.title} Official Trailer`}
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                  allowFullScreen
                  className="h-full w-full"
                />
              </div>
            ) : (
              <a
                href={watchUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2 text-xs font-semibold text-indigo-300 transition hover:border-[#6366f1] hover:text-white"
              >
                Watch on YouTube
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
