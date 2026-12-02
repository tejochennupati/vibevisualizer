"use client";

import { useCallback, useState } from "react";
import { Film, Heart, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { hasValidPosterUrl } from "../lib/curate";
import type { MovieItem } from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface MovieCardProps {
  movie: MovieItem;
  isSaved: boolean;
  showMatchBadge?: boolean;
  onOpenDetails: (movie: MovieItem) => void;
  onToggleSave: (movie: MovieItem) => void;
  onPosterError?: (movieId: number) => void;
}

function formatCardSummary(rawText: string, maxLength = 148): string {
  const normalized = rawText.replace(/\s+/g, " ").trim();
  if (!normalized) return "";
  if (normalized.length <= maxLength) return normalized;

  const sentences = normalized.match(/[^.!?]+[.!?]+(?=\s|$)/g);
  if (sentences && sentences.length > 0) {
    let acc = "";
    for (const sentence of sentences) {
      const candidate = acc ? `${acc} ${sentence.trim()}` : sentence.trim();
      if (candidate.length <= maxLength) {
        acc = candidate;
      } else {
        break;
      }
    }
    if (acc.length >= 45) return acc;

    const first = sentences[0].trim();
    if (first.length <= 175) return first;
  }

  const slice = normalized.slice(0, maxLength);
  const clauseBreak = Math.max(
    slice.lastIndexOf(", "),
    slice.lastIndexOf("; "),
    slice.lastIndexOf(" — ")
  );
  if (clauseBreak >= 80) {
    return `${slice.slice(0, clauseBreak).trim()}.`;
  }
  const wordBreak = slice.lastIndexOf(" ");
  return wordBreak >= 60 ? `${slice.slice(0, wordBreak).trim()}.` : slice.trim();
}

export function MovieCard({
  movie,
  isSaved,
  showMatchBadge = false,
  onOpenDetails,
  onToggleSave,
  onPosterError,
}: MovieCardProps) {
  const [posterFailed, setPosterFailed] = useState(false);

  const handleImageError = useCallback(() => {
    setPosterFailed(true);
    onPosterError?.(movie.id);
  }, [movie.id, onPosterError]);

  if (!hasValidPosterUrl(movie.poster) || posterFailed) {
    return null;
  }

  const summary = formatCardSummary(
    movie.vibe_reason?.trim() || movie.overview || ""
  );
  const hasMatchScore =
    showMatchBadge && typeof movie.match_score === "number" && movie.match_score > 0;

  return (
    <article className="group flex h-full flex-col overflow-hidden rounded-2xl border border-white/[0.08] bg-[#111114]/80 backdrop-blur-md transition-all duration-300 hover:-translate-y-1 hover:border-white/25 hover:shadow-[0_14px_32px_rgba(0,0,0,0.65)]">
      {/* Poster with bottom fade and clean rating pill */}
      <div className="relative h-56 w-full overflow-hidden bg-[#09090b] sm:h-60">
        <PosterImage
          src={movie.poster}
          alt={movie.title}
          year={movie.year}
          loading="lazy"
          onPosterError={handleImageError}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#111114] via-[#111114]/20 to-transparent" />
        {movie.rating > 0 && (
          <span className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-lg border border-white/10 bg-black/75 px-2.5 py-1 text-xs font-semibold text-[#f59e0b] backdrop-blur-md">
            <Star className="h-3.5 w-3.5 fill-[#f59e0b] text-[#f59e0b]" />
            {movie.rating.toFixed(1)}
          </span>
        )}
      </div>

      {/* Card Body */}
      <div className="flex flex-1 flex-col p-4">
        <h3 className="mb-1.5 line-clamp-2 min-h-[2.65rem] text-[15px] font-semibold leading-snug text-zinc-100">
          {movie.title}{" "}
          <span className="font-normal text-zinc-400">({movie.year})</span>
        </h3>

        <div className="mb-3 flex flex-wrap items-center gap-1.5">
          {hasMatchScore && (
            <span className="rounded-md border border-white/15 bg-white/[0.08] px-2 py-0.5 text-[11px] font-medium text-zinc-100">
              {movie.match_score}% match
            </span>
          )}
          <span className="truncate text-xs text-zinc-400">
            {movie.genres}
          </span>
        </div>

        <p className="mb-4 flex-1 text-xs leading-relaxed text-zinc-300/90">
          {summary}
        </p>

        <div className="grid grid-cols-2 gap-2">
          <Button
            type="button"
            size="sm"
            onClick={() => onOpenDetails(movie)}
            className="h-9 gap-1.5 rounded-xl bg-zinc-100 text-xs font-semibold text-zinc-950 transition hover:bg-white"
          >
            <Film className="h-3.5 w-3.5" />
            Details
          </Button>

          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onToggleSave(movie)}
            className={`h-9 gap-1.5 rounded-xl border text-xs font-medium transition ${
              isSaved
                ? "border-white/35 bg-white/15 text-white hover:bg-white/20"
                : "border-white/10 bg-white/[0.04] text-zinc-200 hover:border-white/25 hover:bg-white/[0.08] hover:text-white"
            }`}
          >
            <Heart
              className={`h-3.5 w-3.5 ${
                isSaved ? "fill-white text-white" : "text-zinc-400"
              }`}
            />
            {isSaved ? "Saved" : "Save"}
          </Button>
        </div>
      </div>
    </article>
  );
}
