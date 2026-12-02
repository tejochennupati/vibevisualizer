"use client";

import { ExternalLink, Heart, Play, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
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
    <section className="mb-8 rounded-2xl border border-white/[0.09] bg-[#111114]/80 p-5 shadow-2xl backdrop-blur-md sm:p-7">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="rounded-lg bg-white/10 px-2.5 py-1 text-xs font-bold text-[#f8fafc]">
            🎯 Target Film Match
          </span>
          <h2 className="text-xl font-extrabold text-[#f8fafc] sm:text-2xl">
            {movie.title} ({movie.year})
          </h2>
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => onToggleSave(movie)}
          className={`gap-1.5 rounded-xl border ${
            isSaved
              ? "border-white/45 bg-white/15 text-white hover:bg-white/20"
              : "border-white/[0.09] bg-[#18181b] text-[#e4e4e7] hover:border-white/30"
          }`}
        >
          <Heart className={`h-4 w-4 ${isSaved ? "fill-white text-white" : ""}`} />
          {isSaved ? "Saved" : "Save"}
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-6 md:grid-cols-[220px_1fr]">
        <PosterImage
          src={movie.poster}
          alt={movie.title}
          year={movie.year}
          loading="eager"
          className="h-80 w-full rounded-xl border border-white/[0.09] object-cover shadow-lg"
        />

        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {movie.rating > 0 && (
              <span className="inline-flex items-center gap-1 rounded-lg bg-black/60 px-2.5 py-1 font-bold text-[#f59e0b]">
                <Star className="h-3.5 w-3.5 fill-[#f59e0b] text-[#f59e0b]" />
                {movie.rating.toFixed(1)} / 10
              </span>
            )}
            <span className="rounded-lg bg-white/10 px-2.5 py-1 font-semibold text-[#f8fafc]">
              {movie.genres}
            </span>
            <span className="rounded-lg bg-[#18181b] px-2.5 py-1 text-[#d4d4d8]">
              🗣️ {movie.audio}
            </span>
            <span className="rounded-lg bg-[#18181b] px-2.5 py-1 text-[#d4d4d8]">
              💬 {movie.subtitles}
            </span>
          </div>

          <p className="text-sm leading-relaxed text-[#d4d4d8]">
            {movie.overview}
          </p>

          <div className="mt-1">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#a1a1aa]">
                🍿 Official Trailer
              </h3>
              <a
                href={watchUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.09] bg-[#18181b] px-2.5 py-1 text-xs font-semibold text-[#e4e4e7] transition hover:border-white/30 hover:text-white"
              >
                <Play className="h-3 w-3" />
                Watch on YouTube
                <ExternalLink className="h-3 w-3" />
              </a>
            </div>
            {embedUrl ? (
              <div className="aspect-video w-full max-w-xl overflow-hidden rounded-xl border border-white/[0.09] bg-black">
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
                className="inline-flex items-center gap-2 rounded-xl border border-white/[0.09] bg-[#18181b] px-4 py-2 text-xs font-semibold text-[#e4e4e7] transition hover:border-white/30 hover:text-white"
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
