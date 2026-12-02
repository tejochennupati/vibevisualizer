"use client";

import { useState } from "react";
import { Bookmark, Play, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { MovieItem } from "../types/cinema";
import { PosterImage } from "./PosterImage";

interface MovieCard3DProps {
  movie: MovieItem;
  isSaved: boolean;
  onWatchTrailer: (movie: MovieItem) => void;
  onToggleSave: (movie: MovieItem) => void;
}

export function MovieCard3D({
  movie,
  isSaved,
  onWatchTrailer,
  onToggleSave,
}: MovieCard3DProps) {
  const [tilt, setTilt] = useState({ rotateX: 0, rotateY: 0, active: false });
  const [glare, setGlare] = useState({ x: 50, y: 50 });

  const handlePointerMove = (e: React.PointerEvent<HTMLElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    const rotateY = (px - 0.5) * 20; // ±10deg
    const rotateX = (0.5 - py) * 20; // ±10deg
    setTilt({ rotateX, rotateY, active: true });
    setGlare({ x: px * 100, y: py * 100 });
  };

  const handlePointerLeave = () => {
    setTilt({ rotateX: 0, rotateY: 0, active: false });
    setGlare({ x: 50, y: 50 });
  };

  const summary = movie.vibe_reason?.trim() || movie.overview;

  return (
    <div style={{ perspective: "1000px" }} className="h-full">
      <article
        onPointerMove={handlePointerMove}
        onPointerLeave={handlePointerLeave}
        className="group relative flex h-full flex-col rounded-xl border border-white/[0.08] bg-[#111318] p-3.5 shadow-xl transition-all duration-200 ease-out hover:border-white/20 hover:shadow-[0_22px_50px_rgba(0,0,0,0.75)]"
        style={{
          transformStyle: "preserve-3d",
          transform: `rotateX(${tilt.rotateX}deg) rotateY(${tilt.rotateY}deg) ${
            tilt.active ? "translateY(-4px)" : "translateY(0px)"
          }`,
        }}
      >
        {/* Cursor-Following Specular Glare Overlay */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-20 rounded-xl transition-opacity duration-200"
          style={{
            opacity: tilt.active ? 1 : 0,
            background: `radial-gradient(circle at ${glare.x}% ${glare.y}%, rgba(255, 255, 255, 0.12) 0%, rgba(225, 29, 72, 0.06) 30%, transparent 65%)`,
          }}
        />

        {/* Elevated 2:3 Poster Container */}
        <div
          className="relative aspect-[2/3] w-full overflow-hidden rounded-lg border border-white/[0.08] bg-[#08090c] shadow-lg"
          style={{ transform: "translateZ(20px)" }}
        >
          <PosterImage
            src={movie.poster}
            alt={movie.title}
            year={movie.year}
            loading="lazy"
            className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
          />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#08090c]/80 via-transparent to-black/25" />

          {/* Top-Right Gold Rating Badge */}
          <span className="absolute right-2.5 top-2.5 inline-flex items-center gap-1 rounded-md border border-white/10 bg-[#08090c]/85 px-2 py-0.5 text-xs font-bold text-[#eab308] backdrop-blur-sm">
            <Star className="h-3 w-3 fill-[#eab308] text-[#eab308]" />
            {movie.rating.toFixed(1)}
          </span>
        </div>

        {/* Metadata & Actions */}
        <div
          className="mt-3.5 flex flex-1 flex-col"
          style={{ transform: "translateZ(10px)" }}
        >
          <h3 className="line-clamp-1 text-base font-bold tracking-tight text-[#f3f4f6]">
            {movie.title}
          </h3>

          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-[#9ca3af]">
            <span>{movie.year}</span>
            <span>•</span>
            <span className="truncate">{movie.audio.replace(" (Original)", "")}</span>
            <span>•</span>
            <span className="truncate text-[#f3f4f6]/80">{movie.genres}</span>
          </div>

          <p className="mt-2.5 line-clamp-2 flex-1 text-xs leading-relaxed text-[#9ca3af]">
            {summary}
          </p>

          <div className="mt-4 grid grid-cols-2 gap-2">
            <Button
              type="button"
              size="sm"
              onClick={() => onWatchTrailer(movie)}
              className="h-9 gap-1.5 rounded-lg bg-[#e11d48] text-xs font-semibold text-white hover:bg-[#be123c]"
            >
              <Play className="h-3.5 w-3.5 fill-current" />
              Watch Trailer
            </Button>

            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => onToggleSave(movie)}
              className={`h-9 gap-1.5 rounded-lg border text-xs font-semibold transition ${
                isSaved
                  ? "border-[#e11d48]/60 bg-[#e11d48]/15 text-white hover:bg-[#e11d48]/25"
                  : "border-white/[0.12] bg-[#181b23] text-[#f3f4f6] hover:border-white/25 hover:bg-[#1f232e]"
              }`}
            >
              <Bookmark
                className={`h-3.5 w-3.5 ${
                  isSaved ? "fill-[#e11d48] text-[#e11d48]" : "text-[#9ca3af]"
                }`}
              />
              {isSaved ? "Saved" : "Save"}
            </Button>
          </div>
        </div>
      </article>
    </div>
  );
}

