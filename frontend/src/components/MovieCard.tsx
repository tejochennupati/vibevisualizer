"use client";

import { Film, Heart, Star } from "lucide-react";
import type { MovieItem } from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface MovieCardProps {
  movie: MovieItem;
  isSaved: boolean;
  onOpenDetails: (movie: MovieItem) => void;
  onToggleSave: (movie: MovieItem) => void;
}

export function MovieCard({
  movie,
  isSaved,
  onOpenDetails,
  onToggleSave,
}: MovieCardProps) {
  const matchBadge = movie.match_score
    ? `🔥 ${movie.match_score}% Vibe Match`
    : "🔥 Trending Match";
  const reason = movie.vibe_reason?.trim() || movie.overview;

  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#131520] transition duration-200 hover:-translate-y-1.5 hover:border-indigo-400/45 hover:shadow-[0_14px_32px_rgba(99,102,241,0.22)]">
      {/* Poster with bottom fade and rating pill */}
      <div className="relative h-64 w-full overflow-hidden bg-[#0b0d14]">
        <PosterImage
          src={movie.poster}
          alt={movie.title}
          year={movie.year}
          loading="lazy"
          className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#131520] via-[#131520]/20 to-transparent" />
        <span className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-lg bg-black/75 px-2.5 py-1 text-xs font-bold text-amber-400 backdrop-blur-md">
          <Star className="h-3.5 w-3.5 fill-amber-400" />
          {movie.rating.toFixed(1)} / 10
        </span>
      </div>

      {/* Body */}
      <div className="flex flex-1 flex-col p-4">
        <h3 className="mb-2 line-clamp-2 min-h-[2.75rem] text-base font-bold leading-snug text-white">
          {movie.title}{" "}
          <span className="font-medium text-slate-400">({movie.year})</span>
        </h3>

        <div className="mb-3 flex flex-wrap gap-1.5">
          <span className="rounded-md bg-[#6366f1]/20 px-2 py-0.5 text-[11px] font-semibold text-indigo-300">
            {matchBadge}
          </span>
          <span className="rounded-md bg-white/5 px-2 py-0.5 text-[11px] font-medium text-slate-300">
            {movie.genres}
          </span>
        </div>

        <p className="mb-1.5 text-[11px] text-slate-400">
          🗣️ {movie.audio}
        </p>

        <div className="mb-4 flex-1 rounded-lg border-l-[3px] border-[#8b5cf6] bg-white/[0.03] px-2.5 py-2 text-xs leading-relaxed text-slate-300">
          <span className="font-semibold text-indigo-300">🤖 Why it fits: </span>
          <span className="line-clamp-3">{reason}</span>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => onOpenDetails(movie)}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-[#171a29] px-3 py-2 text-xs font-semibold text-white transition hover:border-[#6366f1] hover:bg-[#6366f1]/20"
          >
            <Film className="h-3.5 w-3.5 text-indigo-300" />
            Details
          </button>

          <button
            type="button"
            onClick={() => onToggleSave(movie)}
            className={`inline-flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
              isSaved
                ? "border-rose-500/50 bg-rose-500/15 text-rose-200"
                : "border-white/10 bg-[#171a29] text-slate-200 hover:border-[#6366f1]"
            }`}
          >
            <Heart
              className={`h-3.5 w-3.5 ${
                isSaved ? "fill-rose-500 text-rose-500" : ""
              }`}
            />
            {isSaved ? "Saved" : "Save"}
          </button>
        </div>
      </div>
    </article>
  );
}

