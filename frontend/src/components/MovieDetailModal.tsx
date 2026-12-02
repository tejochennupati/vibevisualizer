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
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
  const isOpen = historyStack.length > 0;
  const currentStackMovie = isOpen ? historyStack[historyStack.length - 1] : null;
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
  const fallbackWatchUrl = activeMovie
    ? directWatchUrl ||
      getYouTubeSearchFallbackUrl(activeMovie.title, activeMovie.year)
    : "https://www.youtube.com";
  const similarMovies = detail?.similar_movies || [];

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent
        showCloseButton={false}
        className="max-h-[92vh] overflow-y-auto rounded-3xl border border-white/10 bg-[#111114] p-5 text-[#f8fafc] shadow-2xl sm:max-w-5xl sm:p-8"
      >
        {activeMovie && (
          <>
            {/* Top Modal Header: Multi-Level History Back Arrow + Close */}
            <div className="sticky top-0 z-20 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/[0.09] bg-[#09090b]/90 px-4 py-2.5 backdrop-blur-md">
              <div className="flex items-center gap-2.5">
                {previousMovie ? (
                  <Button
                    type="button"
                    size="sm"
                    onClick={onBack}
                    className="gap-1.5 rounded-xl bg-white text-xs font-semibold text-[#09090b] hover:bg-[#e4e4e7]"
                  >
                    <ArrowLeft className="h-3.5 w-3.5" />
                    Back to &ldquo;{previousMovie.title}&rdquo;
                  </Button>
                ) : (
                  <span className="rounded-lg bg-white/10 px-2.5 py-1 text-xs font-semibold text-[#e4e4e7]">
                    🎬 Movie Details
                  </span>
                )}
                {historyStack.length > 1 && (
                  <span className="hidden text-[11px] text-[#a1a1aa] sm:inline">
                    Depth: {historyStack.length}
                  </span>
                )}
              </div>

              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={onClose}
                className="gap-1.5 rounded-xl border-white/10 bg-[#18181b] text-xs font-semibold text-[#e4e4e7] hover:border-white/30 hover:text-white"
              >
                <X className="h-3.5 w-3.5" />
                Close to Results
              </Button>
            </div>

            <div className="grid grid-cols-1 gap-6 md:grid-cols-[240px_1fr]">
              <PosterImage
                src={activeMovie.poster}
                alt={activeMovie.title}
                year={activeMovie.year}
                loading="eager"
                className="h-84 w-full rounded-2xl border border-white/[0.09] object-cover shadow-xl"
              />

              <div className="flex flex-col gap-3.5">
                <DialogHeader>
                  <DialogTitle className="text-2xl font-extrabold text-[#f8fafc] sm:text-3xl">
                    {activeMovie.title}{" "}
                    <span className="font-medium text-[#a1a1aa]">
                      ({activeMovie.year})
                    </span>
                  </DialogTitle>
                  <DialogDescription className="mt-1 text-sm leading-relaxed text-[#d4d4d8]">
                    {activeMovie.overview}
                  </DialogDescription>
                </DialogHeader>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {activeMovie.rating > 0 && (
                    <span className="inline-flex items-center gap-1 rounded-lg bg-black/60 px-2.5 py-1 font-bold text-[#f59e0b]">
                      <Star className="h-3.5 w-3.5 fill-[#f59e0b] text-[#f59e0b]" />
                      {activeMovie.rating.toFixed(1)} / 10
                    </span>
                  )}
                  <span className="rounded-lg bg-white/10 px-2.5 py-1 font-semibold text-[#f8fafc]">
                    {activeMovie.genres}
                  </span>
                  <span className="rounded-lg bg-[#18181b] px-2.5 py-1 text-[#d4d4d8]">
                    🗣️ {activeMovie.audio}
                  </span>
                  <span className="rounded-lg bg-[#18181b] px-2.5 py-1 text-[#d4d4d8]">
                    💬 {activeMovie.subtitles}
                  </span>
                </div>

                <div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => onToggleSave(activeMovie)}
                    className={`gap-2 rounded-xl border px-4 ${
                      savedIds.has(activeMovie.id)
                        ? "border-white/45 bg-white/15 text-white hover:bg-white/20"
                        : "border-white/10 bg-[#18181b] text-[#e4e4e7] hover:border-white/30 hover:text-white"
                    }`}
                  >
                    <Heart
                      className={`h-4 w-4 ${
                        savedIds.has(activeMovie.id)
                          ? "fill-white text-white"
                          : ""
                      }`}
                    />
                    {savedIds.has(activeMovie.id)
                      ? "Saved in Favorites"
                      : "Save to Favorites"}
                  </Button>
                </div>

                {/* Direct Embedded YouTube Trailer */}
                <div className="mt-1">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-[#a1a1aa]">
                      🍿 Official Trailer
                    </h3>
                    {directWatchUrl && (
                      <a
                        href={directWatchUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#18181b] px-2.5 py-1 text-xs font-semibold text-[#e4e4e7] transition hover:border-white/30 hover:text-white"
                      >
                        <Play className="h-3 w-3" />
                        Watch on YouTube
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>

                  {isLoading && !detail ? (
                    <div className="flex h-48 items-center justify-center rounded-xl border border-white/[0.09] bg-[#09090b] text-xs text-[#a1a1aa]">
                      <Loader2 className="mr-2 h-4 w-4 animate-spin text-white" />
                      Loading official trailer &amp; similar films...
                    </div>
                  ) : embedUrl ? (
                    <div className="aspect-video w-full overflow-hidden rounded-xl border border-white/[0.09] bg-black shadow-lg">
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
                      className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-[#18181b] px-4 py-2.5 text-xs font-semibold text-[#e4e4e7] transition hover:border-white/30 hover:text-white"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Watch on YouTube
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>
              </div>
            </div>

            {/* More Movies Like This */}
            <div className="mt-8 border-t border-white/[0.09] pt-6">
              <h3 className="mb-4 text-lg font-bold text-[#f8fafc]">
                🔥 More Movies Like &lsquo;{activeMovie.title}&rsquo;
              </h3>

              {isLoading && similarMovies.length === 0 ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  {[0, 1, 2, 3].map((idx) => (
                    <div
                      key={idx}
                      className="h-60 animate-pulse rounded-xl border border-white/[0.09] bg-[#18181b]"
                    />
                  ))}
                </div>
              ) : similarMovies.length > 0 ? (
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  {similarMovies.map((sim) => (
                    <div
                      key={sim.id}
                      className="flex flex-col overflow-hidden rounded-xl border border-white/[0.09] bg-[#09090b] transition hover:border-white/30"
                    >
                      <PosterImage
                        src={sim.poster}
                        alt={sim.title}
                        year={sim.year}
                        className="h-44 w-full object-cover"
                      />
                      <div className="flex flex-1 flex-col p-3">
                        <div className="mb-1 line-clamp-1 text-xs font-bold text-[#f8fafc]">
                          {sim.title} ({sim.year})
                        </div>
                        {sim.rating > 0 && (
                          <div className="mb-2 text-[11px] font-semibold text-[#f59e0b]">
                            ⭐ {sim.rating.toFixed(1)} / 10
                          </div>
                        )}
                        <p className="mb-3 line-clamp-3 flex-1 text-[11px] leading-snug text-[#a1a1aa]">
                          {sim.vibe_reason || sim.overview}
                        </p>
                        <Button
                          type="button"
                          size="xs"
                          variant="outline"
                          onClick={() => onPushMovie(sim)}
                          className="w-full rounded-lg border-white/10 bg-[#18181b] text-[11px] font-semibold text-[#e4e4e7] hover:border-white/30 hover:bg-white hover:text-[#09090b]"
                        >
                          Watch Details ▶
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#a1a1aa]">
                  No additional similar titles found for the active filters.
                </p>
              )}
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
